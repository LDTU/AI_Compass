"""Bộ kiểm toán tất định cho nội dung (§11.9.3). Chạy: python -m content.audit

Lỗi "chặn" thì không seed được. Cảnh báo đưa cho giáo viên cố vấn đọc kỹ khi duyệt.
"""

from __future__ import annotations

import itertools
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction

from pydantic import ValidationError

from app.engine.math_check import (
    CLAIM_KINDS,
    DETECTOR_KINDS,
    child_is_right,
    extract_claims,
    match_detector,
    normalize,
    verify,
)
from app.engine.safety_guard import ASKS_PERSONAL, is_inappropriate
from content.schema import Bundle, KuSpec, MisconceptionSpec, StockFile, load_all, load_stock

MAX_WORDS = 30
MIN_FAKE_FACTS_PER_CORE_KU = 1
MIN_QUIZ_PER_CORE_KU = 2
MAX_MISCONCEPTIONS = 9  # alias M1..M9 của Analyzer

# Mỗi nhóm engine dùng tới phải có câu, nếu không runtime sẽ lỗi giữa phiên.
STOCK_MINIMUM = {
    "filler": 6, "phase_teaching_intro": 3, "ask_repeat": 6, "ask_rephrase": 2, "nudge": 4, "pause_bye": 1, "ask_example": 6,
    "ask_naive_generic": 6, "ask_widget_meaning": 2, "echo_check": 3, "redirect": 6, "redirect_firm": 2,
    "refuse_help": 4, "stuck_hint": 2, "stuck_draw": 2, "stuck_next": 2,
    "safety_pii": 3, "safety_distress": 1, "safety_abuse": 1, "praise_ack": 8,
    "challenge_announce": 3, "challenge_probe": 4, "truth_card_lead": 3, "reinforce_prompt": 3, "reinforce_retry": 2,
    "hint_review": 3, "quiz_intro": 3, "quiz_react_correct": 2, "quiz_react_bo_right": 2, "quiz_react_wrong": 2,
    "quiz_react_check_card": 2, "quiz_teach_now": 2, "quiz_move_on": 2, "repair_retry": 2, "repair_restate": 2,
    "summary_frame": 3, "ai_lesson_1": 2, "ai_lesson_2": 2, "ai_lesson_3": 2, "notebook_forgot": 1, "error_sorry": 2,
    "rule_together": 2, "rule_confirm": 2, "rule_back": 2, "two_choices": 2, "choice_right": 2, "choice_check": 2,
    "own_words": 2, "tiles_unclear": 2, "mark_found": 2, "mark_later": 2, "mark_fine": 2, "retake_intro": 2,
}  # fmt: skip
MAX_QUOTE = 200  # student_memory_items.evidence_quote
_WHOLE = re.compile(r"(?<![\d/])(\d+) ([+−]) (\d+) = (\d+)(?![\d/])")
_GENDERED = re.compile(r"\b(?:thầy|cô|cậu|cô bé|cậu bé|anh|chị)\b", re.I)


@dataclass(frozen=True)
class Finding:
    rule: str
    where: str
    message: str
    blocking: bool = True

    def __str__(self) -> str:
        return f"[{'CHẶN' if self.blocking else 'xem lại'}] {self.rule} {self.where}: {self.message}"


# Các mục A12 chỉ có nghĩa "ở đây không có phép tính để máy kiểm". Nơi hiện cho giáo viên gom chúng thành một dòng
UNREAD = "code không kiểm được ví dụ này, người duyệt đọc kỹ"
UNREAD_LIE = "không kiểm được bằng code, giáo viên đọc kỹ"
UNREAD_ANSWER = "đáp án không kiểm được bằng code, giáo viên đọc kỹ"


def _fits(text: str | None, m: MisconceptionSpec) -> bool:
    """Phép tính sai trong `text` đúng là lỗi `m`. Lỗi không có detector thì chỉ cần sai."""
    wrong = [c for c in extract_claims(text or "") if verify(c) is False]
    return bool(wrong) and (m.detector_json is None or any(match_detector(c, m.detector_json.kind) for c in wrong))


# Chỗ trống phải điền. Dấu "?" chỉ là chỗ trống khi đứng cạnh một dấu phép tính, còn lại là dấu hết câu hỏi
_BLANK = re.compile(r"…|\.{3}|_{2,}|(?<=[=<>+\-−–×x*:÷(])\s*\?|\?(?=\s*(?:[=<>+\-−–×*:÷]|[^\W\d_]{1,3}[²³23]?\s*[.=]?\s*$))")
_REST = re.compile(r"\(\s*dư\s*(?:\?|…|\.{3}|_{2,})\s*\)|\bdư\s*(?:\?|…|\.{3}|_{2,})")
# Biểu thức đứng cuối câu hỏi: "Tính 1/4 + 2/9", "36 × 11?"
_SUM_AT_END = re.compile(r"(?<![\d:,./])\(?\d[\d\s.,/()]*(?:[+\-−–×x*:÷][\d\s.,/()]*\d[\d\s.,/()]*)+[?.\s]*$")
_LAST_NUMBER = re.compile(r"(?<![\w,.])(\d+(?:[. ]\d{3})*(?:,\d+)?)(?!\d)[\s()]*([^\W\d_]+[²³23]?(?:/[^\W\d_]+)?|%)?")


_DIGIT_WORD = r"(?:không|một|mốt|hai|ba|bốn|tư|năm|lăm|sáu|bảy|tám|chín|mười)"
_SPELLED_OUT = re.compile(rf"\b{_DIGIT_WORD}\s+(?:nghìn|trăm|mươi)\b[^\d]*$", re.I)


def _answered(question: str, answer: str) -> str:
    """ "25 × 4 = ?" hay "Tính 25 × 4" với phương án "100" thành "25 × 4 = 100", để code chấm được."""
    question = _REST.sub("", question)  # "17 : 5 = ? (dư ?)": đáp án "3 dư 2" điền cả hai
    blanks = list(_BLANK.finditer(question))
    if len(blanks) == 1:
        at = blanks[0]
        return f"{question[: at.start()]} {answer} {question[at.end() :]}"
    if not re.search(r"[=<>]", question) and re.match(r"\s*\d", answer) and (m := _SUM_AT_END.search(question)):
        return f"{m.group().strip(' ?.')} = {answer}"
    return answer


def _proved(text: str) -> bool:
    truths = [verify(c) for c in extract_claims(text)]
    return bool(truths) and all(truths)


def values(text: str) -> set[Fraction]:
    """Các số viết trong một câu: "4 m = 40 cm" có 4 và 40; số 2 trong "cm2" là của đơn vị."""
    return {_number(m) for m in _LAST_NUMBER.findall(text)}


def _number(found: tuple[str, str]) -> Fraction:
    return Fraction(re.sub(r"[. ]", "", found[0]).replace(",", "."))


def ending(text: str) -> tuple[Fraction, str] | None:
    """Số cuối cùng trong câu và chữ đơn vị ngay sau nó. Kết quả viết bằng chữ ("67 đọc là bảy mươi sáu") thì không so."""
    if _SPELLED_OUT.search(text):
        return None
    if m := re.search(r"(?<![\w,./])(\d+)/([1-9]\d*)(?!\d)[^\d]*$", text):
        return Fraction(int(m[1]), int(m[2])), ""
    found = _LAST_NUMBER.findall(text)
    return (_number(found[-1]), found[-1][1].lower().replace("2", "²").replace("3", "³")) if found else None


def same_result(text: str, right: str) -> bool | None:
    """Hai bài làm ra cùng một kết quả. "30 m" và "30 m/giây" là khác. None: không so được."""
    a, b = ending(text), ending(right)
    if a is None or b is None:
        return None
    (x, unit), (y, other) = a, b
    if unit == other or not unit or not other:
        return x == y
    return False if x == y else None  # "40 cm" và "0,4 m": để `extract_claims` đổi đơn vị


def _misses(text: str, right: str | None) -> bool:
    """Bài không phải phân số: cái sai có thể là tính đúng nhưng tính nhầm thứ, vd chu vi tam giác mà chỉ cộng hai cạnh.
    Khi đó phép tính trong `text` phải ra kết quả khác với bài làm đúng."""
    claims, good = extract_claims(text), extract_claims(right or "")
    if any(verify(c) is False for c in claims) or same_result(text, right or "") is False:
        return True
    ends = [c.number.sides[-1] if c.number and c.number.sides else None for c in (*claims[-1:], *good[-1:])]
    return len(ends) < 2 or None in ends or ends[0] != ends[1]


def _same_numbers(said: list, step: str) -> bool:
    """Bước cuối cũng sai, và nói về đúng những con số trong câu Bơ nói."""
    wrong = {frozenset(c.number.sides) for c in said if c.number}
    return any(c.number and frozenset(c.number.sides) in wrong for c in extract_claims(step) if verify(c) is False)


def audit_bundle(b: Bundle, solved: Mapping[str, str] | None = None) -> list[Finding]:
    """`solved`: lời giải đúng của bài Bơ làm sai (theo mã lỗi) và của câu quiz (theo mã câu). Có nó
    thì biết được câu Bơ nói tuy tính đúng nhưng trả lời sai bài: "Ô tô đi được 40 : 5 = 8 km" trong khi phải nhân."""
    out: list[Finding] = []
    solved = solved or {}

    def fail(rule: str, where: str, message: str) -> None:
        out.append(Finding(rule, where, message))

    def warn(rule: str, where: str, message: str) -> None:
        out.append(Finding(rule, where, message, blocking=False))

    concepts = {c.concept_id: c for c in b.topic.concepts}
    ku_concept = {k.ku_id: c.concept_id for c in b.topic.concepts for k in c.knowledge_units}
    kus = {k.ku_id: k for c in b.topic.concepts for k in c.knowledge_units}
    mcs = {m.misconception_id: m for m in b.misconceptions}
    # Bài phân số khai báo `claim_kinds` nên mọi ví dụ phải kiểm được. Bài khác (hình học, đo lường…) có thể có ví dụ
    # bằng lời: code không đọc được phép tính nào thì cảnh báo A12, người duyệt phải tự đọc
    on_card: defaultdict[str, set[str]] = defaultdict(set)
    for card in b.cards:
        on_card[card.ku_id] |= {str(c) for c in extract_claims(f"{card.rule_text}. {card.example_text}")}
    strict = {c.concept_id: any(k.claim_kinds for k in c.knowledge_units) for c in b.topic.concepts}

    codes = [*concepts, *(k.ku_id for c in b.topic.concepts for k in c.knowledge_units)]
    codes += [m.misconception_id for m in b.misconceptions] + [c.knowledge_card_id for c in b.cards]
    codes += [q.quiz_item_id for q in b.quiz_items]
    for code, n in Counter(codes).items():
        if n > 1:
            fail("A1", code, "mã bị trùng")

    def linked(where: str, concept_id: str, ku_ids: list[str]) -> bool:
        bad = [k for k in ku_ids if ku_concept.get(k) != concept_id]
        if concept_id not in concepts or bad:
            fail("A1", where, f"tham chiếu không tồn tại hoặc thuộc khái niệm khác: {bad or concept_id}")
            return False
        return True

    def text_ok(where: str, text: str) -> None:
        if any(f.den == 0 for f in normalize(text)[1]):
            fail("A3", where, "có phân số mẫu 0")
        if is_inappropriate(text):
            fail("A10", where, f"từ ngữ không phù hợp với trẻ: {text!r}")
        if any(len(s.split()) > MAX_WORDS for s in re.split(r"[.?!]", text)):
            warn("A10", where, f"có câu dài hơn {MAX_WORDS} từ")

    def audit_builder(k: KuSpec, mcs: dict[str, MisconceptionSpec]) -> None:
        rb, where = k.rule_builder, k.ku_id
        slots = {s.id: {o.id: o.text for o in s.options} for s in rb.slots}
        if set(re.findall(r"\{(\w+)\}", rb.frame)) != set(slots) or len(slots) != len(rb.slots):
            return fail("A19", where, "khung câu và các ô không khớp nhau")
        if any(len(s.options) != len(slots[s.id]) for s in rb.slots):
            return fail("A19", where, "một ô có hai thẻ trùng mã")
        combos = {tuple(sorted(zip(slots, c, strict=True))) for c in itertools.product(*slots.values())}
        picks = [tuple(sorted(o.pick.items())) for o in rb.outcomes]
        if set(picks) != combos or len(picks) != len(combos):
            fail("A19", where, f"phải kết luận đủ {len(combos)} cách lắp, mỗi cách một lần")
        if sum(o.result == "correct" for o in rb.outcomes) != 1:
            fail("A19", where, "phải có đúng một cách lắp đúng")
        right = next((o.check for o in rb.outcomes if o.result == "correct"), None)
        for o in rb.outcomes:
            sentence = rb.frame.format(**{s: slots[s].get(v, "") for s, v in o.pick.items() if s in slots})
            text_ok(where, sentence)
            if len(sentence) > MAX_QUOTE:
                fail("A19", where, f"câu lắp xong dài hơn {MAX_QUOTE} chữ")
            truths = [verify(c) for c in extract_claims(o.check or "")]
            loose = not strict[ku_concept[k.ku_id]]
            if o.result == "correct":
                if loose and not truths:
                    warn("A12", where, UNREAD)
                elif truths != [True]:
                    fail("A19", where, "cách lắp đúng cần `check` là một phép tính đúng")
            elif o.result != "unclear":
                mc = mcs.get(o.result)
                if mc is None or mc.type != "misunderstanding" or mc.ku_id != k.ku_id:
                    fail("A19", where, f"{o.result} không phải lỗi hiểu sai của phần này")
                    continue
                if loose and (not truths or _misses(o.check or "", right)):
                    if False not in truths:
                        warn("A12", where, UNREAD)
                elif truths != [False] or not _fits(o.check, mc):
                    fail("A19", where, f"`check` của {o.result} phải là một phép tính sai đúng kiểu lỗi đó: {o.check!r}")
                if mc.ladder is None:
                    warn("A19", where, f"{o.result} chưa có thang cứu trợ")

    def audit_ladder(m: MisconceptionSpec) -> None:
        where, lad = m.misconception_id, m.ladder
        if m.type != "misunderstanding":
            return fail("A21", where, "thang cứu trợ chỉ dành cho lỗi hiểu sai của bé")
        for text in (lad.counterexample, lad.right, lad.wrong):
            text_ok(where, text)
        loose = not strict.get(m.concept_id)
        for name, text in (("counterexample", lad.counterexample), ("wrong", lad.wrong)):
            claims = extract_claims(text)
            if loose and (not claims or _misses(text, lad.right)):
                if not any(verify(c) is False for c in claims):
                    warn("A12", where, UNREAD)
            elif [verify(c) for c in extract_claims(text)].count(False) != 1 or not _fits(text, m):
                fail("A21", where, f"`{name}` phải có đúng một phép tính sai, đúng kiểu lỗi này: {text!r}")
        truths = [verify(c) for c in extract_claims(lad.right)]
        if loose and not truths:
            warn("A12", where, UNREAD)
        elif not truths or not all(truths):
            fail("A21", where, f"`right` phải kiểm được và đúng: {lad.right!r}")

    def audit_work(m: MisconceptionSpec) -> None:
        where, w = m.misconception_id, m.work
        if m.type != "fake_fact":
            return fail("A22", where, "bài làm trong vở chỉ dành cho câu Bơ nói sai")
        loose = not strict.get(m.concept_id)
        if w.error_step > len(w.steps):
            return fail("A22", where, "error_step lớn hơn số bước")
        for i, text in enumerate(w.steps, 1):
            text_ok(where, text)
            if i < w.error_step and any(verify(c) is False for c in extract_claims(text)):
                fail("A22", where, f"bước {i} đã sai trước error_step")
            for a, op, b_, total in _WHOLE.findall(text) if not loose else ():
                if (int(a) + int(b_) if op == "+" else int(a) - int(b_)) != int(total):
                    fail("A22", where, f"bước {i} tính nhầm số tự nhiên")
        said = [c for c in extract_claims(m.statement) if verify(c) is False]
        if said and not {str(c) for c in said} & {str(c) for c in extract_claims(w.steps[-1])}:
            if not loose:
                fail("A22", where, "bước cuối phải ra đúng kết quả Bơ nói sai")
            elif _same_numbers(said, w.steps[-1]):
                pass  # "Vậy 0,70 > 0,7" và "0,7 nhỏ hơn 0,70" là một ý
            elif same_result(w.steps[-1], m.statement) is False and ending(m.statement)[0] not in values(w.steps[-1]):
                fail("A22", where, f"bước cuối {w.steps[-1]!r} phải ra đúng kết quả sai trong câu {m.statement!r}")

    for c in b.topic.concepts:
        if sum(k.is_core for k in c.knowledge_units) < 2:
            fail("A2", c.concept_id, "cần ít nhất 2 KU lõi")
        if c.prerequisite and (p := concepts.get(c.prerequisite)) is None:
            fail("A1", c.concept_id, f"không có khái niệm {c.prerequisite}")
        elif c.prerequisite and p.order_index >= c.order_index:
            fail("A1", c.concept_id, "khái niệm ôn phải đứng trước")
        own = [m for m in b.misconceptions if m.concept_id == c.concept_id]
        if len(own) > MAX_MISCONCEPTIONS:
            fail("A13", c.concept_id, f"{len(own)} lỗi, tối đa {MAX_MISCONCEPTIONS}")
        text_ok(c.concept_id, c.warmup.prompt)
        for k in c.knowledge_units:
            if bad := set(k.claim_kinds) - CLAIM_KINDS:
                fail("A16", k.ku_id, f"claim_kinds không hợp lệ: {sorted(bad)}")
            if k.evidence_type != "rule" and not k.claim_kinds:
                fail("A16", k.ku_id, "KU chứng minh bằng ví dụ phải khai báo claim_kinds")
            for text in (k.naive_prompt, k.hint_text, k.parent_prompt):
                text_ok(k.ku_id, text)
                told = {str(c) for c in extract_claims(text)}
                at_home = text is k.parent_prompt  # hỏi ở nhà, sau buổi học: nhắc lại phép tính trên thẻ thì không lộ gì
                if told and (strict[c.concept_id] or (told & on_card[k.ku_id] and not at_home)):
                    fail("A17", k.ku_id, f"câu hỏi/gợi ý chứa mệnh đề toán, dễ lộ đáp án: {text!r}")
                elif told:  # đưa sẵn một phép tính khác làm dữ kiện thì có thể không lộ gì
                    warn("A17", k.ku_id, f"câu hỏi/gợi ý có sẵn một phép tính, xem có lộ đáp án không: {text!r}")
            if k.rule_builder:
                audit_builder(k, mcs)
            if not k.is_core:
                continue
            if sum(m.ku_id == k.ku_id and m.type == "fake_fact" for m in own) < MIN_FAKE_FACTS_PER_CORE_KU:
                fail("A14", k.ku_id, "thiếu câu nói sai (fake_fact) cho pha Bắt lỗi")
            if sum(k.ku_id in q.required_ku_ids for q in b.quiz_items) < MIN_QUIZ_PER_CORE_KU:
                fail("A15", k.ku_id, f"cần ít nhất {MIN_QUIZ_PER_CORE_KU} câu quiz")
            if not any(card.ku_id == k.ku_id for card in b.cards):
                fail("A18", k.ku_id, "thiếu Thẻ Sự Thật")

    for m in b.misconceptions:
        where = m.misconception_id
        if not linked(where, m.concept_id, [m.ku_id]):
            continue
        text_ok(where, m.statement)
        if m.detector_json and m.detector_json.kind not in DETECTOR_KINDS:
            fail("A16", where, f"detector không hợp lệ: {m.detector_json.kind}")
        if m.ladder:
            audit_ladder(m)
        if m.work:
            audit_work(m)
        if m.type == "fake_fact":
            claims = [c for c in extract_claims(m.statement) if verify(c) is not None]
            answer = solved.get(where) if not strict.get(m.concept_id) else None
            if any(verify(c) is not False for c in claims) and not (answer and _misses(m.statement, answer)):
                good = ", ".join(repr(str(c)) for c in claims if verify(c))
                fail("A7", where, f"câu Bơ nói sai lại chứa phép tính đúng: {good}")
            if not claims and not (answer and _proved(answer) and same_result(m.statement, answer) is False):
                warn("A12", where, UNREAD_LIE)
            elif m.detector_json and not any(match_detector(c, m.detector_json.kind) for c in claims):
                fail("A7", where, f"không khớp detector {m.detector_json.kind} đã khai báo")

    for card in b.cards:
        where = card.knowledge_card_id
        if not linked(where, card.concept_id, [card.ku_id]):
            continue
        for text in filter(None, (card.rule_text, card.example_text, card.common_trap)):
            text_ok(where, text)
            if any(child_is_right(c) is False for c in extract_claims(text)):
                fail("A4", where, f"mệnh đề sai: {text!r}")
        for word in card.secret_words:
            if word not in card.rule_text:
                fail("A20", where, f"chữ mực tàng hình {word!r} không có trong quy tắc")
        if card.reinforce_widget_json and card.reinforce_widget_json.target_shaded > card.reinforce_widget_json.parts:
            fail("A9", where, "tô nhiều hơn số phần")
        if "chờ" in card.source_ref:
            warn("A8", where, "số trang SGK chờ ghi hoặc đối chiếu")

    for q in b.quiz_items:
        where = q.quiz_item_id
        if not linked(where, q.concept_id, q.required_ku_ids):
            continue
        ids = [o.id for o in q.options]
        if len(set(ids)) != len(ids):
            fail("A1", where, "trùng mã phương án")
        named = [q.correct_option_id, q.not_taught_option_id, q.fallback_wrong_option_id]
        if missing := [i for i in named if i and i not in ids]:
            fail("A6", where, f"phương án {missing} không tồn tại")
            continue
        if not (q.not_taught_option_id or q.fallback_wrong_option_id):
            fail("A6", where, "cần not_taught_option_id hoặc fallback_wrong_option_id")
        if len({o.text for o in q.options}) != len(q.options):
            fail("A5", where, "hai phương án giống nhau")
        text_ok(where, q.question_text)
        said_by = {
            o.id: o.text
            if extract_claims(o.text) or o.maps_to_misconception_id == "not_taught"
            else _answered(q.question_text, o.text)
            for o in q.options
        }
        right_said = said_by[q.correct_option_id]
        for o in q.options:
            text_ok(where, o.text)
            said = said_by[o.id]
            truths = [t for c in extract_claims(said) if (t := child_is_right(c)) is not None]
            correct = o.id == q.correct_option_id
            if truths and all(truths) and not correct and not strict[q.concept_id] and _misses(said, right_said):
                warn("A12", where, f"phương án sai là một phép tính đúng, xem có trả lời sai câu hỏi không: {o.text!r}")
            elif truths and all(truths) != correct:
                fail("A5", where, f"phương án {o.id} {'tính sai' if correct else 'lại đúng'}: {said!r}")
            if correct:
                if o.maps_to_misconception_id is not None:
                    fail("A6", where, "đáp án đúng không được gắn lỗi")
                worked = solved.get(where, "")
                if not truths and not (_proved(worked) and same_result(o.text, worked)):
                    warn("A12", where, UNREAD_ANSWER)
            elif o.id == q.not_taught_option_id:
                if o.maps_to_misconception_id != "not_taught":
                    fail("A6", where, f"phương án {o.id} phải gắn not_taught")
            elif (mc := mcs.get(o.maps_to_misconception_id or "")) is None:
                fail("A6", where, f"phương án nhiễu {o.id} chưa gắn lỗi")
            elif mc.ku_id not in q.required_ku_ids:
                fail("A6", where, f"phương án {o.id} gắn lỗi của {mc.ku_id}, Bơ không bao giờ chọn tới")
    if len({kus[k].title for k in kus}) != len(kus):
        warn("A11", b.topic.topic, "có KU trùng tiêu đề")
    return out


def audit_together(bundles: list[Bundle]) -> list[Finding]:
    """Mã khái niệm là địa chỉ của bài học nên không được trùng giữa các chủ đề."""
    seen = Counter(c.concept_id for b in bundles for c in b.topic.concepts)
    return [Finding("A1", code, "mã khái niệm có ở hai chủ đề") for code, n in seen.items() if n > 1]


def audit_stock(stock: StockFile) -> list[Finding]:
    out: list[Finding] = []
    counts = Counter(line.category for line in stock.lines)
    for category, need in STOCK_MINIMUM.items():
        if counts[category] < need:
            out.append(Finding("S1", category, f"có {counts[category]} câu, cần {need}"))
    for category in set(counts) - set(STOCK_MINIMUM):
        out.append(Finding("S1", category, "nhóm không được engine dùng", blocking=False))
    for field in ("id", "text"):
        for value, n in Counter(getattr(line, field) for line in stock.lines).items():
            if n > 1:
                out.append(Finding("S2", value, f"{field} bị trùng"))
    for line in stock.lines:
        if "{" in line.text:
            out.append(Finding("S3", line.id, "câu soạn sẵn không được chứa biến"))
        if _GENDERED.search(line.text):
            out.append(Finding("S4", line.id, "đại từ đoán giới tính/vai của bé"))
        asks = ASKS_PERSONAL.search(line.text) and line.category != "safety_pii"
        if is_inappropriate(line.text) or asks:
            out.append(Finding("S5", line.id, "từ ngữ không phù hợp"))
        if extract_claims(line.text):
            out.append(Finding("S6", line.id, "câu dùng chung không được chứa mệnh đề toán"))
    return out


def main() -> int:
    try:
        bundles, stock = load_all(), load_stock()
    except ValidationError as exc:
        print(f"[CHẶN] A1 sai khuôn dữ liệu:\n{exc}")
        return 1
    findings = [f for b in bundles for f in audit_bundle(b)] + audit_together(bundles) + audit_stock(stock)
    for finding in sorted(findings, key=lambda f: not f.blocking):
        print(finding)
    blocking = sum(f.blocking for f in findings)
    print(
        f"{len(bundles)} chủ đề, {sum(len(b.topic.concepts) for b in bundles)} khái niệm, "
        f"{sum(len(b.quiz_items) for b in bundles)} câu quiz, {len(stock.lines)} câu soạn sẵn: "
        f"{blocking} lỗi chặn, {len(findings) - blocking} mục cần giáo viên xem"
        + (" · BẢN NHÁP, giáo viên chưa duyệt" if any(b.is_draft for b in bundles) or not stock.teacher_approved else "")
    )
    return 1 if blocking else 0


if __name__ == "__main__":
    sys.exit(main())
