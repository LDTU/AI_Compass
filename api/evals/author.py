"""Đo phần soạn bài từ tài liệu bằng 25 trang mẫu tự viết (§11.9, Phụ lục C).

uv run python -m evals.author                       # chấm lại kết quả đã ghi cho đúng prompt/model này, không gọi AI
uv run python -m evals.author --live --rpm 18       # cho AI thật soạn các trang chưa đo
uv run python -m evals.author --only l3-chia-co-du --live
uv run python -m evals.author --show l3-chia-co-du  # đọc nguyên bài AI soạn
uv run python -m evals.author --saved results/author-….json   # chấm lại một lần đo cũ

Chạy lại mỗi khi đổi lời dặn AI (B3b, B3c) hoặc đổi model. Bảng gom lỗi theo nhóm là chỗ bắt đầu sửa. Code chỉ đếm được
lỗi nó nhìn thấy: sau mỗi lần đổi lời dặn vẫn phải có người đọc bài bằng `--show`. File kết quả giữ câu trả lời thô
nên sửa máy kiểm thì chấm lại được mà không phải gọi AI.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import yaml

sys.path.append(str(Path(__file__).resolve().parents[2]))  # gói `content` nằm ở gốc repo

from app.authoring.author import SCHEMA, Source, write
from app.authoring.draft import Origin, report
from app.authoring.review import SCHEMA as REVIEW_SCHEMA
from app.authoring.review import review
from app.core.llm_client import LLMClient, LLMError, LLMResult, LLMUsage, make_llm

HERE = Path(__file__).parent
PROMPTS = HERE.parent / "app" / "prompts"
PROMPT = (PROMPTS / "author_v1.txt").read_text(encoding="utf-8")
REVIEWER = (PROMPTS / "reviewer_v1.txt").read_text(encoding="utf-8")
CASES = yaml.safe_load((HERE / "author_pages.yaml").read_text(encoding="utf-8"))["cases"]
TIMEOUT_S = 300


def key(*sent) -> str:
    return hashlib.sha256(json.dumps(sent, ensure_ascii=False).encode()).hexdigest()[:12]


class Tape:
    """Ghi câu trả lời thô của từng vòng soạn và của lượt soát; không có `llm` thì phát lại câu đã ghi."""

    def __init__(self, llm: LLMClient | None, raw: list[str], checked: str | None = None, wait=None) -> None:
        self.llm, self.raw, self.checked, self.wait, self.at = llm, raw, checked, wait, 0

    def model_for(self, component: str) -> str:
        return self.llm.model_for(component) if self.llm else "tape"

    async def compose_json(self, **request) -> LLMResult:
        checking = request["component"] == "content_review"
        text = self.checked if checking else self.raw[self.at] if self.at < len(self.raw) else None
        if text is None:
            if self.llm is None:
                raise LLMError("error")  # máy kiểm nay khó hơn lúc đo: dừng ở bản tốt nhất đã có
            await self.wait()
            text = (await self.llm.compose_json(**request)).text
            if checking:
                self.checked = text
            else:
                self.raw.append(text)
        self.at += not checking
        return LLMResult(text, LLMUsage("tape"))


def pacer(rpm: float):
    """Mọi lời gọi, kể cả vòng sửa, cách nhau ít nhất 60/rpm giây."""
    lock, last = asyncio.Lock(), [0.0]

    async def wait() -> None:
        async with lock:
            await asyncio.sleep(max(0.0, last[0] + 60 / rpm - time.monotonic()) if rpm else 0)
            last[0] = time.monotonic()

    return wait


def origin(case: dict) -> Origin:
    tag = "gv" + hashlib.sha256(case["id"].encode()).hexdigest()[:8]
    return Origin(tag, case["grade"], "khac", f"Trang mẫu {case['id']}")


async def draft(case: dict, tape: Tape) -> dict:
    o, source, quiet = origin(case), Source({1: case["page"]}), {"timeout_s": TIMEOUT_S, "on_usage": lambda _: None}
    written = await write(tape, PROMPT, source, o, **quiet)
    notes = await review(tape, REVIEWER, source, o, written.draft, **quiet) if written.draft else None
    return {
        "status": "refused" if written.refusal else "ok" if written.passed else "audit_failed",
        "refusal": written.refusal,
        "about": written.about,
        "rounds": tape.at,
        "findings": report(written.findings, o.tag),
        "review": notes,
        "draft": written.draft.model_dump() if written.draft else None,
    }


def client(model: str, reviewer: str) -> LLMClient:
    env = os.environ
    return make_llm(
        env.get("LLM_PROVIDER", "anthropic"),
        {"content_authoring": model, "content_review": reviewer},
        disable_thinking=env.get("LLM_DISABLE_THINKING", "true") != "false",
        base_url=env.get("LLM_BASE_URL", ""),
        api_key=env.get("LLM_API_KEY", ""),
    )


async def measure(cases: list[dict], models: tuple[str, str], rpm: float, saved: dict[str, dict], path: Path) -> None:
    llm, wait, gate, checked = client(*models), pacer(rpm), asyncio.Semaphore(8), key(models[1], REVIEWER, REVIEW_SCHEMA)

    async def one(case: dict) -> None:
        old = saved.get(case["id"], {})
        async with gate:
            tape = Tape(llm, list(old.get("raw", [])), old.get("review") if old.get("review_key") == checked else None, wait)
            known, started = len(tape.raw), time.monotonic()
            try:
                await draft(case, tape)
            except (LLMError, TimeoutError) as exc:
                print(f"{case['id']}: không gọi được ({type(exc).__name__})", flush=True)
                return
            seconds = round(time.monotonic() - started)
            saved[case["id"]] = {"raw": tape.raw, "review": tape.checked, "review_key": checked}
            _write(path, {"model": models[0], "reviewer": models[1], "cases": dict(sorted(saved.items()))})
            print(f"{case['id']}: soạn {len(tape.raw)} vòng ({len(tape.raw) - known} vòng mới), {seconds} giây", flush=True)

    try:
        await asyncio.gather(*(one(c) for c in cases))
    finally:
        await llm.aclose()


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def summary(cases: list[dict], results: dict[str, dict]) -> None:
    groups: dict[tuple[bool, str], list[str]] = defaultdict(list)
    for name, chosen in (("để chỉnh", False), ("để kiểm chứng", True)):
        some = [c for c in cases if c["id"] in results and bool(c.get("holdout")) == chosen]
        lessons = [results[c["id"]] for c in some if c["expect"] == "ok"]
        others = [results[c["id"]] for c in some if c["expect"] != "ok"]
        done = [r for r in lessons if r["status"] == "ok"]
        print(
            f"Trang {name}: {len(done)}/{len(lessons)} bài qua máy kiểm, {sum(r['rounds'] == 1 for r in done)} bài qua ngay"
            f" vòng đầu; từ chối đúng {sum(r['status'] == 'refused' for r in others)}/{len(others)} trang không được soạn"
        )
    for case in cases:
        r = results.get(case["id"])
        if not r:
            continue
        note = f" ({r['refusal']})" if r.get("refusal") else ""
        counts = Counter(f["rule"] for f in r["findings"])
        looked = "chưa soát được" if r["review"] is None else f"AI soát nghi {len(r['review'])} chỗ"
        print(
            f"  {case['id']:<24} {r['status']}{note}, {r['rounds']} vòng, {dict(counts)}{f', {looked}' if r['draft'] else ''}"
        )
        for n in r["review"] or []:
            groups[(True, f"AI soát, {n['field'].split('.')[0]}")].append(f"{case['id']} phần {n['part']}: {n['message']}")
        for f in r["findings"]:
            groups[(not f["blocking"], f["rule"])].append(f"{case['id']} phần {f['part'] or '-'}: {f['message']}")
    for (soft, rule), lines in sorted(groups.items()):
        print(f"\n{'Cần đọc' if soft else 'LỖI CHẶN'} {rule}: {len(lines)}")
        for line in lines:
            print(f"  {line}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--rpm", type=float, default=0, help="số lời gọi mỗi phút, 0 = không giãn")
    parser.add_argument("--only", nargs="*", help="chỉ các trang này")
    parser.add_argument("--again", action="store_true", help="đo lại cả trang đã có kết quả")
    parser.add_argument("--show", help="in nguyên bài của một trang")
    parser.add_argument("--saved", type=Path, help="chấm lại file kết quả này")
    parser.add_argument("--model", default=os.environ.get("LLM_AUTHORING_MODEL") or "claude-opus-5-6")
    parser.add_argument("--reviewer", default=os.environ.get("LLM_REVIEW_MODEL") or os.environ.get("LLM_AUTHORING_MODEL"))
    args = parser.parse_args()
    args.reviewer = args.reviewer or args.model

    cases = [c for c in CASES if not args.only or c["id"] in args.only]
    path = args.saved or HERE / "results" / f"author-{key(args.model, PROMPT, SCHEMA, CASES)}.json"
    saved = json.loads(path.read_text(encoding="utf-8"))["cases"] if path.exists() else {}
    if args.live:
        if args.again:
            saved = {k: v for k, v in saved.items() if k not in {c["id"] for c in cases}}
        asyncio.run(measure(cases, (args.model, args.reviewer), args.rpm, saved, path))
    known = [c for c in cases if c["id"] in saved]
    results = {c["id"]: asyncio.run(draft(c, Tape(None, (s := saved[c["id"]])["raw"], s["review"]))) for c in known}
    if args.show:
        print(json.dumps(results[args.show], ensure_ascii=False, indent=1))
        return 0
    print(f"{args.model}, {path.name}: đã đo {len(known)}/{len(cases)} trang")
    summary(cases, results)
    return 0 if len(known) == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
