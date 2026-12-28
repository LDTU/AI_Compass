"""Bài học ở dạng AI soạn và giáo viên sửa, và cách dựng nó thành bộ YAML của kho nội dung.

LLM chỉ viết chữ. Mã, thứ tự phương án, đáp án "chưa được dạy", các cách lắp thẻ còn lại đều do code đặt.
"""

from __future__ import annotations

import itertools
import re
from dataclasses import dataclass
from typing import Annotated, Any

from content.audit import UNREAD, UNREAD_ANSWER, UNREAD_LIE, Finding, audit_bundle, ending, same_result, values
from content.schema import Bundle
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from app.engine.math_check import Claim, child_is_right, extract_claims, strip_accents, verify

NOT_TAUGHT = "Bơ chưa được dạy phần này"
OVERLAP_WORDS = 14  # số từ liền nhau giống hệt tài liệu gốc thì coi là chép nguyên văn
MIN_SOURCE_WORDS = 40  # trang ít chữ hơn thế thì không đủ để so bài với trang
MIN_SHARED = 0.35  # phần nào có ít hơn từng này từ nằm trong trang nguồn thì nhắc giáo viên đối chiếu
# Code nghi là hỏng nhưng không dám chắc: nhờ AI sửa một lần, còn lại thì giáo viên quyết
ASK_AGAIN = frozenset({"A23", "A24", "A25"})


def text_field(limit: int):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=limit)]


class _Draft(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Mistake(_Draft):
    """Lỗi bé hay mắc, và ba câu của thang cứu trợ."""

    says: text_field(200)
    right: text_field(100)
    wrong: text_field(100)
    try_it: text_field(220)


class Lie(_Draft):
    """Câu Bơ cố ý nói sai và bài Bơ làm trong vở."""

    problem: text_field(120)
    right: text_field(120) | None = None  # lời giải đúng, để code đối chiếu câu sai; bản soạn trước 12/2026 chưa có
    steps: list[text_field(120)] = Field(min_length=2, max_length=5)
    wrong_step: int = Field(ge=1, le=5)
    says: text_field(200)


class Question(_Draft):
    text: text_field(200)
    solve: text_field(160) | None = None  # lời giải, để code đối chiếu đáp án
    correct: text_field(120)
    wrong: text_field(120)  # câu trả lời của người mắc `mistake`


class Builder(_Draft):
    """Câu quy tắc có 1–2 chỗ trống {1}, {2}; mỗi chỗ có đúng hai thẻ."""

    frame: text_field(160)
    slots: list[Annotated[list[text_field(60)], Field(min_length=2, max_length=2)]] = Field(min_length=1, max_length=2)
    right: list[int]  # thẻ đúng của từng ô, đếm từ 1
    mistake: list[int]  # cách lắp của người mắc `mistake`
    right_sum: text_field(80) | None
    mistake_sum: text_field(80) | None


class Part(_Draft):
    page: int | None = None  # trang nguồn dạy phần này
    title: text_field(160)
    goal: text_field(240)
    rule: text_field(300)
    secret_words: list[text_field(80)] = Field(max_length=4)
    example: text_field(300)
    trap: text_field(200) | None
    mistake: Mistake
    lie: Lie
    quiz: list[Question] = Field(min_length=2, max_length=3)
    builder: Builder | None
    question: text_field(160)
    hint: text_field(200)
    at_home: text_field(200)


class LessonDraft(_Draft):
    title: text_field(100)
    opening: text_field(200)
    parts: list[Part] = Field(min_length=3, max_length=4)


@dataclass(frozen=True)
class Origin:
    """Những gì không do LLM viết."""

    tag: str  # nằm trong mọi mã của bài, để bài nào cũng có mã riêng
    grade: int
    textbook_series: str
    source_label: str  # "SGK Toán 3, trang 60–62"
    topic: str | None = None
    topic_name: str | None = None
    approved: bool = False


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", strip_accents(text).lower()).strip("-")[:48].strip("-") or "bai-hoc"


def to_bundle(d: LessonDraft, o: Origin) -> Bundle:
    concept = slug(d.title) if o.topic else f"{slug(d.title)}-{o.tag}"  # thư viện chung: mỗi tên bài chỉ có một
    done = {"teacher_approved": o.approved}
    kus, mistakes, cards, quiz = [], [], [], []
    for i, p in enumerate(d.parts, 1):
        ku, own = f"ku_{o.tag}_{i}", {"concept_id": concept, "ku_id": f"ku_{o.tag}_{i}", **done}
        kus.append(
            {
                "ku_id": ku, "title": p.title, "goal": p.goal, "evidence_type": "rule", "claim_kinds": [],
                "naive_prompt": p.question, "hint_text": p.hint, "parent_prompt": p.at_home, "is_core": True,
                "rule_builder": _builder(p.builder, f"misc_{o.tag}_{i}_nham") if p.builder else None,
            }
        )  # fmt: skip
        ladder = {"counterexample": p.mistake.try_it, "right": p.mistake.right, "wrong": p.mistake.wrong}
        work = {"problem": p.lie.problem, "steps": p.lie.steps, "error_step": p.lie.wrong_step}
        mistakes += [
            {"misconception_id": f"misc_{o.tag}_{i}_nham", "type": "misunderstanding", "statement": p.mistake.says,
             "ladder": ladder, **own},
            {"misconception_id": f"misc_{o.tag}_{i}_bo", "type": "fake_fact", "statement": p.lie.says, "work": work, **own},
        ]  # fmt: skip
        cards.append(
            {"knowledge_card_id": f"card_{o.tag}_{i}", "rule_text": p.rule, "example_text": p.example,
             "common_trap": p.trap, "secret_words": p.secret_words, "source_ref": o.source_label[:120], **own}
        )  # fmt: skip
        for n, q in enumerate(p.quiz, 1):
            right, wrong = ("A", "B") if (i + n) % 2 else ("B", "A")
            texts = {right: (q.correct, None), wrong: (q.wrong, f"misc_{o.tag}_{i}_nham"), "C": (NOT_TAUGHT, "not_taught")}
            quiz.append(
                {
                    "quiz_item_id": f"q_{o.tag}_{i}_{n}", "concept_id": concept, "question_text": q.text,
                    "required_ku_ids": [ku], "correct_option_id": right, "not_taught_option_id": "C",
                    "difficulty": n, **done,
                    "options": [
                        {"id": key, "text": texts[key][0], "maps_to_misconception_id": texts[key][1]} for key in "ABC"
                    ],
                }
            )  # fmt: skip
    return Bundle.model_validate(
        {
            "topic": {
                "content_version": "1.0.0", "textbook_series": o.textbook_series, "subject": "toan", "grade": o.grade,
                "topic": o.topic or f"bai-{o.tag}", "topic_name": o.topic_name or d.title,
                "concepts": [
                    {"concept_id": concept, "title": d.title, "order_index": 1, "prerequisite": None, **done,
                     "warmup": {"prompt": d.opening, "widget": None}, "knowledge_units": kus}
                ],
            },
            "misconceptions": mistakes,
            "cards": cards,
            "quiz_items": quiz,
        }
    )  # fmt: skip


def _builder(b: Builder, mistake: str) -> dict[str, Any]:
    """Hai cách lắp do người soạn nêu là đúng và nhầm; mọi cách còn lại là chưa rõ."""
    outcomes = []
    for combo in itertools.product((1, 2), repeat=len(b.slots)):
        pick = {f"o{i}": f"t{choice}" for i, choice in enumerate(combo, 1)}
        if list(combo) == b.right:
            outcomes.append({"pick": pick, "result": "correct", "check": b.right_sum})
        elif list(combo) == b.mistake:
            outcomes.append({"pick": pick, "result": mistake, "check": b.mistake_sum})
        else:
            outcomes.append({"pick": pick, "result": "unclear", "check": None})
    return {
        "frame": re.sub(r"\{(\d)\}", r"{o\1}", b.frame),
        "slots": [
            {"id": f"o{i}", "options": [{"id": f"t{n}", "text": text} for n, text in enumerate(slot, 1)]}
            for i, slot in enumerate(b.slots, 1)
        ],
        "outcomes": outcomes,
    }


def tidy(d: LessonDraft, o: Origin, *, last: bool) -> LessonDraft:
    """Gỡ những chỗ hỏng nhỏ mà code gỡ được, để khỏi mất một lượt hỏi lại AI: từ khóa không có trong quy tắc; và ở lượt
    cuối, trò Lắp thẻ còn lỗi thì bỏ hẳn (bài học vẫn chạy đủ khi thiếu trò này)."""
    parts = []
    for p in d.parts:
        words = []
        for word in p.secret_words:
            at = p.rule.lower().find(word.lower())
            if at >= 0 and (exact := p.rule[at : at + len(word)]) not in words:
                words.append(exact)
        parts.append(p.model_copy(update={"secret_words": words}))
    d = d.model_copy(update={"parts": parts})
    return without_builders(d, {part_of(f, o.tag) for f in audit(d, o) if f.rule == "A19" and f.blocking}) if last else d


def without_builders(d: LessonDraft, broken: set[int | None]) -> LessonDraft:
    parts = [p.model_copy(update={"builder": None}) if i in broken else p for i, p in enumerate(d.parts, 1)]
    return d.model_copy(update={"parts": parts})


# ---------- Kiểm toán ----------


def audit(d: LessonDraft, o: Origin, source_text: str = "") -> list[Finding]:
    """Luật của kho nội dung (§11.9.3), thêm A23: không chép nguyên văn tài liệu gốc."""
    problems = _builder_problems(d, o)
    if problems:  # khung hỏng thì không dựng được bộ YAML: bỏ riêng trò đó ra để vẫn thấy hết lỗi của phần còn lại
        d = without_builders(d, {part_of(f, o.tag) for f in problems})
    try:
        bundle = to_bundle(d, o)
    except ValidationError as exc:
        return problems + [Finding("A1", ".".join(map(str, e["loc"])), e["msg"]) for e in exc.errors()]
    solved = {f"misc_{o.tag}_{i}_bo": p.lie.right for i, p in enumerate(d.parts, 1) if p.lie.right}
    solved |= {f"q_{o.tag}_{i}_{n}": q.solve for i, p in enumerate(d.parts, 1) for n, q in enumerate(p.quiz, 1) if q.solve}
    return (
        problems
        + audit_bundle(bundle, solved)
        + _not_really_wrong(d, o)
        + _answer_keys(d, o)
        + _copied(d, o, source_text)
        + _off_page(d, o, source_text)
    )


def _builder_problems(d: LessonDraft, o: Origin) -> list[Finding]:
    out = []
    for i, p in enumerate(d.parts, 1):
        b = p.builder
        if b is None:
            continue
        where, size = f"ku_{o.tag}_{i}", len(b.slots)
        if (
            sorted(re.findall(r"\{([^{}]*)\}", b.frame)) != [str(n) for n in range(1, size + 1)]
            or b.frame.count("{") != size
        ):
            out.append(Finding("A19", where, "khung câu phải có đúng một chỗ trống cho mỗi ô thẻ"))
        for pick in (b.right, b.mistake):
            if len(pick) != size or any(n not in (1, 2) for n in pick):
                out.append(Finding("A19", where, "chưa chọn đủ thẻ cho từng ô"))
                break
        else:
            if b.right == b.mistake:
                out.append(Finding("A19", where, "cách lắp đúng và cách lắp nhầm đang giống nhau"))
    return out


def _not_really_wrong(d: LessonDraft, o: Origin) -> list[Finding]:
    """A24: câu Bơ nói sai phải sai thật, bài làm phải dẫn tới câu đó, và hai bên đúng/nhầm phải là cùng một bài."""
    out = []
    for i, p in enumerate(d.parts, 1):
        lie, where = p.lie, f"misc_{o.tag}_{i}_bo"
        wrong_maths = [c for text in (lie.says, *lie.steps) for c in extract_claims(text) if verify(c) is False]
        if lie.right and any(child_is_right(c) is False for c in extract_claims(lie.right)):
            out.append(Finding("A24", where, f"lời giải đúng của bài Bơ làm lại tính sai: “{lie.right}”"))
        elif lie.right and not wrong_maths and _same(lie.says, lie.right):
            message = f"câu Bơ nói “{lie.says}” ra đúng kết quả của lời giải đúng “{lie.right}”, nên không phải câu sai"
            out.append(Finding("A24", where, message, blocking=False))
        said, last = ending(lie.says), values(lie.steps[-1])
        if said and last and said[0] not in last | {(ending(lie.steps[-1]) or said)[0]} and not extract_claims(lie.says):
            message = f"bước cuối “{lie.steps[-1]}” không ra kết quả trong câu Bơ nói “{lie.says}”"
            out.append(Finding("A24", where, message, blocking=False))
        good, bad = values(p.mistake.right), values(p.mistake.wrong)
        if good.isdisjoint(bad) and extract_claims(p.mistake.right) and extract_claims(p.mistake.wrong):
            message = f"hai bên phải là cùng một bài: “{p.mistake.right}” và “{p.mistake.wrong}”"
            out.append(Finding("A24", f"misc_{o.tag}_{i}_nham", message, blocking=False))
    return out


def _answer_keys(d: LessonDraft, o: Origin) -> list[Finding]:
    """A24: đáp án phải khớp lời giải. Đáp án sai mà lọt thì bé dạy đúng, Bơ lại bị chấm sai."""
    out = []
    for i, p in enumerate(d.parts, 1):
        for n, q in enumerate(p.quiz, 1):
            if not q.solve:
                continue
            where, claims, right = f"q_{o.tag}_{i}_{n}", extract_claims(q.solve), ending(q.correct)
            if any(verify(c) is False for c in claims):
                out.append(Finding("A24", where, f"câu {n}: lời giải tính sai: “{q.solve}”"))
            elif claims and right and right[0] not in values(q.solve) | {ending(q.solve)[0]} | _after_comma(q.solve):
                message = f"câu {n}: đáp án đúng ghi “{q.correct}” nhưng lời giải ra “{q.solve}”"
                out.append(Finding("A24", where, message))
            elif claims and _is_result(claims[-1]) and _same(q.wrong, q.solve) and not _same(q.correct, q.solve):
                message = f"câu {n}: đáp án sai “{q.wrong}” lại là kết quả của lời giải “{q.solve}”"
                out.append(Finding("A24", where, message))
    return out


def _after_comma(text: str) -> set[int]:
    """Câu hỏi điền chữ số "4,7 = 4,…" có đáp án "70": phần sau dấu phẩy của 4,70."""
    return {int(digits) for digits in re.findall(r"\d,(\d+)", text)}


def _is_result(claim: Claim) -> bool:
    """Số cuối của "6 chục lớn hơn 5 chục nên 65 > 56" là vế để so, không phải đáp số."""
    return claim.number is None or " = " in claim.number.text


def _same(says: str, right: str) -> bool:
    claims = extract_claims(says)
    if claims and claims[-1].number is None:
        return False  # phân số đã có A7 kiểm
    return same_result(says, right) is True


def _off_page(d: LessonDraft, o: Origin, source_text: str) -> list[Finding]:
    """A25: phần nào hầu như không có từ nào của trang nguồn thì có thể AI tự nghĩ ra."""
    source = _words(source_text)
    if len(source) < MIN_SOURCE_WORDS:
        return []
    out = []
    for i, p in enumerate(d.parts, 1):
        if shared(p, set(source)) < MIN_SHARED:
            message = "phần này hầu như không dùng từ nào trong các trang đã chọn, xem AI có lấy từ chỗ khác không"
            out.append(Finding("A25", f"card_{o.tag}_{i}", message, blocking=False))
    return out


def shared(p: Part, source: set[str]) -> float:
    said = {w for w in _words(f"{p.title} {p.rule}") if not w.isdigit() and len(w) > 1}
    return len(said & source) / max(1, len(said))


def _copied(d: LessonDraft, o: Origin, source_text: str) -> list[Finding]:
    source = _words(source_text)
    seen = {tuple(source[i : i + OVERLAP_WORDS]) for i in range(len(source) - OVERLAP_WORDS + 1)}
    if not seen:
        return []
    out = []
    for i, p in enumerate(d.parts, 1):
        texts = [p.rule, p.example, p.question, p.mistake.says, p.lie.says, *(q.text for q in p.quiz)]
        for text in texts:
            said = _words(text)
            if any(tuple(said[n : n + OVERLAP_WORDS]) in seen for n in range(len(said) - OVERLAP_WORDS + 1)):
                message = f"giống hệt tài liệu gốc, nên viết lại: “{text}”"
                out.append(Finding("A23", f"card_{o.tag}_{i}", message, blocking=False))
    return out


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def part_of(finding: Finding, tag: str) -> int | None:
    """Phần (đếm từ 1) mà mục kiểm toán nói tới; None là cả bài."""
    m = re.search(rf"_{re.escape(tag)}_(\d)", finding.where) or re.match(r"parts\.(\d)", finding.where)
    if m is None:
        return None
    return int(m.group(1)) + (1 if finding.where.startswith("parts.") else 0)


def report(findings: list[Finding], tag: str) -> list[dict[str, Any]]:
    """Các mục "không có phép tính để kiểm" gom thành một dòng cho mỗi phần: hai mươi dòng giống nhau thì không ai đọc."""
    unread: dict[int | None, set[str]] = {}
    rows = []
    for f in sorted(findings, key=lambda f: not f.blocking):
        part = part_of(f, tag)
        if f.rule == "A12" and f.message in (UNREAD, UNREAD_LIE, UNREAD_ANSWER):
            unread.setdefault(part, set()).add(_place(f.where))
        else:
            rows.append({"rule": f.rule, "part": part, "message": f.message, "blocking": f.blocking})
    for part, places in sorted(unread.items(), key=lambda x: x[0] or 0):
        message = f"Máy không tự kiểm được đúng sai ở: {_listed(places)}."
        rows.append({"rule": "A12", "part": part, "message": message, "blocking": False})
    return rows


def _place(where: str) -> str:
    if where.startswith("q_"):
        return f"câu hỏi {where.rsplit('_', 1)[1]}"
    return "chỗ dễ nhầm" if where.endswith("_nham") else "câu Bơ nói sai" if where.endswith("_bo") else "trò Lắp thẻ"


def _listed(places: set[str]) -> str:
    order = ("chỗ dễ nhầm", "câu Bơ nói sai", "trò Lắp thẻ")
    names = [p for p in order if p in places] + sorted(places - set(order))
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} và {names[-1]}"
