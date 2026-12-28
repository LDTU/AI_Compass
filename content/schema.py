"""Khuôn dữ liệu của các file YAML nội dung (luật A1)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


def _code(prefix: str):
    return Annotated[str, StringConstraints(pattern=rf"^{prefix}[a-z0-9_]+$")]


TileId = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$")]
ConceptCode = Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]+$")]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class WidgetHint(_Strict):
    parts: int = Field(ge=1, le=12)


class Warmup(_Strict):
    prompt: Text = Field(max_length=200)
    widget: WidgetHint | None = None


class TileOption(_Strict):
    id: TileId
    text: Text = Field(max_length=60)


class TileSlot(_Strict):
    id: TileId
    options: list[TileOption] = Field(min_length=2, max_length=3)


class TileOutcome(_Strict):
    """Kết luận cho một cách lắp: đúng, chưa rõ, hoặc mã của một lỗi hiểu sai. Người soạn chốt trước, máy kiểm (A19)."""

    pick: dict[TileId, TileId]
    result: str = Field(pattern=r"^(correct|unclear|misc_[a-z0-9_]+)$")
    check: Text | None = Field(default=None, max_length=80)


class RuleBuilder(_Strict):
    frame: Text = Field(max_length=160)
    slots: list[TileSlot] = Field(min_length=1, max_length=3)
    outcomes: list[TileOutcome] = Field(min_length=2)


class KuSpec(_Strict):
    ku_id: _code("ku_")
    title: Text = Field(max_length=160)
    goal: Text = Field(max_length=240)
    evidence_type: Literal["rule", "comparison", "representation"]
    claim_kinds: list[str] = Field(default_factory=list)
    naive_prompt: Text = Field(max_length=160)
    hint_text: Text = Field(max_length=200)
    parent_prompt: Text = Field(max_length=200)
    is_core: bool = True
    rule_builder: RuleBuilder | None = None


class ConceptSpec(_Strict):
    concept_id: ConceptCode
    title: Text
    order_index: int = Field(ge=1)
    prerequisite: ConceptCode | None = None
    teacher_approved: bool = False
    warmup: Warmup
    knowledge_units: list[KuSpec] = Field(min_length=3, max_length=5)  # A2


class TopicSpec(_Strict):
    content_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    textbook_series: Literal["ket-noi-tri-thuc", "chan-troi-sang-tao", "canh-dieu", "khac"]
    subject: str = "toan"
    grade: int = Field(ge=1, le=12)
    topic: ConceptCode
    topic_name: Text
    concepts: list[ConceptSpec] = Field(min_length=1)


class Detector(_Strict):
    kind: str


class Ladder(_Strict):
    """Thang cứu trợ: Bơ làm theo luật sai rồi thấy lạ, sau đó là hai lựa chọn để bé chỉ."""

    counterexample: Text = Field(max_length=220)
    right: Text = Field(max_length=100)
    wrong: Text = Field(max_length=100)


class Work(_Strict):
    """Bài Bơ làm trong vở. `error_step` là bước sai ĐẦU TIÊN, đếm từ 1; không bao giờ gửi xuống máy của bé."""

    problem: Text = Field(max_length=120)
    steps: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]] = Field(
        min_length=2, max_length=5
    )
    error_step: int = Field(ge=1)


class MisconceptionSpec(_Strict):
    misconception_id: _code("misc_")
    concept_id: ConceptCode
    ku_id: str
    type: Literal["misunderstanding", "fake_fact"]
    statement: Text = Field(max_length=200)
    detector_json: Detector | None = None
    difficulty: int = Field(default=1, ge=1, le=3)
    ladder: Ladder | None = None
    work: Work | None = None
    teacher_approved: bool = False


class ReinforceWidget(_Strict):
    parts: int = Field(ge=1, le=12)  # A9
    target_shaded: int = Field(ge=0)


class CardSpec(_Strict):
    knowledge_card_id: _code("card_")
    concept_id: ConceptCode
    ku_id: str
    rule_text: Text = Field(max_length=300)
    example_text: Text = Field(max_length=300)
    common_trap: Text | None = Field(default=None, max_length=200)
    reinforce_widget_json: ReinforceWidget | None = None
    secret_words: list[Text] = Field(default_factory=list, max_length=4)
    source_ref: Text = Field(min_length=3, max_length=120)  # A8
    teacher_approved: bool = False


class OptionSpec(_Strict):
    id: Literal["A", "B", "C", "D"]
    text: Text
    maps_to_misconception_id: str | None = None


class QuizSpec(_Strict):
    quiz_item_id: _code("q_")
    concept_id: ConceptCode
    question_text: Text = Field(max_length=200)
    required_ku_ids: list[str] = Field(min_length=1)
    correct_option_id: Literal["A", "B", "C", "D"]
    not_taught_option_id: Literal["A", "B", "C", "D"] | None = None
    fallback_wrong_option_id: Literal["A", "B", "C", "D"] | None = None
    difficulty: int = Field(default=1, ge=1, le=3)
    options: list[OptionSpec] = Field(min_length=3, max_length=4)
    teacher_approved: bool = False


class StockSpec(_Strict):
    id: Annotated[str, StringConstraints(pattern=r"^[A-Z0-9_]+$")]
    category: Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]+$")]
    text: Text
    speaker: Literal["bo", "system"] = "bo"


class StockFile(_Strict):
    content_version: str
    teacher_approved: bool = False
    lines: list[StockSpec]


class Bundle(_Strict):
    """Toàn bộ nội dung của một chủ đề."""

    topic: TopicSpec
    misconceptions: list[MisconceptionSpec]
    cards: list[CardSpec]
    quiz_items: list[QuizSpec]

    @property
    def is_draft(self) -> bool:
        approved = [c.teacher_approved for c in self.topic.concepts]
        approved += [x.teacher_approved for x in (*self.misconceptions, *self.cards, *self.quiz_items)]
        return not all(approved)


CONTENT_DIR = Path(__file__).resolve().parent
UPLOADED_DIR = "tai-len"  # bài giáo viên soạn từ tài liệu tải lên, do scripts/publish_lessons.py ghi
FILES = {
    "topic": "concepts.yaml", "misconceptions": "misconceptions.yaml", "cards": "knowledge_cards.yaml",
    "quiz_items": "quiz_items.yaml",
}  # fmt: skip
STOCK_FILE = CONTENT_DIR / "stock_lines.yaml"


def _read(path: Path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def load_bundle(folder: Path | str = "toan4-phan-so") -> Bundle:
    folder = CONTENT_DIR / folder
    return Bundle.model_validate({key: _read(folder / name) for key, name in FILES.items()})


def load_all() -> list[Bundle]:
    """Mọi chủ đề của thư viện chung: mỗi thư mục con của content/ có concepts.yaml là một chủ đề. Bài trong
    `tai-len/` là của riêng từng giáo viên nên không nằm ở đây."""
    return [load_bundle(path.parent) for path in sorted(CONTENT_DIR.glob("*/concepts.yaml"))]


def dump_bundle(bundle: Bundle, note: str = "") -> dict[str, str]:
    """Bốn file YAML của một chủ đề: {tên file: nội dung}."""
    data = bundle.model_dump(mode="json")
    head = "".join(f"# {line}\n" for line in note.splitlines())
    return {
        name: head + yaml.safe_dump(data[key], allow_unicode=True, sort_keys=False, width=110) for key, name in FILES.items()
    }


def write_bundle(bundle: Bundle, folder: Path, note: str = "") -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in dump_bundle(bundle, note).items():
        temporary = folder / f".{name}.tmp"
        temporary.write_text(text, encoding="utf-8")
        temporary.replace(folder / name)


def load_stock() -> StockFile:
    return StockFile.model_validate(_read(STOCK_FILE))
