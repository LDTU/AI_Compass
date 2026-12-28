"""Vòng AI soạn: gửi trang nguồn cho LLM, code kiểm toán, còn lỗi chặn thì đưa đúng danh sách lỗi cho LLM sửa."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from content.audit import Finding
from pydantic import ValidationError

from app.authoring.draft import LessonDraft, Origin, audit, part_of, tidy
from app.core.llm_client import LLMClient, LLMUsage
from app.engine.safety_guard import MAX_INPUT_CHARS, redact

MAX_ROUNDS = 3  # một lần soạn và hai lần sửa
MAX_TOKENS = 32_000
MAX_SOURCE_CHARS = 40_000
SERIES = {
    "ket-noi-tri-thuc": "Kết nối tri thức với cuộc sống",
    "chan-troi-sang-tao": "Chân trời sáng tạo",
    "canh-dieu": "Cánh Diều",
    "khac": "tài liệu khác",
}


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

    @property
    def passed(self) -> bool:
        return self.draft is not None and not any(f.blocking for f in self.findings)


async def write(
    llm: LLMClient, system: str, source: Source, origin: Origin, *,
    timeout_s: float, on_usage: Callable[[LLMUsage], None], previous: LessonDraft | None = None, note: str | None = None,
) -> Written:  # fmt: skip
    """Bản tốt nhất làm được. `LLMError`/`TimeoutError` chỉ ném ra khi chưa có bản nào dùng được."""
    best = Written(previous, []) if previous else None
    last = previous.model_dump() if previous else None
    todo = [note] if note else []
    for round_ in range(MAX_ROUNDS):
        try:
            result = await llm.compose_json(
                component="content_authoring", system=system, user=_payload(source, origin, last, todo),
                images=source.images, schema=SCHEMA, max_tokens=MAX_TOKENS, timeout_s=timeout_s,
            )  # fmt: skip
        except Exception:
            if round_ and best:
                return best
            raise
        on_usage(result.usage)
        try:
            last = json.loads(result.text)
            written = LessonDraft.model_validate(last)
        except json.JSONDecodeError:
            last, todo = None, ["Lần trước không trả đúng JSON."]
            continue
        except ValidationError as exc:
            todo = [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()]
            continue
        written = tidy(written, origin, last=round_ == MAX_ROUNDS - 1)
        found = audit(written, origin, source.text)
        current = Written(written, found)
        if best is None or round_ == 0 or _blocking(current) <= _blocking(best):
            best = current
        if current.passed:
            return current
        todo = [f"{_place(f, origin.tag)}{f.message}" for f in found if f.blocking]
    return best or Written(None, [])


def _blocking(w: Written) -> int:
    return sum(f.blocking for f in w.findings)


def _place(f: Finding, tag: str) -> str:
    part = part_of(f, tag)
    if not part:
        return ""
    kind = f.where.rsplit("_", 1)[-1]
    inside = {"nham": ".mistake", "bo": ".lie"}.get(kind, ".quiz" if f.where.startswith("q_") else "")
    return f"parts[{part - 1}]{inside}: "


def _payload(source: Source, o: Origin, previous: dict[str, Any] | None, todo: list[str]) -> str:
    """Che số điện thoại, email, tên… trước khi gửi: giáo viên có thể tải nhầm phiếu của học sinh."""
    budget = MAX_SOURCE_CHARS
    pages = []
    for number, text in source.pages.items():
        clean = mask(text[:budget])
        budget -= len(clean)
        pages.append({"page": number, "text": clean})
    data: dict[str, Any] = {
        "grade": o.grade, "textbook": SERIES[o.textbook_series], "lesson_title": source.title,
        "pages": pages, "images": len(source.images),
    }  # fmt: skip
    body = json.dumps(data, ensure_ascii=False)
    if previous is None and not todo:
        return body
    fix = "\n".join(f"- {mask(t)}" for t in todo[:40])
    old = f"\n\nBản trước:\n{json.dumps(previous, ensure_ascii=False)}" if previous else ""
    return f"{body}{old}\n\nCần sửa:\n{fix}"


def mask(text: str) -> str:
    """`redact` nhận tối đa một lượt nói của bé, nên cắt trang theo dòng thành từng đoạn ngắn hơn mức đó."""
    out: list[str] = []
    for line in text.split("\n"):
        for start in range(0, len(line) or 1, MAX_INPUT_CHARS):
            out.append(redact(line[start : start + MAX_INPUT_CHARS]).masked_text)
    return "\n".join(out)


_LIMITS = {
    "minLength": None, "maxLength": "tối đa {} ký tự", "minItems": "ít nhất {} mục", "maxItems": "tối đa {} mục",
    "minimum": "từ {}", "maximum": "đến {}",
}  # fmt: skip


def _plain(node: Any) -> Any:
    """Khuôn JSON chỉ dùng các từ khóa mọi nhà cung cấp hiểu; giới hạn độ dài chuyển thành lời dặn."""
    if isinstance(node, list):
        return [_plain(n) for n in node]
    if not isinstance(node, dict):
        return node
    notes = [
        say.format(node[key]) for key, say in _LIMITS.items() if say and key in node and not isinstance(node[key], dict)
    ]
    out = {k: _plain(v) for k, v in node.items() if k not in _LIMITS and k not in ("title", "description")}
    if "properties" in node:
        out["properties"] = {k: _plain(v) for k, v in node["properties"].items()}
    if notes:
        out["description"] = ", ".join(notes)
    return out


SCHEMA = _plain(LessonDraft.model_json_schema())
