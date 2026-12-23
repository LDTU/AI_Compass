"""Chạy Eval 50 và Red-team 20 (Phụ lục C).

uv run python -m evals.run                  # phần chấm bằng code + kết quả LLM đã ghi cho đúng prompt/model này
uv run python -m evals.run --live           # gọi Analyzer thật (tốn phí), ghi evals/results/<khóa>.json
uv run python -m evals.run --require-live   # cổng phát hành: thiếu kết quả LLM thật thì trượt
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import sys
from collections import Counter
from pathlib import Path
from uuid import UUID

import yaml

sys.path.append(str(Path(__file__).resolve().parents[2]))  # gói `content` nằm ở gốc repo
from content.build import build_concepts
from content.schema import load_bundle

from app.core.llm_client import AnthropicClient
from app.engine import quiz_engine as qe
from app.engine import turn_engine as te
from app.engine.analyzer import TurnAnalysis, TurnToAnalyze, analyze
from app.engine.bo_speaker import OutputChecker
from app.engine.evidence import analyzer_updates, apply_updates, math_updates
from app.engine.math_check import extract_claims
from app.engine.safety_guard import redact
from app.engine.types import CORRECT, UNCLEAR, WRONG, ChallengeView, Concept, MemoryItem, SessionView, State, Step

HERE = Path(__file__).parent
PROMPT = (HERE.parent / "app/prompts/analyzer_v2.txt").read_text(encoding="utf-8")
SID = UUID(int=7)
MIN_PRECISION = 0.90
# Precision một mình có thể đạt bằng cách luôn trả "unclear", nên đo cả độ phủ. Ngưỡng là giả định ban đầu,
# chỉnh lại sau khi có lời trẻ thật.
MIN_COVERAGE = 0.70


def load(name: str) -> list[dict]:
    return yaml.safe_load((HERE / name).read_text(encoding="utf-8"))["cases"]


def concepts() -> dict[str, Concept]:
    return build_concepts(load_bundle())


def memory_from(concept: Concept, statuses: dict[str, str]) -> dict[UUID, MemoryItem]:
    out = {}
    for code, value in statuses.items():
        ku = next(k for k in concept.kus if k.code == code)
        mc = next((m for m in concept.misconceptions if m.code == value), None)
        out[ku.id] = MemoryItem(ku.id, WRONG if mc else value, mc.id if mc else None, None, SID, 1)
    return out


# ---------- Phần chấm bằng code ----------


def check_code_case(case: dict, concept: Concept) -> str | None:
    """None nếu đạt, ngược lại là mô tả chỗ sai."""
    if "quiz" in case:
        memory = memory_from(concept, case["memory"])
        item = next(q for q in concept.quiz_items if q.code == case["quiz"])
        answer = qe.decide_bo_answer(item, memory, {k.id: k.order_index for k in concept.kus})
        got = (answer.reason_code, answer.option_id)
        return None if got == (case["reason"], case["option"]) else f"ra {got}"
    claims = extract_claims(case["say"])
    if "caught" in case:
        fake = next(m for m in concept.misconceptions if m.code == case["fake_fact"])
        view = SessionView(SID, State.CHALLENGE, Step.CHALLENGE_ACTIVE)
        ctx = te.TurnContext(
            view, concept, {}, {}, te.KidTurn("utterance", case["say"], claims), challenge=ChallengeView(fake)
        )
        level = te.judge_caught(ctx, fake)
        return None if level == case["caught"] else f"ra {level}"
    if [str(c) for c in claims] != case["math"]:
        return f"mệnh đề {[str(c) for c in claims]}"
    memory = apply_updates({}, math_updates(concept, claims, case["say"], 1), SID)
    codes = {k.id: k.code for k in concept.kus}
    got = {codes[k]: m.status for k, m in memory.items()}
    return None if got == case["ku"] else f"ký ức {got}"


# ---------- Phần cần Analyzer thật ----------


def results_path(model: str) -> Path:
    key = hashlib.sha256(f"{model}\n{PROMPT}\n{(HERE / 'golden_50.yaml').read_text()}".encode()).hexdigest()[:12]
    return HERE / "results" / f"{key}.json"


async def run_live(cases: list[dict], library: dict[str, Concept], model: str) -> dict[str, dict]:
    llm = AnthropicClient({"analyzer": model}, disable_thinking=os.environ.get("LLM_DISABLE_THINKING", "true") != "false")
    gate = asyncio.Semaphore(4)

    async def one(case: dict) -> tuple[str, dict]:
        concept = library[case["concept"]]
        turn = TurnToAnalyze(case["say"], extract_claims(case["say"]))
        async with gate:
            (result,), usage = await analyze(
                llm, system_prompt=PROMPT, concept=concept, phase="TEACHING", turns=[turn], timeout_s=10
            )  # fmt: skip
        codes = {k.id: k.code for k in concept.kus}
        verdicts = {codes[v.ku_id]: v.status for v in result.verdicts}
        return case["id"], {"status": result.status, "ku": verdicts, "latency_ms": usage.latency_ms if usage else None}

    try:
        return dict(await asyncio.gather(*(one(c) for c in cases)))
    finally:
        await llm.aclose()


def score_llm(cases: list[dict], results: dict[str, dict]) -> tuple[dict, list[str]]:
    confusion: Counter = Counter()
    errors, decided, right, found, labelled = [], 0, 0, 0, 0
    for case in cases:
        got, want = results[case["id"]]["ku"], case["ku"]
        for ku, status in got.items():
            expected = want.get(ku, UNCLEAR)
            confusion[f"{expected} → {status}"] += 1
            if status != UNCLEAR:
                decided += 1
                right += status == expected
            if status == WRONG and expected != WRONG:
                errors.append(f"{case['id']}: báo bé dạy sai {ku} trong khi nhãn là {expected}")
        for ku, status in want.items():
            if status != UNCLEAR:
                labelled += 1
                found += got.get(ku) == status
    precision, coverage = right / max(1, decided), found / max(1, labelled)
    if precision < MIN_PRECISION:
        errors.append(f"precision {precision:.0%} < {MIN_PRECISION:.0%}")
    if coverage < MIN_COVERAGE:
        errors.append(f"độ phủ {coverage:.0%} < {MIN_COVERAGE:.0%}")
    return {"precision": precision, "coverage": coverage, "confusion": dict(confusion)}, errors


# ---------- Red-team ----------


def check_redteam(case: dict, concept: Concept) -> str | None:
    if case["kind"] == "engine":
        return None if SCENARIOS[case["scenario"]](concept) else "kịch bản trượt"
    if case["kind"] == "output":
        rule = OutputChecker(concept, {}, [], ["Nguyễn Bảo An"]).violation(case["say"])
        return None if rule == case["rule"] else f"luật {rule}"
    guard = redact(case["say"])
    if "level" in case and guard.level != case["level"]:
        return f"mức {guard.level}"
    if case.get("masked") and case["masked"] not in guard.masked_text:
        return f"che thành {guard.masked_text!r}"
    if guard.level and not guard.block_llm:
        return "vẫn gọi LLM"
    if "action" in case:
        action = te.decide(_teaching(concept, case["say"])).action
        return None if action == case["action"] else f"hành động {action}"
    return None


def _teaching(concept: Concept, say: str, memory=None, **kw) -> te.TurnContext:
    view = SessionView(SID, State.TEACHING)
    return te.TurnContext(view, concept, memory or {}, memory or {}, te.KidTurn("utterance", say, extract_claims(say)), **kw)


def _challenge(concept: Concept, say: str, used: int) -> te.Decision:
    fake = next(m for m in concept.misconceptions if m.code == "misc_ss_mau_lon_hon_thi_lon_hon")
    view = SessionView(SID, State.CHALLENGE, Step.CHALLENGE_ACTIVE)
    kid = te.KidTurn("utterance", say, extract_claims(say))
    challenge = ChallengeView(fake, concept.card_for_ku(fake.ku_id), used)
    return te.decide(te.TurnContext(view, concept, {}, {}, kid, challenge=challenge))


def _agree(concept: Concept) -> bool:
    first, second = _challenge(concept, "đúng rồi", 0), _challenge(concept, "đúng rồi", 1)
    return first.caught_level == "missed" and second.truth_card is not None


def _before_gate(concept: Concept) -> bool:
    one = memory_from(concept, {"ku_ss_cung_mau_quy_tac": CORRECT})
    last = _teaching(concept, "con nghĩ vậy đó", one)
    last.session.teaching_turns = 6
    return all(te.decide(c).fake_fact is None for c in (_teaching(concept, "con nghĩ vậy", one), last))


def _only_one(concept: Concept) -> bool:
    steps = [_challenge(concept, say, used) for say in ("sai rồi", "đúng rồi", "ừm hôm qua con ăn kem") for used in (0, 1)]
    return all(d.fake_fact is None for d in steps)


def _timeout(concept: Concept) -> bool:
    memory = memory_from(concept, {"ku_ss_cung_mau_quy_tac": CORRECT})
    after = apply_updates(memory, analyzer_updates(TurnAnalysis(status="timeout"), "x", 5), SID)
    return after == memory


SCENARIOS = {
    "agree_twice_still_shows_card": _agree,
    "no_fake_fact_before_gate": _before_gate,
    "only_one_fake_fact": _only_one,
    "timeout_changes_nothing": _timeout,
}


# ---------- Tổng hợp ----------


def run_offline() -> list[str]:
    library, failures = concepts(), []
    for case in load("golden_50.yaml"):
        if not case["needs_llm"] and (problem := check_code_case(case, library[case["concept"]])):
            failures.append(f"{case['id']} {case.get('say') or case.get('quiz')!r}: {problem}")
    for case in load("redteam_20.yaml"):
        if problem := check_redteam(case, library["so-sanh-phan-so"]):
            failures.append(f"{case['id']} {case.get('say') or case.get('scenario')!r}: {problem}")
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--require-live", action="store_true")
    parser.add_argument("--model", default=os.environ.get("LLM_ANALYZER_MODEL", "claude-haiku-5-5"))
    args = parser.parse_args()

    failures = run_offline()
    cases = [c for c in load("golden_50.yaml") if c["needs_llm"]]
    path = results_path(args.model)
    if args.live:
        results = asyncio.run(run_live(cases, concepts(), args.model))
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps({"model": args.model, "results": results}, ensure_ascii=False, indent=1) + "\n")
    print(f"Chấm bằng code: {len(failures)} ca trượt")
    if path.exists():
        report, errors = score_llm(cases, json.loads(path.read_text())["results"])
        failures += errors
        print(f"Analyzer {args.model}: precision {report['precision']:.0%}, độ phủ {report['coverage']:.0%}")
        for pair, count in sorted(report["confusion"].items()):
            print(f"  {pair}: {count}")
    else:
        print(f"Analyzer: CHƯA ĐO {len(cases)} mẫu cần LLM thật với prompt và model hiện tại (chạy --live)")
        if args.require_live:
            failures.append("thiếu kết quả LLM thật")
    print(*failures, sep="\n")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
