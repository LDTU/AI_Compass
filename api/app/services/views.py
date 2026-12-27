"""Dạng dữ liệu trả về client. Không hàm nào ở đây được nhận `correct_option_id` khi thẻ chưa hiện."""

from __future__ import annotations

import re
from typing import Any

from app.engine.evidence import applied_example, rule_card
from app.engine.stock_lines import StockLibrary, StockLine, card_audio_ref, misconception_audio_ref
from app.engine.turn_engine import can_start_exam, two_choices
from app.engine.types import (
    CORRECT,
    NOT_TAUGHT,
    Concept,
    KnowledgeCard,
    KnowledgeUnit,
    Memory,
    Misconception,
    Step,
    Support,
    status_of,
)
from app.models import QuizAttempt
from app.services.state import Snapshot, view

_PENDING = re.compile(r"\s*\(chờ [^)]*\)")  # ghi chú cho giáo viên duyệt nội dung, không phải cho bé
DISPLAY = {NOT_TAUGHT: "chua_hoc", CORRECT: "bo_da_hieu"}  # sai và mờ đều hiện "đang mờ": không lộ, không chê


def notebook(concept: Concept, memory: Memory, support: Support | None = None) -> list[dict[str, Any]]:
    """Não của Bơ (§11.5.4). `applied` là phép tính Bơ làm theo điều đang nhớ. Với điều nhớ sai, nó chỉ hiện khi Bơ đã
    tự làm thử trong buổi này: lúc đó phần này chắc chắn còn một Thẻ Sự Thật chờ bé."""
    out = []
    tried = support.ladder if support else {}
    for ku in sorted(concept.kus, key=lambda k: k.order_index):
        item = memory.get(ku.id)
        out.append(
            {
                "ku_code": ku.code,
                "title": ku.title,
                "display": DISPLAY.get(status_of(memory, ku.id), "dang_mo"),
                "quote": item.evidence_quote if item else None,
                "hint_text": ku.hint_text,
                "applied": applied_example(concept, item) if item and (item.status == CORRECT or ku.id in tried) else None,
                "has_guide": rule_card(concept, ku.id) is not None,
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


def guide(concept: Concept, ku: KnowledgeUnit, card: KnowledgeCard) -> dict[str, Any]:
    """Bí kíp mực tàng hình (§11.5.6): chữ trong thẻ đã duyệt, không câu nào do AI viết."""
    return {
        "ku_code": ku.code,
        "title": ku.title,
        "rule_text": card.rule_text,
        "secret_words": list(card.secret_words),
        "example_text": card.example_text,
        "source_ref": _PENDING.sub("", card.source_ref),
        "audio_ref": card_audio_ref(card.code),
    }


def builders(concept: Concept) -> list[dict[str, Any]]:
    """Khuôn Lắp thẻ (§11.6.6), không kèm cách lắp nào đúng."""
    return [
        {"ku_code": k.code, "title": k.title, "frame": k.rule_builder["frame"], "slots": k.rule_builder["slots"]}
        for k in sorted(concept.kus, key=lambda k: k.order_index)
        if k.rule_builder
    ]


def open_ladder(snap: Snapshot) -> Misconception | None:
    """Lỗi đang ở nấc 3 của thang cứu trợ."""
    support = snap.support
    rung = support.ladder.get(support.review) if support.review else None
    if snap.session.phase_step != Step.TWO_CHOICES or rung is None:
        return None
    return snap.concept.misconception(rung.misconception_id)


def owed_cards(snap: Snapshot) -> list[dict[str, Any]]:
    """Bơ đã làm thử một phép tính sai mà thẻ của phần đó chưa hiện."""
    cards = [snap.concept.card_for_ku(k) for k in snap.support.owed()]
    return [truth_card(c) for c in cards if c]


def live(snap: Snapshot) -> dict[str, Any]:
    """Phần đổi theo từng bước, có mặt trong mọi câu trả lời của phiên."""
    s, mc = view(snap.session), open_ladder(snap)
    return {
        "fake_fact": open_false_fact(snap),
        "can_skip_reinforce": can_skip_reinforce(snap),
        "can_start_exam": can_start_exam(s, snap.session_memory, snap.concept.core_ku_ids),
        "choices": two_choices(mc, snap.session.id) if mc else None,
    }


def spoken(stock: StockLibrary, line: StockLine) -> dict[str, Any]:
    return {"text": line.text, "audio_ref": stock.audio_ref(line), "stock_line_id": line.id}


def open_false_fact(snap: Snapshot) -> dict[str, Any] | None:
    """Câu Bơ nói mà bé đang phải xét đúng sai: màn hình giữ câu này suốt bước bắt lỗi."""
    ch = snap.challenge_view()
    if snap.session.phase_step != Step.CHALLENGE_ACTIVE or not (ch and ch.misconception):
        return None
    work = ch.misconception.work
    return {
        "text": ch.misconception.statement,
        "audio_ref": misconception_audio_ref(ch.misconception.code),
        # Không kèm bước nào sai: bé phải tự tìm
        "work": {"problem": work["problem"], "steps": list(work["steps"])} if work else None,
        "marked_step": work["error_step"] if work and snap.support.marked else None,
    }


def can_skip_reinforce(snap: Snapshot) -> bool:
    return bool(snap.challenge and snap.challenge.reinforce_attempts)


def current_round(snap: Snapshot) -> list[QuizAttempt]:
    """Vòng thi đang diễn ra: vòng thi lại chỉ gồm câu thi lại."""
    return [a for a in snap.attempts if a.is_retake] or snap.attempts


def quiz(snap: Snapshot) -> dict[str, Any]:
    return {"items": [{**quiz_item(a, snap.concept_of(a)), "position": n} for n, a in enumerate(current_round(snap), 1)]}


def quiz_item(attempt: QuizAttempt, concept: Concept) -> dict[str, Any]:
    item = next(i for i in concept.quiz_items if i.id == attempt.quiz_item_id)
    revealed = attempt.card_shown_at is not None or (attempt.resolved_at is not None and attempt.bo_is_correct)
    return {
        "item_id": item.code,
        "position": attempt.position,
        "is_review": attempt.is_review,
        "is_retake": attempt.is_retake,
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
