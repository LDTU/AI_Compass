"""Trò chuyện với Bơ (§11.10): bé kiểm tra bài cũ, dạy thêm, bắt lỗi. Hàm thuần, không I/O.

LLM đọc lời bé và trả một JSON: ý định, ghi chú nào liên quan, bé đã chỉ ra chỗ sai chưa, câu nói của Bơ. Mọi quyết định
nằm ở `decide`: Bơ biết hay chưa biết, giữ ý hay nhận sai, ghi thêm điều gì, khi nào hiện Thẻ Sự Thật.

Bất biến:
* Bơ chỉ nói sai bằng câu nhầm lẫn đã soạn trong bài, và câu đó luôn khép lại bằng Thẻ Sự Thật.
* Bơ không trả lời điều chưa được dạy.
* Bé chỉ nói "sai" mà chưa chỉ ra chỗ nào thì Bơ giữ ý.
* Phép toán sai không vào trí nhớ.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.engine.math_check import Claim, child_is_right, extract_claims, strip_accents
from app.engine.recall import FORGOTTEN
from app.engine.safety_guard import ASKS_PERSONAL, BREAKS_PERSONA, has_pii, is_inappropriate

TOP_K = 5
MAX_HOLDS = 2  # giữ ý từng này lần rồi thì cùng bé mở thẻ, không cãi mãi
MAX_REPLY = 240
MAX_FACT = 160
HISTORY = 6

INTENTS = ("ask", "teach", "reject", "agree", "small_talk")
_LEVEL_WORDS = {"nho_ro": "nhớ rõ", "mang_mang": "mang máng", "quen": "gần quên"}


@dataclass(frozen=True)
class Note:
    """Một điều Bơ đang nhớ, đã kèm mức độ thuộc."""

    id: UUID
    topic: str
    content: str
    status: str  # verified | checked | unverified
    level: str
    days: int  # số ngày chưa ôn
    learned_on: date
    ku_id: UUID | None = None
    wrong: str | None = None  # nhầm lẫn thường gặp đã soạn trong bài, Bơ nói ra khi quên

    @property
    def from_lesson(self) -> bool:
        return self.ku_id is not None


@dataclass(frozen=True)
class Standing:
    """Điều Bơ vừa khẳng định và đang bảo vệ."""

    note_id: UUID
    text: str
    wrong: bool = False
    holds: int = 0

    def to_json(self) -> dict[str, Any]:
        return {"note_id": str(self.note_id), "text": self.text, "wrong": self.wrong, "holds": self.holds}

    @classmethod
    def from_json(cls, raw: Mapping[str, Any] | None) -> Standing | None:
        return cls(UUID(raw["note_id"]), raw["text"], raw["wrong"], raw["holds"]) if raw else None


# ---------- Vào và ra của LLM ----------


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class NoteForLlm(_Strict):
    n: str = Field(pattern=r"^N[1-9]$")
    chu_de: str
    noi_dung: str
    nho: str
    hoc_ngay: str
    chua_on: str


class Said(_Strict):
    ai: Literal["bé", "Bơ"]
    noi: str


class ChatContext(_Strict):
    """Mọi thứ được gửi ra ngoài cho một lượt trò chuyện. Không có Thẻ Sự Thật, đáp án hay tên thật."""

    ten_be: str
    ghi_chu: list[NoteForLlm] = Field(max_length=TOP_K)
    bo_vua_noi: str | None = None
    giu_y: bool = False
    truoc_do: list[Said] = Field(max_length=HISTORY)
    be_noi: str


class Verdict(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)

    intent: Literal["ask", "teach", "reject", "agree", "small_talk"]
    note: str | None = None
    points_out: bool = False
    fact: str | None = None
    topic: str | None = None
    conflicts: bool = False
    doubt: bool = False
    safety: bool = False
    reply: str = ""


_NULL_TEXT = {"type": ["string", "null"]}
SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["intent", "note", "points_out", "fact", "topic", "conflicts", "doubt", "safety", "reply"],
    "properties": {
        "intent": {"type": "string", "enum": list(INTENTS)},
        "note": _NULL_TEXT,
        "points_out": {"type": "boolean"},
        "fact": _NULL_TEXT,
        "topic": _NULL_TEXT,
        "conflicts": {"type": "boolean"},
        "doubt": {"type": "boolean"},
        "safety": {"type": "boolean"},
        "reply": {"type": "string"},
    },
}


def day(value: date) -> str:
    return f"{value.day}/{value.month}"


def ago(days: int) -> str:
    return "mới ôn hôm nay" if days == 0 else f"{days} ngày"


def build_context(
    nickname: str, said: str, notes: Sequence[Note], standing: Standing | None, hold: bool, history: Sequence[Said]
) -> ChatContext:
    return ChatContext(
        ten_be=nickname,
        ghi_chu=[
            NoteForLlm(
                n=f"N{i}", chu_de=x.topic, noi_dung=x.content, nho=_LEVEL_WORDS[x.level],
                hoc_ngay=day(x.learned_on), chua_on=ago(x.days),
            )
            for i, x in enumerate(notes, 1)
        ],
        bo_vua_noi=standing.text if standing else None,
        giu_y=hold,
        truoc_do=list(history)[-HISTORY:],
        be_noi=said,
    )  # fmt: skip


def parse_verdict(text: str) -> Verdict | None:
    try:
        return Verdict.model_validate(json.loads(text))
    except (ValueError, ValidationError):
        return None


# ---------- Bé chỉ nói "sai", hay đã chỉ ra chỗ sai ----------

_REJECT = re.compile(
    r"\b(?:sai|nham|khong (?:dung|phai|chinh xac)|chua (?:dung|chinh xac)|k(?:o|hum|hong|hog)? (?:dung|phai)"
    r"|dau (?:co|phai))\b"
)
# Chữ không nói thêm điều gì về chỗ sai. So trên dạng không dấu
_HOLLOW = set(
    "sai nham dung khong ko k khum hong chua phai chinh xac dau co bo oi a roi ma do day nha nhe nhi ne vay the "
    "thoi la thi cau nay kia cai cho loi noi tra tinh lam nho nghi bai het luon that su qua be ban minh to em con "
    "vi no va hay lai xem di u uh um o hihi haha hehe bet ca cung van biet thay ro rang chac chan toan hoan duoc".split()
)


def rejects(said: str) -> bool:
    return bool(_REJECT.search(strip_accents(said).lower()))


def is_bare_rejection(said: str, claims: Sequence[Claim] = ()) -> bool:
    """ "Sai rồi!", "Bơ nhầm rồi, sai bét luôn": bác bỏ mà chưa chỉ ra chỗ nào. Có con số hay có từ hai chữ mang nghĩa trở
    lên thì không tính, để LLM đọc tiếp."""
    plain = strip_accents(said).lower()
    if claims or not _REJECT.search(plain) or re.search(r"\d", plain):
        return False
    return sum(word not in _HOLLOW for word in re.findall(r"[a-z]+", plain)) < 2


# ---------- Câu của LLM có dùng được không ----------

_SENTENCE = re.compile(r"[^.!?…]+(?:[.!?…]+[\"”']?|$)")
_CONCEDES = re.compile(
    r"\b(?:bơ|mình|tớ)\s+(?:\w+\s+){0,3}?(?:nhầm|sai|nhớ lộn|lộn)\b(?! (?:ở )?(?:chỗ|đâu))|\bxin lỗi\b"
    r"|\b(?:bạn(?: nhỏ)?|em|cậu)\s+(?:\w+\s+){0,2}?(?:đúng|nói đúng)(?: rồi)?\b(?!\s+(?:hay|không))",
    re.I,
)
# Bơ giữ ý thì phải mời bé chỉ ra chỗ sai, không chỉ hỏi cho có
_ASKS_WHERE = re.compile(
    r"\bchỗ nào\b|\b(?:vì|tại|làm) sao\b|\bthế nào\b|\bgiải thích\b|\bchỉ (?:cho|giúp|ra)\b|\blý do\b", re.I
)
_KNOWS_NOT = re.compile(r"\bchưa (?:được )?(?:học|biết|dạy|nghe)\b|\bkhông biết\b", re.I)
_COMMON = set(
    "bo ban nho minh oi a o u ne nha nhe nhi do day vay the thi la ma va hay hoac cua cho voi co khong duoc roi con "
    "da dang se nay kia ay gi nao sao vi nen neu khi luc hom ngay ghi vo so nhan nhac hoc noi ke hoi tra loi biet "
    "hieu nghi thay dung sai chua chac lam that qua ghe luon lai them mot cai dieu cau bai tung vua moi truoc sau "
    "xong giup kiem thu xem mang ro quen on len xuong vui cam thich muon can phai rat nhieu it hon cu van cung chi "
    "nguoi".split()
)


def two_sentences(text: str) -> str:
    return "".join(_SENTENCE.findall(" ".join(text.split()))[:2]).strip()


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w+", strip_accents(text).lower())) - _COMMON


def grounded(reply: str, sources: Sequence[str], need: float = 0.6) -> bool:
    """Phần lớn từ có nghĩa trong câu phải có sẵn trong ghi chú hay lời bé: Bơ không tự kể thêm kiến thức."""
    said = _words(reply)
    known = set().union(*(_words(s) for s in sources)) if sources else set()
    return not said or len(said & known) / len(said) >= need


def usable(reply: str, *, names: Sequence[str], echo: Sequence[str], may_compute: bool = False) -> bool:
    """`echo`: những lời đã có trong cuộc trò chuyện, Bơ được nhắc lại mệnh đề toán ở đó dù đúng hay sai.
    `may_compute`: Bơ đang trả lời bằng một ghi chú, được nêu phép tính mới nếu phép tính đó đúng."""
    if not reply or len(reply) > MAX_REPLY or is_inappropriate(reply) or has_pii(reply, names):
        return False
    if ASKS_PERSONAL.search(reply) or BREAKS_PERSONA.search(reply):
        return False
    heard = {(str(c), c.stance) for text in echo for c in extract_claims(text)}
    return all((str(c), c.stance) in heard or (may_compute and child_is_right(c)) for c in extract_claims(reply))


# ---------- Câu soạn sẵn ----------


@lru_cache(maxsize=2)
def load_lines(path: Path) -> dict[str, list[str]]:
    return yaml.safe_load(path.read_text(encoding="utf-8"))["lines"]


# ---------- Quyết định ----------


@dataclass(frozen=True)
class Say:
    text: str
    note_id: UUID | None = None


@dataclass(frozen=True)
class ShowCard:
    ku_id: UUID


@dataclass(frozen=True)
class NewFact:
    content: str
    topic: str
    status: str
    replaces: UUID | None = None


@dataclass
class Outcome:
    intent: str
    stance: str  # để giao diện chọn vẻ mặt: tra_loi | giu_y | nhan_sai | chua_biet | quen | ghi_nho | doi_chieu | tro_chuyen
    items: list[Say | ShowCard] = field(default_factory=list)
    standing: Standing | None = None
    reviewed: UUID | None = None
    fact: NewFact | None = None


@dataclass(frozen=True)
class Turn:
    said: str  # đã che thông tin riêng
    claims: Sequence[Claim]
    notes: Sequence[Note]  # top-k, giống nhất đứng đầu
    standing: Standing | None
    standing_note: Note | None
    lines: Mapping[str, Sequence[str]]
    seed: int
    names: Sequence[str] = ()
    history: Sequence[str] = ()
    pinned: Note | None = None  # bé bấm chọn đúng ghi chú này để hỏi

    def line(self, category: str, note: Note | None = None) -> str:
        options = self.lines[category]
        text = options[self.seed % len(options)]
        if note is None:
            return text
        return text.format(
            topic=_lower(note.topic), content=note.content.rstrip(".! "), day=day(note.learned_on), days=note.days
        )

    @property
    def echo(self) -> list[str]:
        return [self.said, *self.history, *(n.content for n in self.notes), *([self.standing.text] if self.standing else [])]


def _lower(text: str) -> str:
    return text[:1].lower() + text[1:]


def must_hold(turn: Turn) -> bool:
    return turn.standing is not None and is_bare_rejection(turn.said, turn.claims)


def decide(turn: Turn, v: Verdict | None) -> Outcome:
    """`v` là None khi LLM lỗi, quá hạn hoặc hết ngân sách: Bơ vẫn trả lời được bằng câu soạn sẵn."""
    owes = turn.standing is not None and turn.standing.wrong
    if must_hold(turn):
        return _hold(turn, v)
    if turn.pinned:  # nút "đố Bơ": chắc chắn là hỏi bài, không cần LLM đoán ý
        v = Verdict(intent="ask", reply=v.reply if v else "")
    if v is None:
        return _without_llm(turn)
    if turn.standing and v.intent == "reject":
        return _rejected(turn, v)
    if not owes:
        return _reply(turn, v)
    if v.intent == "teach" or _refutes(turn):  # nói luôn điều đúng, không cần chữ "sai"
        return _rejected(turn, v.model_copy(update={"points_out": True}))
    if v.intent == "agree":
        return _settle(turn, "agree", "not_so_fast")
    # Bé chuyển sang chuyện khác: khép câu sai bằng thẻ trước, rồi mới trả lời
    after = _reply(replace_standing(turn), v)
    card = _settle(turn, after.intent, "before_moving")
    after.items = [*card.items, *after.items]
    after.reviewed = after.reviewed or card.reviewed
    return after


def tired(turn: Turn) -> Outcome:
    """Chạm trần trong ngày hoặc hết ngân sách: Bơ xin nghỉ, còn nợ thẻ thì trả ngay."""
    owes = turn.standing is not None and turn.standing.wrong
    out = _settle(turn, "small_talk", "before_moving") if owes else Outcome("small_talk", "tro_chuyen")
    out.items.append(Say(turn.line("tired")))
    return out


def replace_standing(turn: Turn) -> Turn:
    return Turn(**{**turn.__dict__, "standing": None, "standing_note": None})


def _note_of(turn: Turn, v: Verdict) -> Note | None:
    if v.note and re.fullmatch(r"N[1-9]", v.note) and int(v.note[1:]) <= len(turn.notes):
        return turn.notes[int(v.note[1:]) - 1]
    return None


def _refutes(turn: Turn) -> bool:
    return any(child_is_right(c) for c in turn.claims)


def _slips(turn: Turn) -> bool:
    return any(child_is_right(c) is False for c in turn.claims)


def _settle(turn: Turn, intent: str, category: str, stance: str = "doi_chieu") -> Outcome:
    """Khép điều Bơ đang giữ bằng Thẻ Sự Thật. Ghi chú không có thẻ (bé tự kể) thì chỉ có câu nói."""
    note = turn.standing_note
    items: list[Say | ShowCard] = [Say(turn.line(category))]
    if note and note.ku_id:
        items.append(ShowCard(note.ku_id))
    return Outcome(intent, stance, items, reviewed=note.id if note else None)


def _hold(turn: Turn, v: Verdict | None) -> Outcome:
    standing, note = turn.standing, turn.standing_note
    assert standing is not None
    if standing.holds >= MAX_HOLDS or note is None:
        return _settle(turn, "reject", "give_up" if note is None or note.from_lesson else "ask_adult")
    reply = two_sentences(v.reply) if v else ""
    good = usable(reply, names=turn.names, echo=turn.echo) and not _CONCEDES.search(reply)
    text = reply if good and _ASKS_WHERE.search(reply) else turn.line("hold_wrong" if standing.wrong else "hold_right", note)
    kept = Standing(standing.note_id, standing.text, standing.wrong, standing.holds + 1)
    return Outcome("reject", "giu_y", [Say(text, note.id)], standing=kept)


def _rejected(turn: Turn, v: Verdict) -> Outcome:
    standing, note = turn.standing, turn.standing_note
    assert standing is not None
    if note is None:
        return _reply(replace_standing(turn), v)
    if not (v.points_out or _refutes(turn) or _slips(turn)):
        return _hold(turn, v)
    if standing.wrong:
        # Bé chỉ ra chỗ sai. Phép tính của bé cũng lệch thì không khen, cả hai cùng nhìn thẻ
        caught = _refutes(turn) or not _slips(turn)
        return _settle(turn, "reject", "caught" if caught else "check_card", "nhan_sai" if caught else "doi_chieu")
    if note.from_lesson:
        return _settle(turn, "reject", "check_card")
    if _slips(turn):
        return Outcome("reject", "giu_y", [Say(turn.line("odd"))], standing=standing)
    if v.doubt or (note.status == "checked" and not _refutes(turn)):
        return Outcome("reject", "doi_chieu", [Say(turn.line("doubt"))])
    fact = _fact(turn, v, replaces=note.id)
    if fact is None:
        return _hold(turn, None)
    return Outcome("reject", "nhan_sai", [Say(turn.line("fixed"), note.id)], fact=fact)


def _reply(turn: Turn, v: Verdict) -> Outcome:
    note = _note_of(turn, v)
    reply = two_sentences(v.reply)
    if v.intent == "ask":
        return _answer(turn, turn.pinned or note, reply)
    # LLM hay gọi "nhện có 6 chân thôi" hay "1/2 cộng 1/2 bằng 2/4" là bác bỏ, dù Bơ chưa nói gì: đó là bé đang kể
    tells = v.intent == "reject" and (turn.claims or (note and (v.points_out or v.conflicts)))
    if v.intent == "teach" or tells:
        return _taught(turn, v, note, reply)
    if v.intent == "reject":  # Bơ chưa khẳng định gì mà bé bảo sai
        return Outcome("reject", "tro_chuyen", [Say(turn.line("what_wrong"))])
    good = usable(reply, names=turn.names, echo=turn.echo) and not _KNOWS_NOT.search(reply)
    if v.intent == "agree":
        ok = good and grounded(reply, turn.echo, 0.4)
        return Outcome("agree", "tro_chuyen", [Say(reply if ok else turn.line("thanks"))])
    return Outcome("small_talk", "tro_chuyen", [Say(reply if good else turn.line("small_talk"))])


def _answer(turn: Turn, note: Note | None, reply: str) -> Outcome:
    if note is None:
        return Outcome("ask", "chua_biet", [Say(turn.line("unknown"))])
    if note.level == FORGOTTEN:
        if note.wrong and note.ku_id:
            text = turn.line("slip").format(wrong=_lower(note.wrong))
            return Outcome("ask", "tra_loi", [Say(text, note.id)], standing=Standing(note.id, note.wrong, wrong=True))
        return Outcome("ask", "quen", [Say(turn.line("forgot", note), note.id)])
    good = (
        usable(reply, names=turn.names, echo=turn.echo, may_compute=True)
        and not _KNOWS_NOT.search(reply)
        and grounded(reply, [note.content, note.topic, turn.said])
        and bool(_words(reply) & _words(note.content))
    )
    text = reply if good else turn.line("recite", note)
    return Outcome("ask", "tra_loi", [Say(text, note.id)], standing=Standing(note.id, text), reviewed=note.id)


def _taught(turn: Turn, v: Verdict, note: Note | None, reply: str) -> Outcome:
    if _slips(turn):
        items: list[Say | ShowCard] = [Say(turn.line("odd"))]
        if note and note.ku_id:
            items.append(ShowCard(note.ku_id))
        return Outcome("teach", "doi_chieu", items)
    if v.conflicts and note:
        said = Say(turn.line("conflict", note), note.id)
        return Outcome("teach", "giu_y", [said], standing=Standing(note.id, note.content))
    if v.doubt:
        return Outcome("teach", "doi_chieu", [Say(turn.line("doubt"))])
    good = usable(reply, names=turn.names, echo=turn.echo) and grounded(reply, turn.echo, 0.5)
    if note:  # nhắc lại điều Bơ đã biết: tính là ôn bài
        return Outcome("teach", "ghi_nho", [Say(reply if good else turn.line("reviewed", note), note.id)], reviewed=note.id)
    fact = _fact(turn, v)
    if fact is None:
        return Outcome("teach", "tro_chuyen", [Say(turn.line("say_more"))])
    return Outcome("teach", "ghi_nho", [Say(reply if good else turn.line("learned"))], fact=fact)


def _fact(turn: Turn, v: Verdict, replaces: UUID | None = None) -> NewFact | None:
    """Câu tóm tắt của LLM chỉ được dùng khi mọi ý và mọi con số trong đó là của bé; không thì ghi nguyên lời bé."""
    written = " ".join((v.fact or "").split()).rstrip(". ")
    summary_ok = (
        3 <= len(written) <= MAX_FACT
        and usable(written, names=turn.names, echo=[turn.said])
        and set(re.findall(r"\d+", written)) <= _numbers(turn.said)
        and grounded(written, [turn.said], 0.7)
    )
    content = written if summary_ok else " ".join(turn.said.split())
    if len(_words(content)) < 2 or len(content) > MAX_FACT or "[" in content or content.endswith("?"):
        return None
    topic = " ".join((v.topic or "").split()).rstrip(". ")[:40]
    if not topic or not grounded(topic, [turn.said], 0.5) or is_inappropriate(topic):
        topic = content if len(content) <= 40 else content[:40].rsplit(" ", 1)[0] + "…"
    status = "checked" if turn.claims and all(child_is_right(c) for c in turn.claims) else "unverified"
    return NewFact(content[:1].upper() + content[1:], topic[:1].upper() + topic[1:], status, replaces)


_NUMBER_WORDS = "không một hai ba bốn năm sáu bảy tám chín mười".split()


def _numbers(said: str) -> set[str]:
    """Con số bé nói bằng chữ cũng là con số của bé: "tám chân" thì được ghi "8 chân"."""
    low = said.lower()
    return set(re.findall(r"\d+", low)) | {str(i) for i, w in enumerate(_NUMBER_WORDS) if re.search(rf"\b{w}\b", low)}


def _without_llm(turn: Turn) -> Outcome:
    if turn.standing and turn.standing.wrong:
        return _settle(turn, "small_talk", "before_moving")
    return Outcome("small_talk", "tro_chuyen", [Say(turn.line("confused"))])
