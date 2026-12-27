"""Dạng dữ liệu trả về client. Không hàm nào ở đây được nhận `correct_option_id` khi thẻ chưa hiện."""

from __future__ import annotations

import re
from typing import Any

from app.engine.stock_lines import StockLibrary, StockLine, card_audio_ref, misconception_audio_ref
from app.engine.types import CORRECT, NOT_TAUGHT, Concept, KnowledgeCard, Memory, Step, status_of
from app.models import QuizAttempt
from app.services.state import Snapshot

_PENDING = re.compile(r"\s*\(chờ [^)]*\)")  # ghi chú cho giáo viên duyệt nội dung, không phải cho bé
DISPLAY = {NOT_TAUGHT: "chua_hoc", CORRECT: "bo_da_hieu"}  # sai và mờ đều hiện "đang mờ": không lộ, không chê


def notebook(concept: Concept, memory: Memory) -> list[dict[str, Any]]:
    out = []
    for ku in sorted(concept.kus, key=lambda k: k.order_index):
        item = memory.get(ku.id)
        out.append(
            {
                "ku_code": ku.code,
                "title": ku.title,
                "display": DISPLAY.get(status_of(memory, ku.id), "dang_mo"),
                "quote": item.evidence_quote if item else None,
                "hint_text": ku.hint_text,
            }
        )
    return out


def practice_level(concept: Concept, memory: Memory) -> str:
    statuses = [status_of(memory, k) for k in concept.core_ku_ids]
    if all(s == NOT_TAUGHT for s in statuses):
        return "chua_hoc"
    return "bo_da_hieu" if all(s == CORRECT for s in statuses) else "dang_mo"


def truth_card(card: KnowledgeCard) -> dict[str, Any]:
    return {
        "card_code": card.code,
        "rule_text": card.rule_text,
        "example_text": card.example_text,
        "common_trap": card.common_trap,
        "source_ref": _PENDING.sub("", card.source_ref),
        "audio_ref": card_audio_ref(card.code),
        "reinforce_widget": dict(card.reinforce_widget) if card.reinforce_widget else None,
    }


def spoken(stock: StockLibrary, line: StockLine) -> dict[str, Any]:
    return {"text": line.text, "audio_ref": stock.audio_ref(line), "stock_line_id": line.id}


def open_false_fact(snap: Snapshot) -> dict[str, Any] | None:
    """Câu Bơ nói mà bé đang phải xét đúng sai: màn hình giữ câu này suốt bước bắt lỗi."""
    ch = snap.challenge_view()
    if snap.session.phase_step != Step.CHALLENGE_ACTIVE or not (ch and ch.misconception):
        return None
    return {"text": ch.misconception.statement, "audio_ref": misconception_audio_ref(ch.misconception.code)}


def can_skip_reinforce(snap: Snapshot) -> bool:
    return bool(snap.challenge and snap.challenge.reinforce_attempts)


def quiz(snap: Snapshot) -> dict[str, Any]:
    return {"items": [quiz_item(a, snap.concept_of(a)) for a in snap.attempts]}


def quiz_item(attempt: QuizAttempt, concept: Concept) -> dict[str, Any]:
    item = next(i for i in concept.quiz_items if i.id == attempt.quiz_item_id)
    revealed = attempt.card_shown_at is not None or (attempt.resolved_at is not None and attempt.bo_is_correct)
    return {
        "item_id": item.code,
        "position": attempt.position,
        "is_review": attempt.is_review,
        "question_text": item.question_text,
        "options": [{"id": o.id, "text": o.text} for o in item.options],
        "bo_answer": {
            "option_id": attempt.bo_selected_option_id,
            "explanation": attempt.explanation_text,
            "explanation_source": attempt.explanation_source,
        },
        "verify_mode": attempt.verify_mode,
        "signal": attempt.kid_verification_signal,
        "resolved": attempt.resolved_at is not None,
        # Chỉ có sau khi bé đã tự chấm và Thẻ Sự Thật đã hiện (hoặc Bơ đúng và câu đã xong)
        "correct_option_id": attempt.correct_option_snapshot if revealed else None,
    }
