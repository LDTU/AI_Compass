"""Tải tài liệu → AI soạn → kiểm toán → giáo viên duyệt → ghi YAML, vào kho → chỉ lớp của giáo viên đó học được."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import pytest
import pytest_asyncio
from content.audit import audit_bundle
from content.schema import load_bundle
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.authoring import author, pdf
from app.authoring.draft import LessonDraft, Origin, audit, report, tidy, to_bundle
from app.authoring.publisher import publish_once
from app.core.llm_client import LLMError, LLMResult, LLMUsage
from app.core.mock_llm import SAMPLE_LESSON
from app.core.security import Security

SAMPLE = Path(__file__).parent / "fixtures" / "giao-trinh-mau.pdf"
ORIGIN = Origin("gv0a1b2c3d", 3, "khac", "Giáo trình mẫu, trang 3–4")


def lesson(**changes) -> LessonDraft:
    return LessonDraft.model_validate(json.loads(SAMPLE_LESSON) | changes)


def changed(part: int, *path, value) -> LessonDraft:
    data = json.loads(SAMPLE_LESSON)
    node = data["parts"][part]
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    return LessonDraft.model_validate(data)


def blocking(d: LessonDraft, source: str = "") -> set[str]:
    return {f.rule for f in audit(d, ORIGIN, source) if f.blocking}


# ---------- Đọc PDF ----------


async def test_reads_text_and_finds_lessons_but_not_exercises():
    text = await pdf.read(SAMPLE.read_bytes())
    assert len(text.pages) == 6
    assert "(9 + 5) × 2 = 28 (cm)" in text.pages[2]
    assert text.lessons == [
        {"title": "Bài 1. Chu vi hình tam giác và hình chữ nhật", "from": 3, "to": 4},
        {"title": "Bài 2. Nhân số có hai chữ số với số có một chữ số", "from": 5, "to": 6},
    ]
    image = await pdf.page_image(SAMPLE.read_bytes(), 3)
    assert Image.open(io.BytesIO(image)).width == 1100


async def test_scanned_pages_have_no_text():
    scan = io.BytesIO()
    Image.new("RGB", (400, 560), "white").save(scan, "PDF")
    text = await pdf.read(scan.getvalue())
    assert pdf.is_scanned(text.pages[0])
    assert text.lessons == []


@pytest.mark.parametrize("data", [b"", b"hello", b"%PDF-1.7 rac", b"PK\x03\x04"])
async def test_broken_files_are_refused(data):
    with pytest.raises(pdf.PdfError) as caught:
        await pdf.read(data)
    assert caught.value.reason == "unreadable"


def test_outline_wins_and_lessons_run_to_the_next_one():
    toc = [["Chủ đề 1", 2], ["Bài 1. Ôn tập", 3], ["Bài 2. Phép nhân", 7], ["Bài 99", 900]]
    assert pdf.from_outline(toc, 10) == [
        {"title": "Bài 1. Ôn tập", "from": 3, "to": 6},
        {"title": "Bài 2. Phép nhân", "from": 7, "to": 10},
    ]
    assert pdf.from_outline([["Bìa", 1]], 10) == []


# ---------- Kiểm toán bản nháp ----------


def test_sample_lesson_passes():
    assert audit(lesson(), ORIGIN) == []


@pytest.mark.parametrize(
    ("changes", "rule"),
    [
        (((1, "example"), "Hình dài 7 cm, rộng 4 cm có chu vi là (7 + 4) × 2 = 23 (cm)."), "A4"),
        (((1, "quiz", 0, "correct"), "21"), "A5"),
        (((1, "quiz", 0, "wrong"), "20"), "A5"),
        (((1, "lie", "says"), "Mảnh vườn có chu vi (9 + 6) × 2 = 30!"), "A7"),
        (((1, "mistake", "right"), "(5 + 3) × 2 = 18"), "A21"),
        (((1, "mistake", "wrong"), "(5 + 3) × 2 = 16"), "A21"),
        (((1, "lie", "steps"), ["9 + 6 = 14", "(9 + 6) × 2 = 15"]), "A22"),
        (((1, "question"), "Vì sao (7 + 4) × 2 = 22 hả bạn nhỏ?"), "A17"),
        (((0, "builder", "right"), [1, 2]), "A19"),
        (((0, "builder", "frame"), "Chu vi là {1} độ dài"), "A19"),
        (((0, "secret_words"), ["bánh mì"]), "A20"),
    ],
)
def test_wrong_maths_is_blocked(changes, rule):
    (part, *path), value = changes
    assert rule in blocking(changed(part, *path, value=value))


def test_right_sum_of_the_wrong_thing_is_a_mistake_too():
    """Chu vi tam giác mà chỉ cộng hai cạnh: "3 + 4 = 7" tính đúng nhưng không phải chu vi."""
    d = changed(0, "mistake", "wrong", value="3 + 4 = 7")
    assert blocking(d) == set()
    assert "A12" in {f.rule for f in audit(d, ORIGIN)}


def test_topics_in_words_only_need_the_teacher_to_read():
    data = json.loads(SAMPLE_LESSON)
    part = data["parts"][0]
    part |= {"example": "Góc của quyển vở là góc vuông.", "builder": None}
    part["mistake"] = {"says": "Góc nào có cạnh dài thì lớn.", "try_it": "Bơ kéo dài cạnh. Ơ, sao góc vẫn thế?",
                       "right": "Góc không đổi", "wrong": "Góc to ra"}  # fmt: skip
    part["lie"] = {"says": "Kéo dài cạnh thì góc to ra!", "problem": "So sánh hai góc", "steps": ["Kéo dài cạnh", "Góc to ra"],
                   "wrong_step": 2}  # fmt: skip
    found = audit(LessonDraft.model_validate(data), ORIGIN)
    assert not [f for f in found if f.blocking]
    assert {f["part"] for f in report(found, ORIGIN.tag)} == {1}


def test_copying_the_book_is_flagged():
    d = lesson()
    found = [f for f in audit(d, ORIGIN, f"Trang 60\n{d.parts[1].rule}\nLuyện tập") if f.rule == "A23"]
    assert len(found) == 1
    assert not found[0].blocking


def test_tidy_drops_what_code_can_fix():
    d = changed(0, "secret_words", value=["TỔNG độ dài", "không có"])
    d.parts[0].builder.mistake = [1, 1]
    assert tidy(d, ORIGIN, last=False).parts[0].secret_words == ["tổng độ dài"]
    done = tidy(d, ORIGIN, last=True)
    assert done.parts[0].builder is None
    assert done.parts[1].builder is not None
    assert audit(done, ORIGIN) == []


# ---------- Vòng soạn ----------


class Script:
    """LLM trả lần lượt từng câu trong kịch bản."""

    def __init__(self, *replies) -> None:
        self.replies, self.asked = list(replies), []

    def model_for(self, component):
        return "mock-author"

    async def compose_json(self, *, user, images, **_):
        self.asked.append(user)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        text = reply if isinstance(reply, str) else json.dumps(reply.model_dump(), ensure_ascii=False)
        return LLMResult(text, LLMUsage("mock-author"))


async def write(llm, **kw):
    source = author.Source({3: "Chu vi hình chữ nhật. Liên hệ cô Hoa 0987654321"})
    return await author.write(llm, "s", source, ORIGIN, timeout_s=1, on_usage=lambda u: None, **kw)


async def test_the_ai_is_told_exactly_what_to_fix():
    llm = Script(changed(1, "example", value="(7 + 4) × 2 = 23"), lesson())
    done = await write(llm)
    assert done.passed
    assert len(llm.asked) == 2
    assert "(7 + 4) × 2 = 23" in llm.asked[1].split("Cần sửa:")[1]
    assert "0987654321" not in llm.asked[0]


async def test_gives_up_after_three_rounds_and_keeps_the_best():
    bad, worse = changed(1, "example", value="1 + 1 = 3"), changed(1, "example", value="1 + 1 = 3")
    worse.parts[2].example = "2 × 2 = 5"
    done = await write(Script(worse, bad, worse))
    assert not done.passed
    assert done.draft == bad


async def test_broken_json_then_network_error():
    assert (await write(Script("không phải json", "{}", "[]"))).draft is None
    with pytest.raises(LLMError):
        await write(Script(LLMError("error")))
    kept = await write(Script(changed(1, "example", value="1 + 1 = 3"), LLMError("error")))
    assert kept.draft is not None


def test_schema_uses_only_common_keywords():
    text = json.dumps(author.SCHEMA)
    assert not [k for k in ("minLength", "maxLength", "minItems", "maxItems", "minimum") if f'"{k}"' in text]
    assert "title" in author.SCHEMA["properties"]


# ---------- Cả luồng qua API ----------


@pytest_asyncio.fixture(loop_scope="session", scope="session")
async def publish(database, api, tmp_path_factory):
    engine = create_async_engine(database.owner_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    root = tmp_path_factory.mktemp("tai-len")

    async def run() -> int:
        count = await publish_once(sessions, Security(api.app.settings), root)
        api.app.content.refresh()
        return count

    run.root = root
    yield run
    await engine.dispose()


FIELDS = {"grade": "3", "textbook_series": "khac", "rights_confirmed": "true"}


async def send(api, who, data=None, status=201, **fields):
    files = {"file": ("Vở tự học.pdf", data if data is not None else SAMPLE.read_bytes(), "application/pdf")}
    r = await api.http.post("/documents", files=files, data=FIELDS | fields, headers=who)
    assert r.status_code == status, r.text
    return r.json()


async def make_draft(api, who, doc=None) -> dict:
    doc = doc or await send(api, who)
    body = {"page_from": 3, "page_to": 4}
    draft = await api.call("POST", f"/documents/{doc['document_id']}/drafts", body, who, 202)
    await api.app.drain()
    return await api.call("GET", f"/drafts/{draft['draft_id']}", None, who)


async def teacher(api) -> dict[str, str]:
    return await api.register("teacher", "Cô Hoa", teacher_invite_code="GIAOVIEN")


async def approve(api, who, d, status=200, parts=(1, 2, 3)):
    body = {"updated_at": d["updated_at"], "parts_checked": list(parts)}
    return await api.call("POST", f"/drafts/{d['draft_id']}/approve", body, who, status)


async def codes(api, who) -> set[str]:
    topics = (await api.call("GET", "/topics", None, who))["topics"]
    return {c["code"] for t in topics for c in t["concepts"]}


async def join(api, kid, who) -> None:
    body = {"name": "3A", "grade": 3, "textbook_series": "ket-noi-tri-thuc"}
    invite = (await api.call("POST", "/classes", body, who, 201))["invite_code"]
    await api.call("POST", "/classes/join", {"student_id": kid.student_id, "invite_code": invite}, kid.parent)


async def test_from_pdf_to_a_lesson_only_that_class_sees(api, publish):
    who, stranger, kid, other = await teacher(api), await teacher(api), await api.kid(), await api.kid()
    await join(api, kid, who)
    doc = await send(api, who)
    assert (doc["page_count"], len(doc["lessons"]), doc["scanned_pages"]) == (6, 2, [])
    d = await make_draft(api, who, doc)
    assert d["status"] == "pending_review"
    assert "trang 3–4" in d["source_label"]
    assert await publish() == 0  # chưa duyệt thì không có gì để phát hành

    assert (await approve(api, who, d, 400, parts=(1, 2)))["error"]["code"] == "PARTS_NOT_CHECKED"
    await approve(api, who, d)
    assert d["draft_id"] not in str(await codes(api, kid.headers))
    assert await publish() == 1
    code = (await api.call("GET", f"/drafts/{d['draft_id']}", None, who))["concept_code"]
    assert code in await codes(api, kid.headers)
    assert code in await codes(api, who)
    assert code in await codes(api, kid.parent)
    assert code not in await codes(api, other.headers)
    assert code not in await codes(api, stranger)
    assert (await other.start(code, status=404))["error"]["code"] == "NOT_FOUND"

    # bốn file YAML đọc lại được bằng đúng khuôn của thư viện chung
    folder = next(publish.root.glob(f"*{d['draft_id'][:8]}"))
    bundle = load_bundle(folder)
    assert bundle.topic.concepts[0].concept_id == code
    assert not bundle.is_draft
    assert not [f for f in audit_bundle(bundle) if f.blocking]
    assert "Vở tự học" in bundle.cards[0].source_ref

    # bé học được: Bơ đọc câu hỏi bằng tiếng dựng lúc cần, không mời tô hình
    s = await kid.start(code)
    assert s["concept"]["draws"] is False
    assert s["opening"]["widget_suggest"] is None
    for _ in range(4):
        t = await kid.turn("giúp mình với, mình không biết")
        assert t.done.get("ui_hint") != "suggest_widget"
        assert not [x for x in t.said if "phân số" in x or "tô" in x.split()]
    picked = await kid.turn(tiles={"ku_code": s["builders"][0]["ku_code"], "pick": {"o1": "t1", "o2": "t1"}})
    assert picked.said
    r = await api.http.get(f"{kid.path}/voice/{code}", headers=kid.headers)
    assert r.status_code == 204  # giọng giả lập không ra tiếng, nhưng máy chủ tìm được câu cần đọc
    assert (await api.http.get(f"{kid.path}/voice/khong-co", headers=kid.headers)).status_code == 404
    await kid.end("abandoned")


async def test_withdraw_edit_and_publish_again(api, publish):
    who, kid = await teacher(api), await api.kid()
    await join(api, kid, who)
    d = await make_draft(api, who)
    path = f"/drafts/{d['draft_id']}"
    await approve(api, who, d)
    await publish()
    await api.call("DELETE", path, None, who, 409)
    d = await api.call("POST", f"{path}/withdraw", None, who)
    r = await api.http.delete(path, headers=who)
    assert r.status_code == 409  # bài còn trong kho, xóa bản nháp lúc này thì không ai gỡ được nữa
    assert await publish() == 1
    assert not [c for c in await codes(api, kid.headers) if d["draft_id"][:8] in c]
    assert not list(publish.root.glob(f"*{d['draft_id'][:8]}"))

    d["draft"]["parts"][0]["trap"] = "Nhớ cộng đủ các cạnh."
    d = await api.call("PATCH", path, {"draft": d["draft"], "updated_at": d["updated_at"]}, who)
    assert d["status"] == "pending_review"
    await approve(api, who, d)
    assert await publish() == 1
    topic = next(t for t in (await api.call("GET", "/topics", None, who))["topics"] if t["from_teacher"])
    assert topic["content_version"] == "1.1.0"


async def test_editing_is_audited_and_stale_tabs_are_refused(api):
    who = await teacher(api)
    d = await make_draft(api, who)
    path, body = f"/drafts/{d['draft_id']}", json.loads(json.dumps(d["draft"]))
    body["parts"][1]["example"] = "(7 + 4) × 2 = 23"
    bad = await api.call("PATCH", path, {"draft": body, "updated_at": d["updated_at"]}, who)
    assert bad["status"] == "audit_failed"
    assert bad["findings"][0] | {"message": ""} == {"rule": "A4", "part": 2, "message": "", "blocking": True}
    assert (await approve(api, who, bad, 409))["error"]["code"] == "DRAFT_HAS_ERRORS"
    assert (await approve(api, who, d, 409))["error"]["code"] == "DRAFT_CHANGED"
    stale = {"draft": d["draft"], "updated_at": d["updated_at"]}
    assert (await api.call("PATCH", path, stale, who, 409))["error"]["code"] == "DRAFT_CHANGED"
    body["parts"][1]["rule"] = "a" * 400
    r = await api.call("PATCH", path, {"draft": body, "updated_at": bad["updated_at"]}, who, 400)
    assert r["error"]["details"]["fields"][0]["field"] == "parts.1.rule"
    assert (await api.http.get(f"{path}/yaml", headers=who)).status_code == 409


async def test_send_back_needs_a_reason_and_reaches_the_ai(api):
    who = await teacher(api)
    d = await make_draft(api, who)
    await api.call("POST", f"/drafts/{d['draft_id']}/redraft", {}, who, 400)
    await api.call("POST", f"/drafts/{d['draft_id']}/redraft", {"note": "Phần 2 dùng số nhỏ hơn"}, who, 202)
    await api.app.drain()
    assert "Phần 2 dùng số nhỏ hơn" in api.app.llm.calls[-1][1]
    again = await api.call("GET", f"/drafts/{d['draft_id']}", None, who)
    assert (again["status"], again["request_note"]) == ("pending_review", None)


async def test_yaml_download(api):
    who = await teacher(api)
    d = await make_draft(api, who)
    r = await api.http.get(f"/drafts/{d['draft_id']}/yaml", headers=who)
    names = zipfile.ZipFile(io.BytesIO(r.content)).namelist()
    assert sorted(n.split("/")[1] for n in names) == [
        "concepts.yaml", "knowledge_cards.yaml", "misconceptions.yaml", "quiz_items.yaml",
    ]  # fmt: skip


async def test_only_the_owner_gets_in(api):
    who, stranger, parent = await teacher(api), await teacher(api), await api.register()
    d = await make_draft(api, who)
    doc = d["document_id"]
    for path in (
        f"/documents/{doc}",
        f"/documents/{doc}/pages/1",
        f"/drafts/{d['draft_id']}",
        f"/drafts/{d['draft_id']}/yaml",
    ):
        assert (await api.http.get(path, headers=stranger)).status_code == 404
        assert (await api.http.get(path, headers=parent)).status_code == 403
        assert (await api.http.get(path, headers=who)).status_code == 200
    assert (await api.http.delete(f"/documents/{doc}", headers=stranger)).status_code == 404
    assert (await api.http.get(f"/documents/{doc}/pages/7", headers=who)).status_code == 404
    assert (await api.http.delete(f"/documents/{doc}", headers=who)).status_code == 204
    kept = await api.call("GET", "/documents", None, who)
    assert (kept["documents"], len(kept["drafts"])) == ([], 1)


async def test_bad_uploads(api):
    who = await teacher(api)
    assert (await send(api, who, b"xin chao", 422))["error"]["code"] == "PDF_UNREADABLE"
    assert (await send(api, who, status=400, rights_confirmed="false"))["error"]["code"] == "VALIDATION_ERROR"
    assert (await send(api, who, status=400, grade="9"))["error"]["code"] == "VALIDATION_ERROR"
    doc = await send(api, who)
    for pages in ({"page_from": 4, "page_to": 3}, {"page_from": 1, "page_to": 7}):
        await api.call("POST", f"/documents/{doc['document_id']}/drafts", pages, who, 400)


async def test_failed_drafts_can_be_retried(api, monkeypatch):
    async def fail(**_):
        raise LLMError("error", LLMUsage("mock-author", status="error"))

    who = await teacher(api)
    monkeypatch.setattr(api.app.llm, "compose_json", fail, raising=False)
    d = await make_draft(api, who)
    assert (d["status"], d["draft"]) == ("failed", None)
    monkeypatch.undo()
    await api.call("POST", f"/drafts/{d['draft_id']}/redraft", {}, who, 202)
    await api.app.drain()
    assert (await api.call("GET", f"/drafts/{d['draft_id']}", None, who))["status"] == "pending_review"


async def test_runtime_cannot_write_the_library(api, database):
    from sqlalchemy import text
    from sqlalchemy.exc import ProgrammingError

    async with api.app.sessionmaker() as db:
        with pytest.raises(ProgrammingError, match="permission denied"):
            await db.execute(text("UPDATE topics SET is_active = false"))


def test_uploaded_lessons_convert_to_the_library_format():
    bundle = to_bundle(lesson(), ORIGIN)
    assert bundle.topic.grade == 3
    assert {o.id for q in bundle.quiz_items for o in q.options if q.correct_option_id == o.id} == {"A", "B"}


def test_lessons_never_read_drafts():
    """§11.9.2: mã của buổi học không đụng tới tài liệu hay bản nháp, chỉ màn của giáo viên và tiến trình phát hành."""
    app = Path(__file__).parents[1] / "app"
    names = ("ContentDraft", "SourceDocument", "content_drafts", "source_documents")
    users = {str(f.relative_to(app)) for f in app.rglob("*.py") if any(n in f.read_text(encoding="utf-8") for n in names)}
    assert users <= {"services/documents.py", "authoring/publisher.py", "models/authoring.py", "models/__init__.py"}


def test_bo_has_something_to_say_outside_fractions():
    from content.schema import CONTENT_DIR

    from app.engine.stock_lines import cached_library

    stock = cached_library(CONTENT_DIR / "stock_lines.yaml")
    for category in stock.categories - {"stuck_draw", "ask_widget_meaning"}:  # hai loại này chỉ dùng khi có hình phân số
        for seed in range(12):
            text = stock.pick(category, seed, any_topic=True).text.lower()
            assert "phân số" not in text and "cái bánh" not in text, text
