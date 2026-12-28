"""Đọc PDF trong một tiến trình riêng, có giới hạn bộ nhớ và thời gian: file tải lên là dữ liệu lạ, nó làm hỏng
tiến trình này thì API vẫn chạy. Chỉ `pdf.py` gọi file này, không import gì của ứng dụng.

    python -I pdf_worker.py read <file.pdf>              → JSON {"pages": [chữ từng trang], "toc": [[tên, trang]]}
    python -I pdf_worker.py page <file.pdf> <trang> <px>  → ảnh JPEG ra stdout
"""

import json
import sys

MAX_PAGES = 600
MAX_PAGE_CHARS = 12_000
MEMORY = 2 * 1024**3
CPU_S = 60


def limit() -> None:
    try:
        import resource
    except ImportError:  # Windows
        return
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    resource.setrlimit(resource.RLIMIT_CPU, (CPU_S, CPU_S))


def main() -> int:
    limit()
    import pypdfium2 as pdfium

    action, path = sys.argv[1:3]
    try:
        doc = pdfium.PdfDocument(path)
    except pdfium.PdfiumError as exc:
        print("password" if "password" in str(exc).lower() else "unreadable", file=sys.stderr)
        return 3
    if action == "read":
        if len(doc) > MAX_PAGES:
            print("too_long", file=sys.stderr)
            return 3
        pages = []
        for page in doc:
            text = page.get_textpage()
            pages.append(text.get_text_range()[:MAX_PAGE_CHARS])
            text.close()
            page.close()
        toc = []
        for mark in doc.get_toc():
            dest = mark.get_dest()
            index = dest.get_index() if dest else None
            if index is not None:
                toc.append([mark.get_title(), index + 1])
        sys.stdout.write(json.dumps({"pages": pages, "toc": toc}))  # ASCII: không phụ thuộc bảng mã của máy
        return 0
    page = doc[int(sys.argv[3]) - 1]
    width = int(sys.argv[4])
    # Trang khổ bất thường: cạnh dài không quá 2 lần chiều rộng yêu cầu
    scale = min(width / page.get_width(), 2 * width / page.get_height())
    image = page.render(scale=scale).to_pil().convert("RGB")
    image.save(sys.stdout.buffer, "JPEG", quality=82)
    return 0


if __name__ == "__main__":
    sys.exit(main())
