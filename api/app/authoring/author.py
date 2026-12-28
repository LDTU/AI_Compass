"""Vòng AI soạn: gửi trang nguồn cho LLM, code kiểm toán, còn lỗi chặn thì đưa đúng danh sách lỗi cho LLM sửa."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from content.audit import Finding
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.authoring.draft import (
    ASK_AGAIN,
    Builder,
    LessonDraft,
    Lie,
    Origin,
    Part,
    Question,
    audit,
    part_of,
    text_field,
    tidy,
)
from app.authoring.shape import lettered, schema_of, unlettered
from app.core.llm_client import LLMClient, LLMUsage
from app.engine.safety_guard import MAX_INPUT_CHARS, redact

MAX_ROUNDS = 3  # một lần soạn và hai lần sửa
MAX_TOKENS = 32_000
MAX_SOURCE_CHARS = 40_000
MAX_ABOUT = 300
SERIES = {
    "ket-noi-tri-thuc": "Kết nối tri thức với cuộc sống",
    "chan-troi-sang-tao": "Chân trời sáng tạo",
    "canh-dieu": "Cánh Diều",
    "khac": "tài liệu khác",
}
Refusal = Literal["not_math", "above_primary", "no_lesson"]


@dataclass
class Source:
    pages: dict[int, str]  # số trang trong file → chữ
    images: list[bytes] = field(default_factory=list)
    title: str | None = None

    @property
    def text(self) -> str:
        return "\n".join(self.pages.values())


@dataclass
class Written:
    draft: LessonDraft | None
    findings: list[Finding]
    refusal: Refusal | None = None  # trang không dạy Toán tiểu học: không soạn
    about: str | None = None  # AI thấy các trang này viết về cái gì

    @property
    def passed(self) -> bool:
        return self.draft is not None and not any(f.blocking for f in self.findings)


# ---------- Khuôn trả lời của LLM ----------
# Khác `LessonDraft` ở vài chỗ cho AI đỡ viết hỏng: thẻ ghi thẳng chữ thay cho số thứ tự; luôn phải có `page`, `right`; danh
# sách ngắn thành từng ô có tên, vì có nhà cung cấp không giữ số mục tối thiểu (hay thiếu câu hỏi thứ hai).


class _Reply(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Tiles(_Reply):
    right: text_field(60)
    wrong: text_field(60)


class _Builder(_Reply):
    frame: text_field(160)
    tile_1: _Tiles
    tile_2: _Tiles | None
    right_sum: text_field(80) | None
    mistake_sum: text_field(80) | None


class _Lie(Lie):
    right: text_field(120)


class _Question(Question):
    solve: text_field(160) | None


class _Quiz(_Reply):
    first: _Question
    second: _Question
    third: _Question | None


class _Part(Part):
    page: int
    lie: _Lie
    quiz: _Quiz
    builder: _Builder | None


class _Lesson(LessonDraft):
    parts: list[_Part] = Field(min_length=3, max_length=4)


class Reply(_Reply):
    about: str
    kind: Literal["lesson", Refusal]
    lesson: _Lesson | None


def _stored(lesson: _Lesson) -> LessonDraft:
    """Thẻ đúng khi đứng trước, khi đứng sau, để bé không đoán được theo chỗ."""
    parts = []
    for i, p in enumerate(lesson.parts):
        builder = None
        if p.builder:
            tiles = [p.builder.tile_1]
            if p.builder.tile_2 and "{2}" in p.builder.frame:
                tiles.append(p.builder.tile_2)
            first = [(i + n) % 2 == 0 for n in range(len(tiles))]
            builder = {
                "frame": p.builder.frame,
                "slots": [[t.right, t.wrong][:: 1 if f else -1] for t, f in zip(tiles, first, strict=True)],
                "right": [1 if f else 2 for f in first],
                "mistake": [2 if f else 1 for f in first],
                "right_sum": p.builder.right_sum,
                "mistake_sum": p.builder.mistake_sum,
            }  # fmt: skip
        quiz = [q.model_dump() for q in (p.quiz.first, p.quiz.second, p.quiz.third) if q]
        parts.append(p.model_dump() | {"builder": builder, "quiz": quiz})
    return LessonDraft.model_validate({"title": lesson.title, "opening": lesson.opening, "parts": parts})


def as_reply(d: LessonDraft) -> dict[str, Any]:
    """Bản đang có, viết lại theo khuôn trả lời, để AI sửa tiếp trên đó."""
    data = d.model_dump()
    for part, p in zip(data["parts"], d.parts, strict=True):
        part["builder"] = _tiles(p.builder) if p.builder else None
        part["quiz"] = dict(zip(("first", "second", "third"), [*part["quiz"], None], strict=False))
    return data


def _tiles(b: Builder) -> dict[str, Any] | None:
    try:
        slots = [
            {"right": s[r - 1], "wrong": s[w - 1] if w != r else s[2 - r]}
            for s, r, w in zip(b.slots, b.right, b.mistake, strict=True)
        ]
    except (IndexError, ValueError):
        return None
    one, two = (*slots, None)[:2]
    return {"frame": b.frame, "tile_1": one, "tile_2": two, "right_sum": b.right_sum, "mistake_sum": b.mistake_sum}


# ---------- Vòng soạn ----------


async def write(
    llm: LLMClient, system: str, source: Source, origin: Origin, *,
    timeout_s: float, on_usage: Callable[[LLMUsage], None], previous: LessonDraft | None = None, note: str | None = None,
) -> Written:  # fmt: skip
    """Bản tốt nhất làm được. `LLMError`/`TimeoutError` chỉ ném ra khi chưa có bản nào dùng được."""
    best = Written(previous, audit(previous, origin, source.text)) if previous else None
    last = as_reply(previous) if previous else None
    todo = [note] if note else []
    for round_ in range(MAX_ROUNDS):
        try:
            result = await llm.compose_json(
                component="content_authoring", system=system, user=_payload(source, origin, last, todo),
                images=source.images, schema=SCHEMA, max_tokens=MAX_TOKENS, timeout_s=timeout_s,
            )  # fmt: skip
        except Exception:
            if round_ and best:
                return _without_broken_game(best, origin, source)
            raise
        on_usage(result.usage)
        try:
            data = unlettered(json.loads(result.text))
        except json.JSONDecodeError:
            last, todo = None, ["Lần trước không trả đúng JSON."]
            continue
        reply, cuts, wrong = _fit(data)
        if reply is None:
            last, todo = (data.get("lesson") if isinstance(data, dict) else None), wrong
            continue
        about = mask(reply.about)[:MAX_ABOUT].strip() or None
        if reply.kind != "lesson":
            if best is None:
                return Written(None, [], reply.kind, about)
            todo = ["Bản trước là bài Toán giáo viên đang dùng. Sửa bài đó theo yêu cầu, đặt kind là lesson."]
            continue
        if reply.lesson is None:
            last, todo = None, ["kind là lesson thì phải viết bài vào lesson."]
            continue
        is_last = round_ == MAX_ROUNDS - 1
        last = reply.lesson.model_dump()
        written = tidy(_stored(reply.lesson), origin, last=is_last)
        for part in written.parts:
            part.page = part.page if part.page in source.pages else None
        found = audit(written, origin, source.text)
        found += [
            Finding("A24", f"parts.{part}" if part is not None else "bài", what, blocking=False) for part, what in cuts
        ]
        current = Written(written, found, about=about)
        if best is None or round_ == 0 or _score(current) <= _score(best):
            best = current
        todo = [f"{_place(f, origin.tag)}{f.message}" for f in found if f.blocking or f.rule in ASK_AGAIN]
        # Chỗ chỉ nghi ngờ thì nhờ sửa đúng một lần: hỏi mãi tốn tiền mà AI dễ sửa hỏng chỗ đang đúng
        if not todo or (current.passed and round_):
            return best
    return _without_broken_game(best, origin, source) if best else Written(None, [])


def _without_broken_game(w: Written, origin: Origin, source: Source) -> Written:
    """Bản tốt nhất có thể là bản của vòng giữa, còn trò Lắp thẻ hỏng: bỏ riêng trò đó."""
    if w.draft is None or w.passed:
        return w
    draft = tidy(w.draft, origin, last=True)
    return Written(draft, audit(draft, origin, source.text), about=w.about) if draft != w.draft else w


def _score(w: Written) -> tuple[int, int]:
    return sum(f.blocking for f in w.findings), sum(f.rule in ASK_AGAIN for f in w.findings)


Cut = tuple[int | None, str]  # (phần, đếm từ 0; điều cần nói)


def _fit(data: Any) -> tuple[Reply | None, list[Cut], list[str]]:
    """Dựng câu trả lời theo khuôn. Chỗ lệch nhỏ (dài quá, thừa mục, số bước lệch, trò Lắp thẻ hỏng) thì code gỡ rồi ghi
    lại để nhờ sửa, vì bỏ cả bài chỉ vì một câu dài hơn vài chữ là phí. Trả về (bài, chỗ đã gỡ, lỗi không gỡ được)."""
    cuts: list[Cut] = []
    problems: list[str] = []
    for _ in range(4):
        try:
            return Reply.model_validate(data), cuts, []
        except ValidationError as exc:
            errors = exc.errors()
        problems = [_explain(e) for e in errors]
        if not all([_repair(data, e, cuts) for e in errors]):  # gỡ hết những gì gỡ được trong một lượt
            break
    return None, [], problems


def _repair(data: Any, error: Any, cuts: list[Cut]) -> bool:
    path, kind, ctx = list(error["loc"]), error["type"], error.get("ctx") or {}
    part = path[2] if len(path) > 2 and path[1] == "parts" else None
    name = ".".join(map(str, path[3:] if part is not None else path[1:]))
    if "builder" in path:
        _at(data, path[: path.index("builder")])["builder"] = None
        cuts.append((part, f"trò Lắp thẻ sai khuôn ({_explain(error)}), viết lại"))
        return True
    if not path:
        return False
    holder, key = _at(data, path[:-1]), path[-1]
    if holder is None:
        return True  # đã gỡ ở lỗi trước đó
    if kind == "string_too_long":
        limit = ctx["max_length"]
        holder[key] = _shorten(holder[key], limit)
        cuts.append((part, f"{name} dài quá {limit} ký tự nên bị cắt bớt, viết lại ngắn hơn"))
        return True
    if kind == "too_long":
        holder[key] = holder[key][: ctx["max_length"]]
        return True
    if key == "wrong_step" and kind in ("greater_than_equal", "less_than_equal"):
        holder[key] = 1 if holder[key] < 1 else 5
        cuts.append((part, "wrong_step phải là số thứ tự của một bước trong steps, đếm từ 1"))
        return True
    return False


def _at(data: Any, path: list[Any]) -> Any:
    for key in path:
        try:
            data = data[key]
        except (KeyError, IndexError, TypeError):
            return None
    return data


def _shorten(text: str, limit: int) -> str:
    """Cắt ở chỗ hết câu hoặc hết vế gần nhất."""
    cut = text.strip()[:limit]
    ends = [m.end() for m in re.finditer(r"[.!?;,](?=\s)", cut) if m.end() > limit // 3]
    return cut[: ends[-1]].rstrip(" ,;") if ends else cut.rsplit(" ", 1)[0]


def _explain(e: Any) -> str:
    where, ctx = ".".join(map(str, e["loc"])), e.get("ctx") or {}
    said = {
        "string_too_long": "dài quá {max_length} ký tự, viết ngắn lại",
        "string_too_short": "đang để trống",
        "too_short": "cần ít nhất {min_length} mục, đang có {actual_length}",
        "too_long": "tối đa {max_length} mục, đang có {actual_length}",
        "greater_than_equal": "phải từ {ge}",
        "less_than_equal": "phải đến {le} là cùng",
        "missing": "thiếu trường này",
        "extra_forbidden": "khuôn không có trường này",
    }.get(e["type"], e["msg"])
    more = ". Chia ý lớn thành các bước nhỏ để đủ 3 phần" if e["type"] == "too_short" and e["loc"][-1] == "parts" else ""
    return f"{where}: {said.format(**ctx)}{more}"


def _place(f: Finding, tag: str) -> str:
    part = part_of(f, tag)
    if not part:
        return ""
    kind = f.where.rsplit("_", 1)[-1]
    inside = {"nham": ".mistake", "bo": ".lie"}.get(kind, ".quiz" if f.where.startswith("q_") else "")
    return f"parts[{part - 1}]{inside}: "


def source_payload(source: Source, o: Origin) -> dict[str, Any]:
    """Che số điện thoại, email, tên… trước khi gửi: giáo viên có thể tải nhầm phiếu của học sinh."""
    budget = MAX_SOURCE_CHARS
    pages = []
    for number, text in source.pages.items():
        clean = mask(text[:budget])
        budget -= len(clean)
        pages.append({"page": number, "text": clean})
    return {
        "grade": o.grade, "textbook": SERIES[o.textbook_series], "lesson_title": source.title,
        "pages": pages, "images": len(source.images),
    }  # fmt: skip


def _payload(source: Source, o: Origin, previous: dict[str, Any] | None, todo: list[str]) -> str:
    body = json.dumps(source_payload(source, o), ensure_ascii=False)
    if previous is None and not todo:
        return body
    fix = "\n".join(f"- {mask(t)}" for t in todo[:40])
    old = f"\n\nBản trước:\n{json.dumps(lettered(previous, SCHEMA, _LESSON), ensure_ascii=False)}" if previous else ""
    return f"{body}{old}\n\nCần sửa:\n{fix}"


def mask(text: str) -> str:
    """`redact` nhận tối đa một lượt nói của bé, nên cắt trang theo dòng thành từng đoạn ngắn hơn mức đó."""
    out: list[str] = []
    for line in text.split("\n"):
        for start in range(0, len(line) or 1, MAX_INPUT_CHARS):
            out.append(redact(line[start : start + MAX_INPUT_CHARS]).masked_text)
    return "\n".join(out)


SCHEMA = schema_of(Reply)
_LESSON = {"$ref": "#/$defs/_Lesson"}
