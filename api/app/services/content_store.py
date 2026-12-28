"""Nội dung đã phát hành, nạp từ DB và giữ trong bộ nhớ. Nội dung bất biến theo phiên bản nên cache theo
concept_id là an toàn; chỉ danh sách "đang phát hành" cần làm mới."""

from __future__ import annotations

import time
from collections import defaultdict
from collections.abc import Collection
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.engine.types import Concept, KnowledgeCard, KnowledgeUnit, Misconception, QuizItem, QuizOption
from app.models import ConceptRow, KnowledgeCardRow, KnowledgeUnitRow, MisconceptionRow, QuizItemRow, Topic

REFRESH_S = 5  # một câu SELECT nhỏ; giáo viên vừa duyệt hay thu hồi bài thì mọi tiến trình thấy ngay


@dataclass(frozen=True)
class PublishedTopic:
    id: UUID
    code: str
    name: str
    grade: int
    textbook_series: str
    content_version: str
    is_draft: bool
    owner_id: UUID | None  # None: thư viện chung; có: bài soạn từ tài liệu của giáo viên này
    concepts: tuple[Concept, ...]


class ContentStore:
    def __init__(self, sessionmaker: async_sessionmaker[AsyncSession], *, allow_draft: bool) -> None:
        self._sm = sessionmaker
        self._allow_draft = allow_draft
        self._topics: list[PublishedTopic] = []
        self._by_id: dict[UUID, Concept] = {}
        self._loaded_at = float("-inf")

    async def topics(self, grade: int | None = None, owners: Collection[UUID] = ()) -> list[PublishedTopic]:
        """Thư viện chung, thêm bài riêng của các giáo viên trong `owners` (`access.lesson_owners`)."""
        if time.monotonic() - self._loaded_at > REFRESH_S:
            async with self._sm() as db:
                query = select(Topic).where(Topic.is_active, Topic.school_id.is_(None))
                if not self._allow_draft:
                    query = query.where(Topic.is_draft.is_(False))
                rows = (await db.scalars(query.order_by(Topic.grade, Topic.code))).all()
                known = {t.id: t for t in self._topics}  # bài đã phát hành không đổi: chỉ đọc bài mới
                self._topics = [known.get(row.id) or await self._load(db, row) for row in rows]
            self._by_id |= {c.id: c for t in self._topics for c in t.concepts}
            self._loaded_at = time.monotonic()
        return [
            t for t in self._topics if (grade is None or t.grade == grade) and (t.owner_id is None or t.owner_id in owners)
        ]

    async def by_code(self, code: str, owners: Collection[UUID] = ()) -> Concept | None:
        return next((c for t in await self.topics(owners=owners) for c in t.concepts if c.code == code), None)

    async def siblings(self, concept: Concept) -> tuple[Concept, ...]:
        """Các bài cùng chủ đề, kể cả của một giáo viên."""
        await self.topics()
        return next((t.concepts for t in self._topics if concept in t.concepts), ())

    def refresh(self) -> None:
        self._loaded_at = float("-inf")

    async def by_id(self, concept_id: UUID) -> Concept:
        """Kể cả khái niệm của phiên bản cũ: phiên đang dở vẫn học đúng bản lúc bắt đầu."""
        if concept_id not in self._by_id:
            async with self._sm() as db:
                row = await db.get_one(ConceptRow, concept_id)
                topic = await self._load(db, await db.get_one(Topic, row.topic_id))
            self._by_id |= {c.id: c for c in topic.concepts}
        return self._by_id[concept_id]

    async def _load(self, db: AsyncSession, topic: Topic) -> PublishedTopic:
        rows = (
            await db.scalars(select(ConceptRow).where(ConceptRow.topic_id == topic.id).order_by(ConceptRow.order_index))
        ).all()
        ids = [r.id for r in rows]

        async def children(model, order):
            grouped = defaultdict(list)
            for r in await db.scalars(select(model).where(model.concept_id.in_(ids)).order_by(order)):
                grouped[r.concept_id].append(r)
            return grouped

        kus = await children(KnowledgeUnitRow, KnowledgeUnitRow.order_index)
        mcs = await children(MisconceptionRow, MisconceptionRow.code)
        cards = await children(KnowledgeCardRow, KnowledgeCardRow.code)
        items = await children(QuizItemRow, QuizItemRow.code)
        concepts = tuple(_concept(r, topic.content_version, kus[r.id], mcs[r.id], cards[r.id], items[r.id]) for r in rows)
        return PublishedTopic(
            topic.id, topic.code, topic.name, topic.grade, topic.textbook_series, topic.content_version, topic.is_draft,
            topic.approved_by if topic.source_draft_id else None, concepts,
        )  # fmt: skip


def _concept(r: ConceptRow, version: str, kus, mcs, cards, items) -> Concept:
    return Concept(
        id=r.id,
        code=r.code,
        name=r.name,
        order_index=r.order_index,
        prerequisite_id=r.prerequisite_concept_id,
        anchor_problem=r.anchor_problem,
        anchor_widget=r.anchor_widget_json,
        content_version=version,
        kus=tuple(
            KnowledgeUnit(
                k.id, k.code, k.title, k.naive_prompt, k.hint_text, k.evidence_type, tuple(k.claim_kinds_json),
                k.is_core, k.order_index, k.parent_prompt, k.rule_builder_json,
            )
            for k in kus
        ),
        misconceptions=tuple(
            Misconception(
                m.id, m.code, m.ku_id, m.type, m.statement, (m.detector_json or {}).get("kind"), m.difficulty,
                m.ladder_json, m.work_json,
            )
            for m in mcs
        ),
        cards=tuple(
            KnowledgeCard(
                c.id, c.code, c.ku_id, c.rule_text, c.example_text, c.common_trap, c.source_ref, c.reinforce_widget_json,
                tuple(c.secret_words_json),
            )
            for c in cards
        ),
        quiz_items=tuple(
            QuizItem(
                q.id, q.code, q.concept_id, q.question_text, tuple(UUID(k) for k in q.required_ku_ids_json),
                tuple(QuizOption(o["id"], o["text"], o["maps_to_misconception_id"]) for o in q.options_json),
                q.correct_option_id, q.not_taught_option_id, q.fallback_wrong_option_id, q.difficulty,
            )
            for q in items
        ),
    )  # fmt: skip
