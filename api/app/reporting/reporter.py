"""Báo cáo phụ huynh, tổng hợp tất định từ dữ liệu phiên (§11.8.1). Không LLM, không văn tự do."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any
from uuid import UUID

from app.engine.types import CORRECT, WRONG, Concept, status_of
from app.models import SafetyEvent
from app.services import views
from app.services.state import Snapshot

TEMPLATE_VERSION = "report-v3"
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
        "mix_ups": _mix_ups(snap),
        "fixed_in_session": _fixed(snap),
        "ai_check_counts": {
            **{level: int(caught == level) for level in ("caught_and_explained", "suspected_only", "missed")},
            "skipped_low_evidence": int(bool(ch) and ch.reinforce_status == "skipped_low_evidence"),
        },
        "ai_check_skill": {
            "challenge": caught,
            "reinforce": ch.reinforce_status if ch else "not_required",
            "quiz_verification": {"accurate": sum(bool(a.kid_verification_accurate) for a in judged), "total": len(judged)},
        },
        "evidence_notes": _unique(
            f"“{m.evidence_quote}”"
            for k in core
            if k and (m := snap.session_memory.get(k.id)) and m.status == CORRECT and m.evidence_quote
        )[:3],
        "gate_timeout": s.gate_timeout,
        "uncertainty_note": f"Đây là tín hiệu từ 1 buổi khoảng {minutes} phút, chưa phải đánh giá con đã nắm chắc bài.",
        "suggested_next": _suggest(fuzzy, status),
        "ai_lesson": lesson,
        "safety_notice": _safety_notice(safety),
    }


def _unique(texts: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(texts))


def _mix_ups(snap: Snapshot) -> list[dict[str, str | None]]:
    """Điều bé dạy chưa đúng trong buổi này và tới cuối buổi vẫn còn. Chỉ dùng câu soạn sẵn, không trích lời bé."""
    out = []
    for concept in (snap.concept, snap.review_concept):
        for ku in concept.kus if concept else ():
            m = snap.session_memory.get(ku.id)
            if m and m.status == WRONG:
                # Không dùng `card_for_ku`: thiếu thẻ thì hàm đó trả thẻ của phần khác
                truth = next((c.rule_text for c in concept.cards if c.ku_id == ku.id), None)
                out.append({"title": ku.title, "heard": _heard(concept, m.misconception_id), "truth": truth})
    return out


def _heard(concept: Concept, misconception_id: UUID | None) -> str | None:
    """Câu nêu lỗi. `fake_fact` là lời của Bơ nên đổi sang lỗi thường gặp cùng loại; không có thì để trống."""
    found = concept.misconception(misconception_id) if misconception_id else None
    if found is None or found.type != "fake_fact":
        return found.statement if found else None
    same = (m for m in concept.misconceptions if m.type != "fake_fact" and m.ku_id == found.ku_id)
    return next((m.statement for m in same if m.detector_kind and m.detector_kind == found.detector_kind), None)


def _fixed(snap: Snapshot) -> list[str]:
    """Phần bé từng dạy sai, làm Bơ thi sai, rồi giảng lại được. Tô hình đúng mà chưa nói lại thì chưa tính."""
    return _unique(
        ku.title
        for a in snap.attempts
        if a.reason_code.startswith("TAUGHT_WRONG") and a.repair_status == "explained"
        for ku in snap.concept_of(a).kus
        if a.memory_snapshot_json.get(str(ku.id), {}).get("status") == WRONG and status_of(snap.memory, ku.id) == CORRECT
    )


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
