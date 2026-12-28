"""Soạn nháp bài học từ một PDF giáo trình rồi ghi vào thư viện chung ở dạng YAML (§11.9), cho đội nội dung.

    uv run python ../scripts/import_pdf.py sgk.pdf                                      # liệt kê bài tìm được
    uv run python ../scripts/import_pdf.py sgk.pdf --grade 3 --pages 60-63 --source "Toán 3 KNTT tập 1"

Bài mới nằm ở content/<tên-bài>/ với `teacher_approved: false`. Đọc lại từng câu, sửa, chạy content.audit, rồi đưa giáo
viên cố vấn duyệt. Dùng cấu hình LLM trong .env. Chỉ nạp tài liệu mình được phép dùng.
"""

from __future__ import annotations

from _common import ROOT  # thêm repo vào sys.path nên phải đứng trước

# isort: split
import argparse
import asyncio
import re
from pathlib import Path

from app.authoring import pdf
from app.authoring.author import SERIES, Source, write
from app.authoring.draft import Origin, part_of, slug, to_bundle
from app.authoring.review import review
from app.core.config import get_settings
from app.core.mock_llm import MockLLMClient
from app.services.container import PROMPTS, make_client

# isort: split
from content.audit import audit_bundle
from content.schema import write_bundle

REFUSALS = {"not_math": "không phải Toán", "above_primary": "Toán trên tiểu học", "no_lesson": "không có kiến thức để dạy"}


def tag_for(name: str) -> str:
    """Mã dùng trong mọi id của bài: "chu-vi-hinh-vuong" → "chu_vi_hinh_vuong"."""
    return re.sub(r"\W+", "_", name)[:30].strip("_")


async def main(args: argparse.Namespace) -> int:
    data = args.file.read_bytes()
    text = await pdf.read(data)
    if not args.pages:
        for lesson in text.lessons:
            print(f"--pages {lesson['from']}-{lesson['to']}\t{lesson['title']}")
        scanned = sum(map(pdf.is_scanned, text.pages))
        print(f"{len(text.pages)} trang, {len(text.lessons)} bài, {scanned} trang chụp (AI sẽ đọc bằng ảnh)")
        return 0
    first, _, last = args.pages.partition("-")
    numbers = range(int(first), int(last or first) + 1)
    if not numbers or numbers[0] < 1 or numbers[-1] > len(text.pages) or len(numbers) > 12:
        raise SystemExit("--pages phải nằm trong file và không quá 12 trang")
    settings = get_settings()
    llm = MockLLMClient() if settings.llm_provider == "mock" else make_client(settings)
    images = settings.author_images
    source = Source({n: text.pages[n - 1] for n in numbers})
    for n in numbers:
        if images == "all" or (images == "scanned" and pdf.is_scanned(text.pages[n - 1])):
            source.images.append(await pdf.page_image(data, n))
    label = f"{args.source or args.file.stem}, trang {args.pages} của file, chờ đối chiếu"
    draft_origin = Origin("nhap", args.grade, args.series, label)
    prompt = (PROMPTS / "author_v1.txt").read_text(encoding="utf-8")
    usages = []
    try:
        done = await write(
            llm, prompt, source, draft_origin, timeout_s=settings.llm_authoring_timeout_s, on_usage=usages.append
        )
        if done.draft:  # chỉ để người đọc biết chỗ nào nên xem kỹ, không đổi gì trong bài
            reviewer = (PROMPTS / "reviewer_v1.txt").read_text(encoding="utf-8")
            timeout = {"timeout_s": settings.llm_authoring_timeout_s, "on_usage": usages.append}
            notes = await review(llm, reviewer, source, draft_origin, done.draft, **timeout)
    finally:
        await llm.aclose()
    if done.refusal:
        raise SystemExit(f"AI không soạn được từ các trang này ({REFUSALS[done.refusal]}): {done.about}")
    if done.draft is None:
        raise SystemExit("AI không trả được bài đúng khuôn, thử lại hoặc chọn ít trang hơn")
    name = args.name or slug(done.draft.title)
    folder = ROOT / "content" / name
    if folder.exists():
        raise SystemExit(f"content/{name}/ đã có. Chọn tên khác bằng --name")
    origin = Origin(tag_for(name), args.grade, args.series, label, topic=name)
    bundle = to_bundle(done.draft, origin)
    write_bundle(bundle, folder, f"{done.draft.title}\nAI soạn nháp, chờ giáo viên cố vấn duyệt.")
    print(*(f for f in audit_bundle(bundle) if not f.blocking), sep="\n")
    print(*(f"Phải sửa: phần {part_of(f, 'nhap') or '-'}: {f.message}" for f in done.findings if f.blocking), sep="\n")
    print("AI chưa soát được bài này" if notes is None else f"AI soát nghi {len(notes)} chỗ")
    print(*(f"  phần {n['part']}, {n['field']}: {n['message']}" for n in notes or []), sep="\n")
    tokens = sum(u.tokens_in for u in usages), sum(u.tokens_out for u in usages)
    state = "qua kiểm toán" if done.passed else "CÒN LỖI CHẶN, sửa rồi chạy content.audit"
    print(f"Đã ghi content/{name}/ ({state}), {tokens[0]} token vào, {tokens[1]} token ra")
    return 0 if done.passed else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", type=Path)
    parser.add_argument("--pages", help="vd 60-63 (số trang trong file)")
    parser.add_argument("--grade", type=int, default=4, choices=range(1, 6))
    parser.add_argument("--series", default="ket-noi-tri-thuc", choices=list(SERIES))
    parser.add_argument("--source", help="tên sách ghi vào source_ref")
    parser.add_argument("--name", help="tên thư mục trong content/")
    raise SystemExit(asyncio.run(main(parser.parse_args())))
