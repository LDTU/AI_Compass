"""Ma trận tách ngữ cảnh (§11.3.2). Mọi payload gửi LLM phải đi qua một model ở đây.

`extra="forbid"` khiến việc vô tình đưa đáp án, Thẻ Sự Thật hay tên thật vào prompt thành lỗi ngay lúc
dựng payload, thay vì thành rò rỉ.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SpeakerContext(_Strict):
    persona_version: Literal["bo-v1"] = "bo-v1"
    nickname: str
    concept_title: str
    anchor_problem: str
    action: Literal["ASK_NAIVE", "ASK_EXAMPLE", "ECHO_CHECK", "UNDERSTOOD"]
    kid_said_summary: list[str] = Field(default_factory=list, max_length=5)
    last_kid_utterance: str | None = None
    naive_prompt: str | None = None


class KuAlias(_Strict):
    k: str = Field(pattern=r"^K[1-5]$")
    title: str
    question: str  # câu Bơ hỏi về KU này (`naive_prompt`): bé đang trả lời câu nào thì chấm KU đó
    evidence_type: str


class McAlias(_Strict):
    m: str = Field(pattern=r"^M[1-9]$")
    k: str = Field(pattern=r"^K[1-5]$")
    statement: str


class MathFact(_Strict):
    claim: str
    child_is_right: bool | None


class AnalyzerTurn(_Strict):
    t: int = Field(ge=1, le=2)
    say: str
    math: list[MathFact] = Field(default_factory=list)


class AnalyzerContext(_Strict):
    phase: str
    ku: list[KuAlias]
    mc: list[McAlias]
    active_mc: str | None = None
    turns: list[AnalyzerTurn] = Field(min_length=1, max_length=2)


class QuizPhrasingContext(_Strict):
    """GĐ2, tắt ở MVP (`QUIZ_PHRASING_LLM_ENABLED=false`)."""

    question_text: str
    bo_selected_option_text: str
    reason_code: str
    evidence_quote: str | None = None
