"""Dựng đối tượng `Concept` của engine từ YAML. ID là UUID5 theo (chủ đề, phiên bản, mã) nên seed lại
cùng một phiên bản không sinh ID mới; đây cũng là chỗ dịch mã chuỗi sang UUID cho quiz_items."""

from __future__ import annotations

from uuid import UUID, uuid5

from app.engine.types import Concept, KnowledgeCard, KnowledgeUnit, Misconception, QuizItem, QuizOption
from content.schema import Bundle

NAMESPACE = UUID("6d3f0f0e-6f0c-4f55-9d57-3f1a2b6f8c10")


def content_id(bundle: Bundle, code: str) -> UUID:
    t = bundle.topic
    return uuid5(NAMESPACE, f"{t.subject}/{t.grade}/{t.topic}/{t.textbook_series}/{t.content_version}/{code}")


def build_concepts(bundle: Bundle) -> dict[str, Concept]:
    def cid(code: str) -> UUID:
        return content_id(bundle, code)

    result = {}
    for spec in sorted(bundle.topic.concepts, key=lambda c: c.order_index):
        concept_id = cid(spec.concept_id)
        result[spec.concept_id] = Concept(
            id=concept_id,
            code=spec.concept_id,
            name=spec.title,
            order_index=spec.order_index,
            prerequisite_id=cid(spec.prerequisite) if spec.prerequisite else None,
            anchor_problem=spec.warmup.prompt,
            anchor_widget=spec.warmup.widget.model_dump() if spec.warmup.widget else None,
            content_version=bundle.topic.content_version,
            kus=tuple(
                KnowledgeUnit(
                    cid(k.ku_id), k.ku_id, k.title, k.naive_prompt, k.hint_text, k.evidence_type,
                    tuple(k.claim_kinds), k.is_core, i, k.parent_prompt,
                    k.rule_builder.model_dump() if k.rule_builder else None,
                )
                for i, k in enumerate(spec.knowledge_units, 1)
            ),
            misconceptions=tuple(
                Misconception(
                    cid(m.misconception_id), m.misconception_id, cid(m.ku_id), m.type, m.statement,
                    m.detector_json.kind if m.detector_json else None, m.difficulty,
                    m.ladder.model_dump() if m.ladder else None, m.work.model_dump() if m.work else None,
                )
                for m in bundle.misconceptions
                if m.concept_id == spec.concept_id
            ),
            cards=tuple(
                KnowledgeCard(
                    cid(c.knowledge_card_id), c.knowledge_card_id, cid(c.ku_id), c.rule_text, c.example_text,
                    c.common_trap, c.source_ref,
                    c.reinforce_widget_json.model_dump() if c.reinforce_widget_json else None, tuple(c.secret_words),
                )
                for c in bundle.cards
                if c.concept_id == spec.concept_id
            ),
            quiz_items=tuple(
                QuizItem(
                    cid(q.quiz_item_id), q.quiz_item_id, concept_id, q.question_text,
                    tuple(cid(k) for k in q.required_ku_ids),
                    tuple(
                        QuizOption(
                            o.id, o.text,
                            o.maps_to_misconception_id
                            if o.maps_to_misconception_id in (None, "not_taught")
                            else str(cid(o.maps_to_misconception_id)),
                        )
                        for o in q.options
                    ),
                    q.correct_option_id, q.not_taught_option_id, q.fallback_wrong_option_id, q.difficulty,
                )
                for q in bundle.quiz_items
                if q.concept_id == spec.concept_id
            ),
        )  # fmt: skip
    return result
