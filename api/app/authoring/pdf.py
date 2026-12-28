"""Đọc chữ, mục lục và ảnh từng trang của PDF; tìm các bài học trong đó."""

from __future__ import annotations

import asyncio
import json
import re
import sys
import tempfile
import unicodedata
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

WORKER = Path(__file__).with_name("pdf_worker.py")
TIMEOUT_S = 90
SCANNED_BELOW = 60  # trang có ít chữ hơn mức này coi như ảnh chụp
MAX_LESSONS = 200


class PdfError(Exception):
    """`reason`: password | too_long | unreadable"""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class PdfText:
    pages: list[str]
    lessons: list[dict[str, str | int]]  # {"title", "from", "to"}


async def _run(pdf: bytes, *args: str) -> bytes:
    with tempfile.NamedTemporaryFile(suffix=".pdf") as file:
        await asyncio.to_thread(file.write, pdf)
        file.flush()
        action, *rest = args
        process = await asyncio.create_subprocess_exec(
            sys.executable, "-I", str(WORKER), action, file.name, *rest,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )  # fmt: skip
        try:
            out, err = await asyncio.wait_for(process.communicate(), TIMEOUT_S)
        except (TimeoutError, asyncio.CancelledError) as exc:
            process.kill()
            await process.wait()
            if isinstance(exc, asyncio.CancelledError):
                raise
            raise PdfError("unreadable") from exc
    if process.returncode:
        said = err.decode(errors="replace").strip()
        raise PdfError(said if said in ("password", "too_long") else "unreadable")
    return out


async def read(pdf: bytes) -> PdfText:
    if not pdf.startswith(b"%PDF-"):
        raise PdfError("unreadable")
    data = json.loads(await _run(pdf, "read"))
    # Trang gõ bằng phông cũ thì bỏ phần chữ: AI đọc trang đó bằng ảnh, như trang chụp
    pages = ["" if is_garbled(p) else p for p in map(clean, data["pages"])]
    if not pages:
        raise PdfError("unreadable")
    return PdfText(pages, from_outline(data["toc"], len(pages)) or from_headings(pages))


async def page_image(pdf: bytes, page: int, width: int = 1100) -> bytes:
    return await _run(pdf, "page", str(page), str(width))


def clean(text: str) -> str:
    """Chữ đọc được. Ký tự điều khiển và NUL thì bỏ: PostgreSQL không nhận NUL trong JSONB."""
    text = unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))
    text = "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch) not in ("Cc", "Cs", "Co", "Cn"))
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t\u00a0]+", " ", text)).strip()


def is_scanned(text: str) -> bool:
    return len(text) < SCANNED_BELOW


_VIETNAMESE = re.compile(r"[ăđơưạ-ỹ]", re.I)
# Chữ Latin-1 mà tiếng Việt không dùng: dấu vết của phông TCVN3 (.VnTime: "Bµi 38") và VNI ("Baøi 38")
_LEFTOVER = re.compile(r"[¡-¯¸-¿´µ¶ÄÅÆÇËÎÏÐÑÖØÛÜÞßäåæçëîïðñöøûüþÿ\ufffd]")
_MATHS = re.compile(r"[°±²³·×÷«»¼½¾]")


def is_garbled(text: str) -> bool:
    """Tài liệu gõ bằng phông cũ nhìn thì đúng, nhưng chữ lấy ra là ký tự rác."""
    letters = sum(ch.isalpha() for ch in text)
    odd = len(_LEFTOVER.findall(_MATHS.sub("", text)))
    return odd >= 5 and odd > letters * 0.02 and odd > len(_VIETNAMESE.findall(text))


_LESSON = re.compile(r"^\s*(?:bài|tiết)\s+(\d{1,3})\b\s*[.:–-]?\s*(.*)$", re.I | re.M)
_NOT_A_TITLE = re.compile(r"^(?:trang\s+)?[\d\s.,…]*$", re.I)


def from_outline(toc: list[list], count: int) -> list[dict[str, str | int]]:
    found = [(clean(str(title)), int(page)) for title, page in toc if 1 <= int(page) <= count]
    lessons = [(t, p) for t, p in found if _LESSON.match(t)]
    return _ranges(lessons if len(lessons) >= 2 else [], count)


def from_headings(pages: list[str]) -> list[dict[str, str | int]]:
    """Dòng "Bài 38. Chu vi hình chữ nhật". Trang có từ 4 dòng như vậy là mục lục. Số bài phải tăng dần, vì sách cũng
    đánh số bài tập là "Bài 1", "Bài 2" bên trong từng bài học."""
    found: list[tuple[int, str, int]] = []
    for number, text in enumerate(pages, 1):
        lines = list(_LESSON.finditer(text))
        if len(lines) >= 4:
            continue
        for m in lines:
            title = m.group(2).strip()
            rest = text[m.end() :].lstrip("\n").split("\n", 1)[0].strip()
            if _NOT_A_TITLE.match(title):  # tên bài nằm ở dòng dưới
                title = "" if _LESSON.match(rest) else rest
            elif rest[:1].islower() and len(rest) < 40 and rest[-1] not in ".:?":  # tên bài dài, xuống dòng
                title = f"{title} {rest}"
            if title:
                found.append((int(m.group(1)), title, number))
    lessons = [(f"Bài {n}. {title}", page) for n, title, page in _longest_run(found)]
    return _ranges(lessons, len(pages))


def _longest_run(found: list[tuple[int, str, int]]) -> list[tuple[int, str, int]]:
    """Dãy tăng dài nhất. Hai dãy dài bằng nhau thì lấy dãy trải trên nhiều trang hơn."""
    best: list[list[tuple[int, str, int]]] = []
    for i, item in enumerate(found):
        before = [b for j, b in enumerate(best[:i]) if found[j][0] < item[0] and found[j][2] < item[2]]
        best.append([*max(before, key=len, default=[]), item])
    return max(best, key=lambda run: (len(run), run[-1][2] - run[0][2]), default=[])


def _ranges(lessons: list[tuple[str, int]], count: int) -> list[dict[str, str | int]]:
    lessons = sorted(lessons, key=lambda x: x[1])[:MAX_LESSONS]
    out = []
    for (title, start), (_, after) in pairwise([*lessons, ("", count + 1)]):
        out.append({"title": title[:160], "from": start, "to": max(start, after - 1)})
    return out
