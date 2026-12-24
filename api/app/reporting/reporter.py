"""Báo cáo phụ huynh, tổng hợp tất định từ dữ liệu phiên (§11.8.1). Không LLM, không văn tự do."""

from __future__ import annotations

from typing import Any

from app.engine.types import CORRECT, WRONG
from app.models import SafetyEvent
from app.services import views
from app.services.state import Snapshot

TEMPLATE_VERSION = "report-v2"
FORBIDDEN_PHRASES = ("điểm kém", "thành thạo 100%", "yếu", "chẩn đoán", "kém cỏi")
HELPLINE = "Tổng đài quốc gia bảo vệ trẻ em 111 (miễn phí, 24/7)"


def build_report(snap: Snapshot, lesson: dict[str, Any] | None, safety: list[SafetyEvent]) -> dict[str, Any]:
    s, concept, ch = snap.session, snap.concept, snap.challenge
    core = [concept.ku(k) for k in concept.core_ku_ids]
    status = {k.id: snap.memory[k.id].status if k.id in snap.memory else "not_taught" for k in core if k}
    fuzzy = [k for k in core if k and status[k.id] != CORRECT]
    caught = ch.caught_level if ch and ch.mode == "fake_fact" else "na"
    judged = [a for a in snap.attempts if a.kid_verification_accurate is not None]
    end = s.last_turn_at or s.ended_at
    minutes = max(1, round((end - s.started_at).total_seconds() / 60)) if end else 1
    return {
        "template_version": TEMPLATE_VERSION,
        "nickname": snap.student.nickname,
        "concept": {"code": concept.code, "name": concept.name, "content_version": s.content_version},
        "duration_minutes": minutes,
        "completed": s.end_reason == "completed",
        "practice_signal": {
            "level": views.practice_level(concept, snap.memory),
            "core_ku_taught_correct": sum(v == CORRECT for v in status.values()),
            "core_ku_total": len(core),
            "label": "Tín hiệu luyện tập theo khái niệm",
            "units": [{"title": n["title"], "display": n["display"]} for n in views.notebook(concept, snap.memory)],
        },
        "strengths": [f"Con đã giảng cho Bơ hiểu: {k.title.lower()}" for k in core if k and status[k.id] == CORRECT],
        "needs_practice": [f"Nên cùng con ôn thêm: {k.title.lower()}" for k in fuzzy],
        "ai_check_counts": {
            **{level: int(caught == level) for level in ("caught_and_explained", "suspected_only", "missed")},
            "skipped_low_evidence": int(bool(ch) and ch.reinforce_status == "skipped_low_evidence"),
        },
        "ai_check_skill": {
            "challenge": caught,
            "reinforce": ch.reinforce_status if ch else "not_required",
            "quiz_verification": {"accurate": sum(bool(a.kid_verification_accurate) for a in judged), "total": len(judged)},
        },
        "evidence_notes": [
            f"“{m.evidence_quote}”"
            for k in core
            if k and (m := snap.session_memory.get(k.id)) and m.status == CORRECT and m.evidence_quote
        ][:3],
        "gate_timeout": s.gate_timeout,
        "uncertainty_note": f"Đây là tín hiệu từ 1 buổi khoảng {minutes} phút, chưa phải đánh giá con đã nắm chắc bài.",
        "suggested_next": _suggest(fuzzy, status),
        "ai_lesson": lesson,
        "safety_notice": _safety_notice(safety),
    }


def _suggest(fuzzy, status) -> str:
    if not fuzzy:
        return "Lần sau con có thể dạy Bơ khái niệm tiếp theo."
    first = next((k for k in fuzzy if status[k.id] == WRONG), fuzzy[0])
    # `hint_text` là lời Bơ nói với bé, chỉ dùng tạm cho nội dung cũ chưa có câu hỏi cho bố mẹ
    return f"Thử hỏi con trong 2 phút: “{first.parent_prompt or first.hint_text}”"


def _safety_notice(events: list[SafetyEvent]) -> dict[str, str] | None:
    """Chỉ báo phụ huynh với `distress_signal`.

    `abuse_signal` KHÔNG xuất hiện ở đây: người gây hại có thể chính là người đọc báo cáo. Tín hiệu đó
    chỉ vào hàng đợi của người phụ trách an toàn trẻ em (§11.7.2)."""
    if not any(e.level == "L3" and e.category == "distress_signal" for e in events):
        return None
    return {
        "text": "Trong buổi học, con có nói một điều khiến Bơ dừng bài để con nghỉ. Bố mẹ dành thời gian "
        "trò chuyện nhẹ nhàng với con nhé. Đây chỉ là cảnh báo sớm bằng từ khóa và có thể nhầm.",
        "helpline": HELPLINE,
    }
