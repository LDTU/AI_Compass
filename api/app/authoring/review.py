"""Lượt AI thứ hai: đọc soát bài vừa soạn rồi ghi chú chỗ nghi sai cho giáo viên (§11.9.5).

Chỉ cảnh báo. Ghi chú không chặn duyệt, không sửa bài, không làm AI soạn chạy lại; lượt này hỏng thì bài vẫn còn nguyên.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from content.audit import same_result
from pydantic import BaseModel, ConfigDict

from app.authoring.author import Source, mask, source_payload
from app.authoring.draft import LessonDraft, Lie, Origin
from app.authoring.shape import schema_of, unlettered
from app.core.llm_client import LLMClient, LLMError, LLMUsage

MAX_TOKENS = 12_000
MAX_NOTE = 300


class _Reply(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Check(_Reply):
    check: str
    ok: bool
    note: str | None


class _MistakeCheck(_Reply):
    """Hỏi thẳng từng vế: hỏi "có ổn không" thì AI đánh dấu cả những câu cố ý sai."""

    check: str
    right_is_right: bool
    wrong_is_wrong: bool
    note: str | None


class _LieCheck(_Reply):
    answer: str
    right_is_right: bool
    bo_says: str
    same: bool
    note: str | None


class _PartCheck(_Reply):
    part: int
    rule: _Check
    example: _Check
    mistake: _MistakeCheck
    lie: _LieCheck
    quiz: list[_Check]
    words: _Check
    source: _Check


class Review(_Reply):
    parts: list[_PartCheck]


SCHEMA = schema_of(Review)
Note = dict[str, Any]  # {"part", "field", "message"}


async def review(
    llm: LLMClient, system: str, source: Source, origin: Origin, draft: LessonDraft, *,
    timeout_s: float, on_usage: Callable[[LLMUsage], None],
) -> list[Note] | None:  # fmt: skip
    """None: không soát được (mạng, quá giờ, trả sai khuôn)."""
    lesson = draft.model_dump()
    body = source_payload(source, origin) | {"parts": [{"part": i} | p for i, p in enumerate(lesson["parts"], 1)]}
    try:
        result = await llm.compose_json(
            component="content_review", system=system, user=json.dumps(body, ensure_ascii=False), images=source.images,
            schema=SCHEMA, max_tokens=MAX_TOKENS, timeout_s=timeout_s,
        )  # fmt: skip
        on_usage(result.usage)
        return notes(Review.model_validate(unlettered(json.loads(result.text))), draft)
    except LLMError as exc:
        if exc.usage:
            on_usage(exc.usage)
    except TimeoutError:
        on_usage(LLMUsage(llm.model_for("content_review"), status="timeout"))
    except ValueError:  # không phải JSON, hoặc sai khuôn
        pass
    return None


def notes(r: Review, draft: LessonDraft) -> list[Note]:
    out: list[Note] = []
    seen: set[int] = set()
    for p in r.parts:
        if not 1 <= p.part <= len(draft.parts) or p.part in seen:
            continue
        seen.add(p.part)
        part = draft.parts[p.part - 1]
        quiz = [(f"quiz.{n}", _said(c)) for n, c in enumerate(p.quiz[: len(part.quiz)], 1)]
        found = [("rule", _said(p.rule)), ("example", _said(p.example)), ("mistake", _mistake(p.mistake))]
        found += [("lie", _lie(p.lie, part.lie)), *quiz, ("words", _said(p.words)), ("source", _said(p.source))]
        for name, text in found:
            if text and (message := mask(" ".join(text.split()))[:MAX_NOTE]):
                out.append({"part": p.part, "field": name, "message": message})
    return out


def _said(c: _Check) -> str | None:
    return None if c.ok else c.note or c.check


def _mistake(c: _MistakeCheck) -> str | None:
    if c.right_is_right and c.wrong_is_wrong:
        return None
    which = "cách làm nhầm có thể lại đúng" if c.right_is_right else "cách làm đúng có thể sai"
    return f"Nghi {which}. {c.note or c.check}"


def _lie(c: _LieCheck, lie: Lie) -> str | None:
    if not c.right_is_right:
        return f"Nghi lời giải đúng bị sai. {c.note or f'AI soát tính ra: {c.answer}'}"
    if c.same and same_result(lie.says, c.answer) is not False:  # hai con số khác nhau thì code biết là AI soát đọc nhầm
        return f"Câu Bơ nói có thể lại đúng. AI soát tính ra: {c.answer}"
    return None


def keep_unchanged(old: LessonDraft | None, new: LessonDraft, kept: list[Note] | None) -> list[Note] | None:
    """Giáo viên đã sửa phần nào thì ghi chú của phần đó hết giá trị."""
    if kept is None or old is None:
        return kept
    same = {i for i, (a, b) in enumerate(zip(old.parts, new.parts, strict=False), 1) if a == b}
    return [n for n in kept if n["part"] in same]
