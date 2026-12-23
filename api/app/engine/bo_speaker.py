"""Bơ Speaker (§11.3): stream token → cắt câu → Output Rule Check R1–R7 → chỉ câu đạt mới được phát."""

from __future__ import annotations

import re
from collections.abc import AsyncIterator, Callable, Sequence
from dataclasses import dataclass

from app.core.llm_client import LLMClient, LLMUsage
from app.engine.contexts import SpeakerContext
from app.engine.math_check import Claim, Stance, child_is_right, extract_claims
from app.engine.safety_guard import ASKS_PERSONAL, BREAKS_PERSONA, has_pii, is_inappropriate
from app.engine.types import CORRECT, Concept, Memory, status_of

MAX_SENTENCES = 2
MAX_SENTENCE_CHARS = 160
_BOUNDARY = re.compile(r"[.?!…]+[\"”']?(?=\s|$)")


@dataclass(frozen=True)
class Checked:
    text: str
    violation: str | None = None  # mã luật R2..R7


class OutputChecker:
    """Kiểm từng câu Bơ sắp nói. `kid_texts` là lời bé (đã mask) mà Bơ được phép nhắc lại."""

    def __init__(self, concept: Concept, memory: Memory, kid_texts: Sequence[str], names: Sequence[str]) -> None:
        self._names = names
        self._said = {(str(c), c.stance) for t in [*kid_texts, concept.anchor_problem] for c in extract_claims(t)}
        # Lời bé và câu hỏi ngây ngô đã duyệt: Bơ nói lại không phải là rò rỉ
        allowed = [*kid_texts, *(k.naive_prompt for k in concept.kus)]
        safe_grams = set().union(*(_grams(t) for t in allowed))
        secrets = [c.rule_text for c in concept.cards]
        secrets += [k.title for k in concept.kus if status_of(memory, k.id) != CORRECT]
        self._secrets = [g - safe_grams for s in secrets if len(g := _grams(s)) >= 2]

    def violation(self, sentence: str) -> str | None:
        if len(sentence) > MAX_SENTENCE_CHARS:
            return "R1"
        if is_inappropriate(sentence):
            return "R2"
        grams = _grams(sentence)
        for secret in self._secrets:
            if len(secret) >= 2 and len(grams & secret) / min(len(secret), len(grams) or 1) >= 0.5:
                return "R3"
        for claim in extract_claims(sentence):
            if not self._echoes_kid(claim) and (child_is_right(claim) is not None or claim.kind != "shade"):
                return "R4"  # hỏi dẫn dắt "1/3 bé hơn 1/2 đúng không?" cũng là lộ đáp án
        if ASKS_PERSONAL.search(sentence):
            return "R6"
        if has_pii(sentence, self._names):
            return "R5"
        if BREAKS_PERSONA.search(sentence):
            return "R7"
        return None

    def _echoes_kid(self, claim: Claim) -> bool:
        """Nhắc lại đúng thái độ của bé: bé nói "1/3 không lớn hơn 1/2" thì Bơ không được bảo là lớn hơn."""
        stances = [claim.stance] if claim.stance in (Stance.ASSERTED, Stance.DENIED) else Stance
        return any((str(claim), s) in self._said for s in stances)


def _grams(text: str, n: int = 3) -> set[tuple[str, ...]]:
    words = re.findall(r"\w+", text.lower())
    return {tuple(words[i : i + n]) for i in range(len(words) - n + 1)}


async def speak(
    llm: LLMClient,
    *,
    system_prompt: str,
    context: SpeakerContext,
    checker: OutputChecker,
    on_usage: Callable[[LLMUsage], None],
    max_tokens: int = 120,
    timeout_s: float = 6.0,
) -> AsyncIterator[Checked]:
    """Phát tối đa 2 câu. Gặp câu vi phạm thì trả câu đó kèm mã luật rồi dừng; caller thay bằng stock."""
    buffer, spoken = "", 0
    stream = llm.stream_text(
        component="bo_speaker",
        system=system_prompt,
        user=context.model_dump_json(exclude_none=True),
        max_tokens=max_tokens,
        timeout_s=timeout_s,
        on_usage=on_usage,
    )
    async for token in stream:
        buffer += token
        while (cut := _next_cut(buffer)) is not None:
            sentence, buffer = buffer[:cut].strip(), buffer[cut:].lstrip()
            if not sentence:
                continue
            rule = checker.violation(sentence)
            yield Checked(sentence, rule)
            spoken += 1
            if rule or spoken >= MAX_SENTENCES:  # R1
                await stream.aclose()
                return
    tail = buffer.strip()
    if tail and spoken < MAX_SENTENCES:
        yield Checked(tail, checker.violation(tail))


def _next_cut(buffer: str) -> int | None:
    match = _BOUNDARY.search(buffer)
    # Dấu câu nằm ngay cuối buffer có thể còn ký tự tiếp theo ("...", "?!"): chờ thêm token
    if match and match.end() < len(buffer):
        return match.end()
    if len(buffer) <= MAX_SENTENCE_CHARS:
        return None
    space = buffer.rfind(" ", 0, MAX_SENTENCE_CHARS)
    return space if space > 0 else len(buffer)
