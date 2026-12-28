"""Giữ kế hoạch và code khớp nhau.

DDL ở §12.2 của plan là nguồn chuẩn cho revision 0001, prompt ở Phụ lục B là nguồn chuẩn cho
api/app/prompts. Script này so hai bên; chạy với --write để chép từ plan sang code.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "docs" / "HOC-TRO-AI-PROJECT-v2.3.md"
SQL = ROOT / "api" / "migrations" / "sql"
PROMPTS = ROOT / "api" / "app" / "prompts"


def fenced(text: str, heading: str, lang: str) -> str:
    """Khối code đầu tiên có ngôn ngữ `lang` nằm sau `heading`."""
    start = text.index(heading)
    match = re.compile(rf"^```{lang}\n(.*?)^```", re.S | re.M).search(text, start)
    if match is None:
        raise SystemExit(f"Không tìm thấy khối ```{lang} sau {heading!r}")
    return match.group(1)


def expected() -> dict[Path, str]:
    plan = PLAN.read_text(encoding="utf-8").replace("\r\n", "\n")
    ddl = fenced(plan, "### 12.2. DDL đầy đủ", "sql")
    ddl = ddl[: ddl.index("-- =====================================================================\n-- KHỐI B")]
    roles = fenced(plan, "### 12.3. Phân quyền DB", "sql")
    grants = roles[roles.index("-- Kho tĩnh: runtime CHỈ ĐỌC") :]
    return {
        SQL / "0001_core.sql": ddl.rstrip() + "\n",
        SQL / "0001_grants.sql": grants.rstrip() + "\n",
        PROMPTS / "analyzer_v2.txt": fenced(plan, "### B1. Prompt `Analyzer`", "text"),
        PROMPTS / "bo_speaker_v1.txt": fenced(plan, "### B2. Prompt `Bơ Speaker`", "text"),
        PROMPTS / "author_v1.txt": fenced(plan, "### B3b. Prompt `Soạn bài`", "text"),
        PROMPTS / "bo_chat_v1.txt": fenced(plan, "### B3c. Prompt `Trò chuyện với Bơ`", "text"),
        PROMPTS / "reviewer_v1.txt": fenced(plan, "### B3d. Prompt `Soát bài`", "text"),
        PROMPTS / "quiz_phrasing_v1.txt": fenced(plan, "### B3. Prompt `Quiz Phrasing`", "text"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="chép nội dung từ plan sang code")
    args = parser.parse_args()

    stale = []
    for path, content in expected().items():
        if args.write:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        elif not path.exists() or path.read_text(encoding="utf-8") != content:
            stale.append(path.relative_to(ROOT))
    if stale:
        print("Lệch so với plan (chạy: python scripts/check_plan_sync.py --write):")
        for path in stale:
            print(f"  - {path}")
        return 1
    print("Plan và code khớp nhau." if not args.write else "Đã chép từ plan sang code.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
