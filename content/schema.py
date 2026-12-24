"""Khuôn dữ liệu của các file YAML nội dung (luật A1)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


def _code(prefix: str):
    return Annotated[str, StringConstraints(pattern=rf"^{prefix}[a-z0-9_]+$")]


ConceptCode = Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]+$")]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class WidgetHint(_Strict):
    parts: int = Field(ge=1, le=12)


class Warmup(_Strict):
    prompt: Text = Field(max_length=200)
    widget: WidgetHint | None = None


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
    textbook_series: Literal["ket-noi-tri-thuc", "chan-troi-sang-tao", "canh-dieu"]
    subject: str = "toan"
    grade: int
    topic: ConceptCode
    topic_name: Text
    concepts: list[ConceptSpec] = Field(min_length=1)


class Detector(_Strict):
    kind: str


class MisconceptionSpec(_Strict):
    misconception_id: _code("misc_")
    concept_id: ConceptCode
    ku_id: str
    type: Literal["misunderstanding", "fake_fact"]
    statement: Text = Field(max_length=200)
    detector_json: Detector | None = None
    difficulty: int = Field(default=1, ge=1, le=3)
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
STOCK_FILE = CONTENT_DIR / "stock_lines.yaml"


def _read(path: Path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def load_bundle(folder: Path | str = "toan4-phan-so") -> Bundle:
    folder = CONTENT_DIR / folder
    return Bundle.model_validate(
        {
            "topic": _read(folder / "concepts.yaml"),
            "misconceptions": _read(folder / "misconceptions.yaml"),
            "cards": _read(folder / "knowledge_cards.yaml"),
            "quiz_items": _read(folder / "quiz_items.yaml"),
        }
    )


def load_stock() -> StockFile:
    return StockFile.model_validate(_read(STOCK_FILE))
