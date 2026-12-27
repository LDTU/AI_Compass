"""Cổng STT Tuần 2 (§11.6.4): đo độ đúng cụm phân số và độ trễ của một nhà cung cấp.

    uv run python ../scripts/voice_spike_eval.py --provider local --samples <thư mục>

Thư mục chứa `labels.csv` (file,fractions,duration_ms; fractions cách nhau bởi dấu cách, vd "1/3 1/2") và audio.
Chỉ dùng mẫu có đồng ý `research_voice_spike`. Audio phải mã hóa khi lưu và xóa sau khi chốt cổng.
"""

from __future__ import annotations

from _common import ROOT  # thêm repo vào sys.path nên phải đứng trước

# isort: split
import argparse
import asyncio
import csv
import statistics
import time
from collections import Counter
from pathlib import Path

from app.engine.math_check import normalize
from app.voice import VoiceError, make_voice
from fetch_voice_models import DEFAULT_DIR

MIN_ACCURACY = 0.85
MIN_SAMPLES = 30
MIMES = {".m4a": "audio/mp4", ".mp4": "audio/mp4", ".ogg": "audio/ogg", ".mp3": "audio/mpeg", ".wav": "audio/wav"}


async def main(args: argparse.Namespace) -> int:
    folder = args.samples.resolve()
    if ROOT in folder.parents:
        raise SystemExit("Để giọng trẻ em ngoài repo, tránh commit nhầm")
    voice = make_voice(args.provider, DEFAULT_DIR)
    hit = total = 0
    seconds, failures = [], 0
    with (folder / "labels.csv").open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        want = Counter(row["fractions"].split())
        path = folder / row["file"]
        mime = MIMES.get(path.suffix.lower(), "audio/webm")
        started = time.monotonic()
        try:
            result = await voice.transcribe(path.read_bytes(), mime, int(row["duration_ms"]))
        except VoiceError:
            failures += 1
            got: Counter = Counter()
        else:
            seconds.append(time.monotonic() - started)
            got = Counter(str(f) for f in normalize(result.text)[1])
        hit += sum((want & got).values())
        total += sum(want.values())
        if want != got:
            print(f"{row['file']}: nhãn {' '.join(want.elements())} · nghe {' '.join(got.elements()) or '(không có)'}")
    accuracy = hit / max(1, total)
    p90 = statistics.quantiles(seconds, n=10)[-1] if len(seconds) > 1 else float("nan")
    print(f"{args.provider}: {len(rows)} mẫu, đúng {accuracy:.1%} cụm phân số (ngưỡng {MIN_ACCURACY:.0%}), {failures} lỗi")
    print(f"Riêng STT p90 {p90:.2f}s. Ngưỡng p90 ≤ 4,5s tính từ lúc thả nút tới tiếng đầu tiên: đo trên máy thật qua 4G.")
    if len(rows) < MIN_SAMPLES:
        print(f"Mới có {len(rows)} mẫu, cần ít nhất {MIN_SAMPLES} thì kết luận mới có nghĩa.")
        return 1
    return 0 if accuracy >= MIN_ACCURACY else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--provider", required=True)
    parser.add_argument("--samples", type=Path, required=True)
    raise SystemExit(asyncio.run(main(parser.parse_args())))
