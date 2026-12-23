from uuid import UUID, uuid4

from app.engine.analyzer import KuVerdict, TurnAnalysis
from app.engine.evidence import apply_updates, math_updates
from app.engine.math_check import extract_claims
from app.engine.turn_engine import KidTurn, TurnContext
from app.engine.types import CORRECT, WRONG, MemoryItem, SessionView, State, Step

SID = UUID(int=1)


def ku(concept, code):
    return next(k for k in concept.kus if k.code == code)


def mc(concept, code):
    return next(m for m in concept.misconceptions if m.code == code)


def card(concept, code):
    return next(c for c in concept.cards if c.code == code)


def memory(concept, **statuses):
    """memory(ss, ku_a="taught_correct", ku_b=("taught_wrong", "misc_x"))"""
    out = {}
    for code, value in statuses.items():
        status, misc = value if isinstance(value, tuple) else (value, None)
        k = ku(concept, code)
        out[k.id] = MemoryItem(k.id, status, mc(concept, misc).id if misc else None, f"lời bé về {code}", SID, 1)
    return out


def analysis(concept, code=None, status=CORRECT, intent="teach", caught="na", safety=False):
    verdicts = [KuVerdict(ku(concept, code).id, status)] if code else []
    return TurnAnalysis("ok", intent, verdicts, caught, safety)


def turn(concept, text="", *, state=State.TEACHING, step=Step.NONE, mem=None, kid=None, **kw):
    session_kw = kw.pop("session", {})
    view = SessionView(SID, state=state, phase_step=step, **session_kw)
    kid = kid or KidTurn("utterance", text, extract_claims(text))
    seq = kw.pop("seq", 9)
    mem = apply_updates(mem or {}, math_updates(concept, kid.claims, text, seq), SID)
    return TurnContext(view, concept, mem, mem, kid, seq=seq, quote=text, **kw)


__all__ = ["CORRECT", "SID", "WRONG", "analysis", "card", "ku", "mc", "memory", "turn", "uuid4"]
