"""Analyzer có điều kiện (§11.2): dựng alias, gọi LLM có hạn giờ, hậu kiểm V1–V7.

Không bao giờ ném lỗi ra ngoài: hết giờ, JSON hỏng hay bị từ chối đều thành `unclear`, và `unclear`
không bao giờ là hình phạt cho trẻ.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.core.llm_client import LLMClient, LLMError, LLMUsage
from app.engine.contexts import AnalyzerContext, AnalyzerTurn, KuAlias, MathFact, McAlias
from app.engine.math_check import Claim, child_is_right, claim_kind, match_detector
from app.engine.types import CORRECT, UNCLEAR, WRONG, Concept, KnowledgeUnit, Misconception

Intent = Literal["teach", "ask_help", "agree_bo", "catch_error", "off_topic", "unclear"]
Caught = Literal["caught_and_explained", "suspected_only", "missed", "na"]
# Bé đã nói trọn một ý chưa, chưa xét đúng hay sai. Khi chỉ hỏi `st`, model hay đoán hộ câu bé nói dở.
Idea = Literal["full", "partial", "none"]


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class KuOut(_Out):
    k: str = Field(pattern=r"^K[1-5]$")
    st: Literal["taught_correct", "taught_wrong", "unclear"]
    wrong: str | None = Field(default=None, pattern=r"^M[1-9]$")  # mã lỗi khi `taught_wrong`


class TurnOut(_Out):
    t: int = Field(ge=1, le=2)
    intent: Intent
    gist: str = Field(max_length=200)
    idea: Idea
    ku: list[KuOut] = Field(max_length=2)
    caught: Caught
    safety: bool


class AnalyzerOut(_Out):
    turns: list[TurnOut] = Field(min_length=1, max_length=2)


# Schema gửi nhà cung cấp chỉ dùng từ khóa cơ bản; ràng buộc chặt hơn do Pydantic kiểm ở trên.
# Tên trường quyết định thứ tự model suy nghĩ: có nơi sinh khóa theo thứ tự chữ cái, bất kể thứ tự khai ở đây.
# Đổi tên phải giữ gist → idea → ku và k → st → wrong; mã lỗi đứng trước thì model lỡ chọn rồi buộc phải báo sai.
OUTPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["turns"],
    "properties": {
        "turns": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["t", "intent", "gist", "idea", "ku", "caught", "safety"],
                "properties": {
                    "t": {"type": "integer", "enum": [1, 2]},
                    "intent": {
                        "type": "string",
                        "enum": ["teach", "ask_help", "agree_bo", "catch_error", "off_topic", "unclear"],
                    },
                    "gist": {"type": "string"},
                    "idea": {"type": "string", "enum": ["full", "partial", "none"]},
                    "ku": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["k", "st", "wrong"],
                            "properties": {
                                "k": {"type": "string", "enum": [f"K{i}" for i in range(1, 6)]},
                                "st": {"type": "string", "enum": [CORRECT, WRONG, UNCLEAR]},
                                "wrong": {
                                    "anyOf": [
                                        {"type": "string", "enum": [f"M{i}" for i in range(1, 10)]},
                                        {"type": "null"},
                                    ]
                                },
                            },
                        },
                    },
                    "caught": {
                        "type": "string",
                        "enum": ["caught_and_explained", "suspected_only", "missed", "na"],
                    },
                    "safety": {"type": "boolean"},
                },
            },
        }
    },
}


@dataclass(frozen=True)
class KuVerdict:
    ku_id: UUID
    status: str
    misconception_id: UUID | None = None


@dataclass
class TurnAnalysis:
    """Kết quả đã hậu kiểm của một lượt."""

    status: str = "ok"  # ok | timeout | parse_error | refused | error
    intent: str = "unclear"
    verdicts: list[KuVerdict] = field(default_factory=list)
    caught: str = "na"
    safety: bool = False

    def verdict_for(self, ku_id: UUID | None) -> str | None:
        return next((v.status for v in self.verdicts if v.ku_id == ku_id), None)

    def to_json(self) -> dict[str, Any]:
        return {
            "schema": "analyzer-output-v2",
            "result_status": self.status,
            "intent": self.intent,
            "ku": [{"ku_id": str(v.ku_id), "st": v.status, "mc": str(v.misconception_id) if v.misconception_id else None}
                   for v in self.verdicts],
            "caught": self.caught,
            "safety": self.safety,
        }  # fmt: skip


@dataclass(frozen=True)
class TurnToAnalyze:
    say: str  # masked_text
    claims: Sequence[Claim] = ()


class Aliases:
    """K1..K5 / M1..M9 ↔ đối tượng thật. Sống trong một lượt, không rời server."""

    def __init__(self, concept: Concept) -> None:
        kus = sorted(concept.kus, key=lambda k: k.order_index)[:5]
        self.ku: dict[str, KnowledgeUnit] = {f"K{i}": k for i, k in enumerate(kus, 1)}
        self._k_of = {k.id: alias for alias, k in self.ku.items()}
        mcs = sorted((m for m in concept.misconceptions if m.ku_id in self._k_of), key=lambda m: m.code)[:9]
        self.mc: dict[str, Misconception] = {f"M{i}": m for i, m in enumerate(mcs, 1)}

    def m_alias(self, mc: Misconception | None) -> str | None:
        return next((a for a, m in self.mc.items() if mc and m.id == mc.id), None)

    def k_alias(self, ku_id: UUID) -> str:
        return self._k_of[ku_id]


def build_context(
    concept: Concept,
    phase: str,
    turns: Sequence[TurnToAnalyze],
    active: Misconception | None,
    aliases: Aliases,
) -> AnalyzerContext:
    return AnalyzerContext(
        phase=phase,
        ku=[
            KuAlias(k=a, title=k.title, question=k.naive_prompt, evidence_type=k.evidence_type)
            for a, k in aliases.ku.items()
        ],
        mc=[McAlias(m=a, k=aliases.k_alias(m.ku_id), statement=m.statement) for a, m in aliases.mc.items()],
        active_mc=aliases.m_alias(active),
        turns=[
            AnalyzerTurn(
                t=i, say=turn.say, math=[MathFact(claim=str(c), child_is_right=child_is_right(c)) for c in turn.claims]
            )
            for i, turn in enumerate(turns, 1)
        ],
    )  # fmt: skip


async def analyze(
    llm: LLMClient,
    *,
    system_prompt: str,
    concept: Concept,
    phase: str,
    turns: Sequence[TurnToAnalyze],
    active: Misconception | None = None,
    timeout_s: float = 1.2,
    max_tokens: int = 300,
) -> tuple[list[TurnAnalysis], LLMUsage | None]:
    """Chấm 1–2 lượt trong một call. Trả đúng `len(turns)` kết quả, theo thứ tự đầu vào."""
    aliases = Aliases(concept)
    context = build_context(concept, phase, turns, active, aliases)
    failed = "error"
    usage: LLMUsage | None = None
    try:
        async with asyncio.timeout(timeout_s):
            result = await llm.complete_json(
                component="analyzer",
                system=system_prompt,
                user=context.model_dump_json(),
                schema=OUTPUT_SCHEMA,
                max_tokens=max_tokens,
                timeout_s=timeout_s,
            )
        usage = result.usage
        parsed = AnalyzerOut.model_validate(json.loads(result.text))
    except TimeoutError:
        failed = "timeout"
    except (ValidationError, json.JSONDecodeError):
        failed = "parse_error"  # V1
    except LLMError as exc:
        failed, usage = exc.status, exc.usage
    else:
        by_turn = {out.t: out for out in parsed.turns}
        return [
            postprocess(by_turn[i], concept, turn.claims, phase, active, aliases)
            if i in by_turn
            else TurnAnalysis(status="parse_error")
            for i, turn in enumerate(turns, 1)
        ], usage
    if usage is None:
        usage = LLMUsage(model=llm.model_for("analyzer"), status="timeout" if failed == "timeout" else "error")
    return [TurnAnalysis(status=failed) for _ in turns], usage


def postprocess(
    out: TurnOut,
    concept: Concept,
    claims: Sequence[Claim],
    phase: str,
    active: Misconception | None,
    aliases: Aliases | None = None,
) -> TurnAnalysis:
    """V2–V7: code luôn thắng LLM khi mệnh đề kiểm chứng được."""
    aliases = aliases or Aliases(concept)
    verdicts: list[KuVerdict] = []
    for item in out.ku:
        ku = aliases.ku.get(item.k)
        if ku is None:
            continue  # V2
        status, mc = item.st, aliases.mc.get(item.wrong) if item.wrong else None
        if out.idea != "full":
            status = UNCLEAR  # V7: bé chưa nói trọn ý thì chưa kết luận đúng hay sai
        if status != WRONG:
            mc = None
        elif mc is None or mc.ku_id != ku.id:
            status, mc = UNCLEAR, None  # V3: không đoán thành sai
        else:
            mc = general_form(concept, mc)
        verdicts.append(_reconcile(ku, status, mc, concept, claims))
    caught = out.caught if phase == "CHALLENGE_ACTIVE" and active is not None else "na"  # V5
    if caught == "caught_and_explained" and any(child_is_right(c) is False for c in claims):
        caught = "suspected_only"
    return TurnAnalysis("ok", out.intent, verdicts, caught, out.safety)


def general_form(concept: Concept, mc: Misconception) -> Misconception:
    """`fake_fact` là một ví dụ cụ thể của Bơ, không phương án quiz nào gắn với nó. Bé dạy sai thì ghi lỗi chung
    của KU đó, để Bơ thi sai đúng như lời bé dạy."""
    if mc.type != "fake_fact":
        return mc
    same_ku = [m for m in concept.misconceptions if m.ku_id == mc.ku_id and m.type != "fake_fact"]
    return min(same_ku, key=lambda m: (m.detector_kind != mc.detector_kind, m.difficulty, m.code), default=mc)


def claims_for_ku(ku: KnowledgeUnit, claims: Sequence[Claim]) -> list[Claim]:
    return [c for c in claims if claim_kind(c) in ku.claim_kinds]


def detect_misconception(concept: Concept, claim: Claim, ku_id: UUID | None = None) -> Misconception | None:
    """Lỗi đã duyệt khớp với mệnh đề sai mà bé khẳng định."""
    if child_is_right(claim) is not False:
        return None
    candidates = [m for m in concept.misconceptions if m.detector_kind and (ku_id is None or m.ku_id == ku_id)]
    # Ưu tiên `misunderstanding` (phát biểu chung) trước `fake_fact` (một ví dụ cụ thể) để trích dẫn đúng lỗi
    candidates.sort(key=lambda m: (m.type == "fake_fact", m.difficulty, m.code))
    return next((m for m in candidates if match_detector(claim, m.detector_kind or "")), None)


def _reconcile(
    ku: KnowledgeUnit, status: str, mc: Misconception | None, concept: Concept, claims: Sequence[Claim]
) -> KuVerdict:
    """V4. Chỉ xét điều bé KHẲNG ĐỊNH hoặc BÁC BỎ; lời trích, câu hỏi, giả định không tính."""
    related = claims_for_ku(ku, claims)
    judged = [(c, r) for c in related if (r := child_is_right(c)) is not None]
    wrong = [c for c, r in judged if not r]
    if wrong and status == CORRECT:
        found = next((m for c in wrong if (m := detect_misconception(concept, c, ku.id))), None)
        return KuVerdict(ku.id, WRONG, found.id) if found else KuVerdict(ku.id, UNCLEAR)
    if judged and not wrong and status == WRONG:
        return KuVerdict(ku.id, UNCLEAR)
    return KuVerdict(ku.id, status, mc.id if mc else None)
