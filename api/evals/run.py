"""Chạy Eval 50 và Red-team 20 (Phụ lục C).

uv run python -m evals.run                  # phần chấm bằng code + kết quả LLM đã ghi cho đúng prompt/model này
uv run python -m evals.run --live           # gọi Analyzer thật (tốn phí), ghi evals/results/<khóa>.json
uv run python -m evals.run --live --rpm 8   # giãn nhịp cho tài khoản bị giới hạn; chạy lại chỉ gọi mẫu chưa đo
uv run python -m evals.run --live --runs 3  # model trả lời mỗi lần một khác: đo nhiều lượt rồi gộp lại
uv run python -m evals.run --require-live   # cổng phát hành: thiếu kết quả LLM thật thì trượt
uv run python -m evals.run --live --pair    # gộp 2 câu một lời gọi, như hàng đợi chấm nền ở pha dạy học
uv run python -m evals.run --cases analyzer_dev.yaml --live   # bộ câu để chỉnh prompt; cổng chỉ tính trên golden_50

File kết quả giữ câu trả lời thô của model, nên sửa phần hậu kiểm thì chấm lại được mà không phải gọi lại. Khóa
của file tính từ đúng những gì gửi đi: đổi model, prompt, schema hay nội dung bài học thì phải đo lại.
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

from app.core.config import Settings
from app.core.llm_client import LLMClient, LLMResult, LLMUsage, make_llm
from app.engine import quiz_engine as qe
from app.engine import turn_engine as te
from app.engine.analyzer import OUTPUT_SCHEMA, Aliases, TurnAnalysis, TurnToAnalyze, analyze, build_context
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
# Phép đo chờ tới 10 giây để tách "model hiểu sai" khỏi "model trả lời chậm"; lượt đồng bộ thật thì cắt ở đây.
ANALYZER_CUTOFF_MS = int(Settings.model_fields["analyzer_timeout_s"].default * 1000)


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


class Tape:
    """Đứng giữa Analyzer và model: ghi câu trả lời thô, hoặc phát lại câu đã ghi khi không có `llm`."""

    def __init__(self, llm: LLMClient | None = None, raw: str | None = None) -> None:
        self.llm, self.raw = llm, raw

    def model_for(self, component: str) -> str:
        return self.llm.model_for(component) if self.llm else "tape"

    async def complete_json(self, **request) -> LLMResult:
        result = await self.llm.complete_json(**request) if self.llm else LLMResult(self.raw or "", LLMUsage("tape"))
        self.raw = result.text
        return result


def as_turn(case: dict) -> TurnToAnalyze:
    return TurnToAnalyze(case["say"], extract_claims(case["say"]))


Call = list[dict]  # các câu gửi chung một lời gọi: 1 câu, hoặc 2 câu như hàng đợi chấm nền ở pha TEACHING


def plan_calls(cases: list[dict], pair: bool) -> list[Call]:
    """Ghép câu ở nửa đầu với câu ở nửa sau của cùng khái niệm, để một lời gọi có hai câu khác loại."""
    if not pair:
        return [[case] for case in cases]
    calls = []
    for name in dict.fromkeys(c["concept"] for c in cases):
        group = [c for c in cases if c["concept"] == name]
        half = (len(group) + 1) // 2
        calls += [group[i : i + half + 1 : half] for i in range(half)]
    return calls


def results_path(model: str, calls: list[Call], library: dict[str, Concept]) -> Path:
    sent = [model, PROMPT, json.dumps(OUTPUT_SCHEMA)]
    for call in calls:
        concept = library[call[0]["concept"]]
        turns = [as_turn(case) for case in call]
        sent.append(build_context(concept, "TEACHING", turns, None, Aliases(concept)).model_dump_json())
    return HERE / "results" / f"{hashlib.sha256('\n'.join(sent).encode()).hexdigest()[:12]}.json"


async def judge(call: Call, library: dict[str, Concept], tape: Tape) -> tuple[dict[str, dict], LLMUsage | None]:
    concept = library[call[0]["concept"]]
    turns = [as_turn(case) for case in call]
    results, usage = await analyze(tape, system_prompt=PROMPT, concept=concept, phase="TEACHING", turns=turns, timeout_s=10)
    codes = {k.id: k.code for k in concept.kus}
    verdicts = [{"status": r.status, "ku": {codes[v.ku_id]: v.status for v in r.verdicts}} for r in results]
    return {case["id"]: v for case, v in zip(call, verdicts, strict=True)}, usage


async def run_live(calls: list[Call], library: dict[str, Concept], model: str, rpm: float) -> dict[str, dict]:
    env = os.environ
    llm = make_llm(
        env.get("LLM_PROVIDER", "anthropic"),
        {"analyzer": model},
        disable_thinking=env.get("LLM_DISABLE_THINKING", "true") != "false",
        base_url=env.get("LLM_BASE_URL", ""),
        api_key=env.get("LLM_API_KEY", ""),
    )
    gate = asyncio.Semaphore(4)

    async def one(index: int, call: Call) -> dict[str, dict]:
        await asyncio.sleep(index * 60 / rpm if rpm else 0)
        tape = Tape(llm)
        async with gate:
            results, usage = await judge(call, library, tape)
        # Câu trả lời thô chung cho cả lời gọi, ghi ở câu đầu tiên
        first = {"latency_ms": usage.latency_ms if usage else None, "raw": tape.raw}
        return {case["id"]: results[case["id"]] | (first if i == 0 else {}) for i, case in enumerate(call)}

    try:
        done = await asyncio.gather(*(one(i, call) for i, call in enumerate(calls)))
        return {case_id: result for part in done for case_id, result in part.items()}
    finally:
        await llm.aclose()


async def rescore(calls: list[Call], library: dict[str, Concept], runs: list[dict[str, dict]]) -> None:
    """Chấm lại câu trả lời thô bằng phần hậu kiểm hiện tại."""
    for run in runs:
        for call in calls:
            if (raw := run.get(call[0]["id"], {}).get("raw")) is not None:
                for case_id, result in (await judge(call, library, Tape(raw=raw)))[0].items():
                    run[case_id] |= result


def score_llm(cases: list[dict], runs: list[dict[str, dict]]) -> tuple[dict, list[str]]:
    """Gộp mọi lượt đo rồi mới tính tỉ lệ."""
    confusion: Counter = Counter()
    blamed: Counter = Counter()
    decided, right, found, labelled = 0, 0, 0, 0
    for results, case in ((run, case) for run in runs for case in cases):
        got, want = results[case["id"]]["ku"], case["ku"]
        for ku, status in got.items():
            expected = want.get(ku, UNCLEAR)
            confusion[f"{expected} → {status}"] += 1
            if status != UNCLEAR:
                decided += 1
                right += status == expected
            if status == WRONG and expected != WRONG:
                blamed[f"{case['id']}: báo bé dạy sai {ku} trong khi nhãn là {expected}"] += 1
        for ku, status in want.items():
            if status != UNCLEAR:
                labelled += 1
                found += got.get(ku) == status
    precision, coverage = right / max(1, decided), found / max(1, labelled)
    errors = [f"{what} ({n}/{len(runs)} lượt)" for what, n in blamed.items()]
    if precision < MIN_PRECISION:
        errors.append(f"precision {precision:.1%} < {MIN_PRECISION:.0%}")
    if coverage < MIN_COVERAGE:
        errors.append(f"độ phủ {coverage:.1%} < {MIN_COVERAGE:.0%}")
    return {"precision": precision, "coverage": coverage, "confusion": dict(confusion)}, errors


def mistakes(cases: list[dict], runs: list[dict[str, dict]]) -> list[str]:
    """Từng câu bị chấm khác nhãn, kèm số lượt, để biết phải sửa gì."""
    out: Counter = Counter()
    for run in runs:
        for case in cases:
            got = run[case["id"]]["ku"]
            for ku in {**case["ku"], **got}:
                want, said = case["ku"].get(ku, UNCLEAR), got.get(ku, UNCLEAR)
                if want != said:
                    out[f"{case['id']} {case['say']!r}: {ku} nhãn {want}, ra {said}"] += 1
    return [f"{what} ({n}/{len(runs)} lượt)" for what, n in sorted(out.items())]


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
    parser.add_argument("--rpm", type=float, default=0, help="số lời gọi mỗi phút, 0 = không giãn")
    parser.add_argument("--runs", type=int, default=1, help="số lượt đo cần có")
    parser.add_argument("--cases", default="golden_50.yaml", help="file mẫu cần LLM trong evals/")
    parser.add_argument("--pair", action="store_true", help="gộp 2 câu một lời gọi, như hàng đợi chấm nền")
    parser.add_argument("--model", default=os.environ.get("LLM_ANALYZER_MODEL", "claude-haiku-5-5"))
    args = parser.parse_args()

    failures = run_offline()
    library = concepts()
    cases = [c for c in load(args.cases) if c["needs_llm"]]
    calls = plan_calls(cases, args.pair)
    path = results_path(args.model, calls, library)
    runs: list[dict[str, dict]] = json.loads(path.read_text())["runs"] if path.exists() else []
    runs += [{} for _ in range(args.runs - len(runs))]

    def unmeasured(run: dict[str, dict]) -> list[Call]:
        # `error` là mạng, khóa hoặc giới hạn tần suất: chưa đo được, không phải model trả lời kém
        return [call for call in calls if run.get(call[0]["id"], {}).get("status", "error") == "error"]

    for run in runs if args.live else []:
        if missing := unmeasured(run):
            run |= asyncio.run(run_live(missing, library, args.model, args.rpm))
            path.parent.mkdir(exist_ok=True)
            saved = {"model": args.model, "cases": args.cases, "pair": args.pair, "runs": runs}
            path.write_text(json.dumps(saved, ensure_ascii=False, indent=1) + "\n")
    asyncio.run(rescore(calls, library, runs))
    todo = [call for run in runs for call in unmeasured(run)]
    title = f"Analyzer {args.model}, {args.cases}{', gộp 2 câu' if args.pair else ''}"
    measured = [r for run in runs for r in run.values()]
    print(f"Chấm bằng code: {len(failures)} ca trượt")
    if not todo:
        report, errors = score_llm(cases, runs)
        failures += errors
        latencies = sorted(r["latency_ms"] for r in measured if r.get("latency_ms"))
        print(f"{title}, {len(runs)} lượt: precision {report['precision']:.1%}, độ phủ {report['coverage']:.1%}")
        late = sum(ms > ANALYZER_CUTOFF_MS for ms in latencies)
        print(
            f"  độ trễ p50 {latencies[len(latencies) // 2]} ms, p90 {latencies[int(len(latencies) * 0.9)]} ms;"
            f" {late}/{len(latencies)} quá {ANALYZER_CUTOFF_MS} ms nên khi chạy thật sẽ thành `unclear`"
        )
        print(f"  trạng thái: {dict(Counter(r['status'] for r in measured))}")
        for pair, count in sorted(report["confusion"].items()):
            print(f"  {pair}: {count}")
        for miss in mistakes(cases, runs):
            print(f"  {miss}")
    else:
        print(f"{title}: CHƯA ĐO {len(todo)}/{len(calls) * len(runs)} lời gọi cần LLM thật (chạy --live)")
        if args.live or args.require_live:
            failures.append("thiếu kết quả LLM thật")
    print(*failures, sep="\n")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
