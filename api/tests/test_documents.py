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

from app.authoring import author, pdf, review
from app.authoring.draft import ASK_AGAIN, LessonDraft, Origin, audit, report, tidy, to_bundle
from app.authoring.publisher import publish_once
from app.authoring.shape import lettered, unlettered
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


@pytest.mark.parametrize(
    ("part", "changes", "expected"),
    [
        # Bơ nói đúng mất rồi: 15 × 2 = 30 đúng là chu vi
        (1, {"says": "Mảnh vườn có chu vi 30 m!", "steps": ["9 + 6 = 15", "15 × 2 = 30 (m)"]}, "ra đúng kết quả"),
        (1, {"says": "Mảnh vườn có chu vi 18 m!", "steps": ["9 + 6 = 15", "Chu vi là 15 m"]}, "không ra kết quả"),
        (1, {"right": "(9 + 6) × 2 = 32 (m)"}, "tính sai"),
        # Khác kết quả, hoặc cùng số nhưng sai đơn vị: đúng là câu sai
        (1, {"says": "Mảnh vườn có chu vi 15 m!", "steps": ["9 + 6 = 15", "Chu vi là 15 m"]}, None),
        (1, {"says": "Chu vi là 30 m²!", "steps": ["(9 + 6) × 2 = 30", "Chu vi là 30 m²"]}, None),
    ],
)
def test_what_bo_says_must_really_be_wrong(part, changes, expected):
    data = json.loads(SAMPLE_LESSON)
    data["parts"][part]["lie"] |= changes
    found = [f.message for f in audit(LessonDraft.model_validate(data), ORIGIN) if f.rule == "A24"]
    assert (expected is None) == (not found)
    assert expected is None or expected in found[0]


def test_right_and_wrong_must_be_the_same_exercise():
    d = changed(1, "mistake", "wrong", value="7 + 4 = 12")
    d.parts[1].mistake.right = "(5 + 3) × 2 = 16"
    assert "cùng một bài" in " ".join(f.message for f in audit(d, ORIGIN) if f.rule == "A24")


def test_a_true_sum_that_answers_the_wrong_question_is_allowed():
    """ "9 + 6 = 15" tính đúng nhưng không phải chu vi: có lời giải đúng thì code biết đó là câu sai."""
    d = changed(1, "lie", "says", value="Chu vi mảnh vườn là 9 + 6 = 15 (m)!")
    d.parts[1].lie.steps = ["Bơ cộng hai cạnh", "9 + 6 = 15 (m)"]
    assert "A7" not in blocking(d)
    d.parts[1].lie.right = None  # bản soạn trước khi có trường này: giữ luật cũ
    assert "A7" in blocking(d)


def test_parts_that_ignore_the_chosen_pages_are_flagged():
    page = (
        "Chu vi hình chữ nhật là tổng độ dài các cạnh. Muốn tính chu vi ta lấy chiều dài cộng chiều rộng rồi nhân với 2. "
        * 3
    )
    off = "Tàu ngầm lặn xuống biển sâu gặp bạch tuộc khổng lồ đang ngủ say trong hang đá tối om và lạnh giá. " * 3
    flagged = lambda text: [f.blocking for f in audit(lesson(), ORIGIN, text) if f.rule == "A25"]  # noqa: E731
    assert flagged(page) == []
    assert flagged(off) == [False] * 3
    assert flagged("") == flagged("Trang chụp") == []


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


def as_ai(d: LessonDraft, kind="lesson", about="Chu vi") -> dict:
    """Bài viết theo khuôn AI trả về."""
    data = author.as_reply(d)
    data["parts"] = [p | {"page": 3} for p in data["parts"]]
    return {"about": about, "kind": kind, "lesson": data}


def test_the_ai_writes_keys_in_the_order_we_think():
    """Nhà cung cấp xếp khóa theo bảng chữ cái: câu hỏi vẫn phải viết trước lời giải, lời giải trước đáp án."""
    for schema in (author.SCHEMA, review.SCHEMA):
        for name, node in schema["$defs"].items():
            assert sorted(node["properties"]) == list(node["properties"]), name
    question = author.SCHEMA["$defs"]["_Question"]["properties"]
    assert [k[2:] for k in question] == ["text", "solve", "correct", "wrong"]
    data = as_ai(lesson())
    sent = lettered(data, author.SCHEMA)
    assert list(sent) == ["a_about", "b_kind", "c_lesson"]
    assert unlettered(sent) == data


def test_the_example_in_the_prompt_fits_the_shape():
    prompt = (Path(author.__file__).parents[1] / "prompts" / "author_v1.txt").read_text(encoding="utf-8")
    block = prompt[prompt.index('{"a_page"') :]
    part = unlettered(json.loads(block[: block.index("\n\n")]))
    assert (
        lettered(part, author.SCHEMA, {"$ref": "#/$defs/_Part"}).keys()
        == author.SCHEMA["$defs"]["_Part"]["properties"].keys()
    )
    taught = lesson()
    stored = author._stored(
        author._Lesson.model_validate({"title": "Đổi mét", "opening": "Bơ đo dây.", "parts": [part] * 3})
    )
    found = audit(taught.model_copy(update={"parts": stored.parts[:1] + taught.parts[1:]}), ORIGIN)
    assert not [f for f in found if f.blocking or f.rule in ASK_AGAIN]


@pytest.mark.parametrize(
    ("changes", "blocks"),
    [
        ({"text": "Ba số 8, 9, 10. Trung bình cộng là số nào?", "solve": "(8 + 9 + 10) : 3 = 9", "correct": "4", "wrong": "9"}, True),
        ({"text": "Ba số 8, 9, 10. Trung bình cộng là số nào?", "solve": "(8 + 9 + 10) : 3 = 8", "correct": "8", "wrong": "9"}, True),
        ({"text": "Chu vi là bao nhiêu? (9 + 6) × 2 = ?", "solve": None, "correct": "50", "wrong": "15"}, True),
        ({"text": "Ba số 8, 9, 10. Trung bình cộng là số nào?", "solve": "(8 + 9 + 10) : 3 = 9", "correct": "9", "wrong": "27"}, False),
        ({"text": "17 : 5 = ? (dư ?)", "solve": "17 : 5 = 3 dư 2", "correct": "3 dư 2", "wrong": "2 dư 7"}, False),
    ],
)  # fmt: skip
def test_answer_keys_are_checked_against_the_worked_solution(changes, blocks):
    data = json.loads(SAMPLE_LESSON)
    data["parts"][1]["quiz"][0] = changes
    found = audit(LessonDraft.model_validate(data), ORIGIN)
    assert bool([f for f in found if f.blocking]) == blocks
    assert blocks or found == []  # có lời giải tính đúng thì khỏi nhờ giáo viên đọc lại câu này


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
        text = reply if isinstance(reply, str) else json.dumps(as_ai(reply), ensure_ascii=False)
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
    assert done.draft.parts[1].example == "1 + 1 = 3"
    assert "2 × 2 = 5" not in done.draft.model_dump_json()


async def test_broken_json_then_network_error():
    assert (await write(Script("không phải json", "{}", "[]"))).draft is None
    with pytest.raises(LLMError):
        await write(Script(LLMError("error")))
    kept = await write(Script(changed(1, "example", value="1 + 1 = 3"), LLMError("error")))
    assert kept.draft is not None


def test_schema_uses_only_common_keywords():
    text = json.dumps(author.SCHEMA)
    assert not [k for k in ("minLength", "maxLength", "minItems", "maxItems", "minimum") if f'"{k}"' in text]
    for name, node in author.SCHEMA["$defs"].items():
        assert node["required"] == list(node["properties"]), name  # khuôn chặt: không trường nào được bỏ trống ngầm


@pytest.mark.parametrize(
    ("says", "right", "steps"),
    [
        ("2 tấn bằng 200 kg.", "2 × 1000 = 2000 (kg)", ["Đổi 2 tấn", "2 × 100 = 200 (kg)."]),
        ("1/2 + 1/3 = 2/5.", "1/2 + 1/3 = 5/6", ["Cộng tử: 1 + 1 = 2", "Cộng mẫu: 2 + 3 = 5", "Kết quả là 2/5"]),
        ("Bơ điền 52 < 49 nhé.", "52 > 49", ["So hàng đơn vị: 2 < 9", "Vậy 52 < 49"]),
        ("Bơ đọc số 67 là bảy mươi sáu.", "Số 67 đọc là sáu mươi bảy", ["Xem số 67", "Đọc 7 trước, được bảy mươi sáu"]),
    ],
)
def test_real_mistakes_are_not_reported_as_broken(says, right, steps):
    """Bốn câu sai AI thật đã viết đúng ý, từng bị máy kiểm báo nhầm."""
    d = lesson()
    d.parts[1].lie = d.parts[1].lie.model_copy(
        update={"problem": "Bài của Bơ", "says": says, "right": right, "steps": steps, "wrong_step": len(steps) - 1}
    )
    found = audit(d, ORIGIN)
    assert [f for f in found if f.where.endswith("_2_bo") and f.rule != "A12"] == []


async def test_a_game_with_a_spare_tile_or_a_broken_frame_does_not_sink_the_lesson():
    data = as_ai(lesson())
    i, part = next((i, p) for i, p in enumerate(data["lesson"]["parts"]) if p["builder"])
    part["builder"] |= {"tile_2": {"right": "thừa", "wrong": "dư"}, "frame": part["builder"]["frame"].replace("{2}", "đó")}
    done = await write(Script(*[json.dumps(data)] * 3))
    assert done.draft.parts[i].builder is None or len(done.draft.parts[i].builder.slots) == 1

    part["builder"]["frame"] = "Khung không có chỗ trống"
    done = await write(Script(*[json.dumps(data)] * 3))
    assert done.passed and done.draft.parts[i].builder is None


async def test_ai_tiles_become_stored_tiles_in_mixed_order():
    done = await write(Script(lesson()))
    kept, picks = done.draft.parts, []
    assert [p.page for p in kept] == [3, 3, 3]
    for new, old in zip(kept, lesson().parts, strict=True):
        assert (new.builder is None) == (old.builder is None)
        if new.builder:
            right, was = (
                [slot[n - 1] for slot, n in zip(b.slots, b.right, strict=True)] for b in (new.builder, old.builder)
            )
            assert right == was
            assert all(r != m for r, m in zip(new.builder.right, new.builder.mistake, strict=True))
            picks += new.builder.right
    assert len(set(picks)) == 2  # thẻ đúng không nằm mãi một chỗ


async def test_pages_that_are_not_primary_maths_are_refused():
    llm = Script(json.dumps({"about": "Truyện về bạn thỏ, gọi 0987654321", "kind": "not_math", "lesson": None}))
    done = await write(llm)
    assert (done.draft, done.refusal, done.passed, len(llm.asked)) == (None, "not_math", False, 1)
    assert "truyện" in done.about.lower() and "0987654321" not in done.about


async def test_a_lesson_in_use_is_not_thrown_away_by_a_refusal():
    refusal = json.dumps({"about": "x", "kind": "no_lesson", "lesson": None})
    done = await write(Script(refusal, refusal, refusal), previous=lesson(), note="ngắn hơn")
    assert (done.refusal, done.draft) == (None, lesson())


async def test_small_format_slips_do_not_cost_the_lesson():
    """Câu dài quá, bước sai đánh số từ 0, trò Lắp thẻ hỏng: gỡ chỗ đó, giữ cả bài, và nhờ AI viết lại."""
    broken = as_ai(lesson())
    long = "Bơ cộng hai cạnh. " * 20
    broken["lesson"]["parts"][0]["lie"]["problem"] = long
    broken["lesson"]["parts"][1]["lie"]["wrong_step"] = 0
    broken["lesson"]["parts"][2]["builder"] = {"frame": "Lấy {1}", "slots": [], "right_sum": None, "mistake_sum": None}
    llm = Script(json.dumps(broken), lesson())
    done = await write(llm)
    assert done.passed
    asked = llm.asked[1].split("Cần sửa:")[1]
    assert "lie.problem dài quá 120 ký tự" in asked and "wrong_step" in asked and "Lắp thẻ" in asked
    only = await write(Script(json.dumps(broken), LLMError("error")))
    assert only.draft.parts[0].lie.problem.endswith("cạnh.") and len(only.draft.parts[0].lie.problem) <= 120


async def test_format_errors_are_explained_in_vietnamese():
    short = as_ai(lesson())
    del short["lesson"]["parts"][2]
    llm = Script(json.dumps(short), lesson())
    assert (await write(llm)).passed
    assert "cần ít nhất 3 mục, đang có 2" in llm.asked[1].split("Cần sửa:")[1]


async def test_doubts_are_sent_back_only_once():
    """Chỗ chỉ nghi ngờ thì nhờ sửa một lần rồi để giáo viên xem, không hỏi mãi."""
    doubtful = changed(1, "lie", "says", value="Chu vi mảnh vườn là 30 m!")
    doubtful.parts[1].lie.steps = ["9 + 6 = 15", "15 × 2 = 30 (m)"]
    llm = Script(doubtful, doubtful)
    done = await write(llm)
    assert len(llm.asked) == 2
    assert done.passed and "A24" in {f.rule for f in done.findings}


# ---------- Lượt AI đọc soát ----------


def checks(**wrong) -> str:
    fine = {"check": "đúng", "ok": True, "note": None}
    part = {k: fine for k in ("rule", "example", "words", "source")} | {"quiz": [fine, fine, fine | {"ok": False}]}
    part["mistake"] = {"check": "", "right_is_right": True, "wrong_is_wrong": True, "note": "Sai: đếm thiếu cạnh"}
    part["lie"] = {"answer": "18 cm", "right_is_right": True, "bo_says": "12", "same": True, "note": "Bơ nói sai"}
    data = {"parts": [{"part": 1} | part | wrong, {"part": 9} | part | {"rule": fine | {"ok": False}}]}
    return json.dumps(lettered(data, review.SCHEMA))


async def look(reply, draft=None):
    source, used = author.Source({3: "Chu vi"}), []
    notes = await review.review(Script(reply), "s", source, ORIGIN, draft or lesson(), timeout_s=1, on_usage=used.append)
    return notes, used


async def test_reviewer_notes_only_real_doubts():
    # Câu cố ý sai không phải là lỗi, 12 với 18 thì code biết là khác nhau; câu hỏi thứ ba và phần 9 không có thật
    assert (await look(checks()))[0] == []
    bad = {"check": "1/4 + 2/9 = 17/36", "ok": False, "note": "Đáp án phải là 17/36"}
    lie = {"answer": "12", "right_is_right": True, "bo_says": "12", "same": True, "note": None}
    notes, _ = await look(checks(quiz=[{"check": "", "ok": True, "note": None}, bad], lie=lie))
    assert notes == [
        {"part": 1, "field": "lie", "message": "Câu Bơ nói có thể lại đúng. AI soát tính ra: 12"},
        {"part": 1, "field": "quiz.2", "message": "Đáp án phải là 17/36"},
    ]


@pytest.mark.parametrize(
    "reply", ["không phải json", LLMError("error", LLMUsage("mock-author", status="error")), TimeoutError()]
)
async def test_a_failed_review_says_so(reply):
    notes, used = await look(reply)
    assert notes is None
    assert len(used) == 1


def test_notes_of_edited_parts_are_dropped():
    kept = [{"part": 1, "field": "rule", "message": "a"}, {"part": 2, "field": "rule", "message": "b"}]
    assert review.keep_unchanged(lesson(), changed(1, "rule", value="Khác"), kept) == kept[:1]
    assert review.keep_unchanged(lesson(), lesson(), None) is None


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
    return await api.register("teacher", "Cô Hoa")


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
    asked = dict(api.app.llm.calls[-2:])
    assert "Phần 2 dùng số nhỏ hơn" in asked["content_authoring"]
    assert "content_review" in asked
    again = await api.call("GET", f"/drafts/{d['draft_id']}", None, who)
    assert (again["status"], again["request_note"]) == ("pending_review", None)


def replies(monkeypatch, api, **by_component):
    async def compose(*, component, **_):
        reply = by_component[component]
        if isinstance(reply, Exception):
            raise reply
        return LLMResult(reply, LLMUsage(f"that-{component}", tokens_in=1000, tokens_out=100))

    monkeypatch.setattr(api.app.llm, "compose_json", compose, raising=False)


async def test_review_notes_are_shown_but_never_block(api, monkeypatch):
    who = await teacher(api)
    bad = {"check": "thử 0", "ok": False, "note": "Quy tắc thiếu điều kiện cùng đơn vị đo"}
    replies(monkeypatch, api, content_authoring=json.dumps(as_ai(lesson())), content_review=checks(rule=bad))
    d = await make_draft(api, who)
    assert d["review"] == [{"part": 1, "field": "rule", "message": "Quy tắc thiếu điều kiện cùng đơn vị đo"}]
    assert (d["status"], [f for f in d["findings"] if f["blocking"]]) == ("pending_review", [])
    body = json.loads(json.dumps(d["draft"]))
    body["parts"][0]["rule"] = "Chu vi là tổng độ dài các cạnh, cùng đơn vị đo."
    body["parts"][0]["secret_words"] = ["tổng độ dài"]
    d = await api.call("PATCH", f"/drafts/{d['draft_id']}", {"draft": body, "updated_at": d["updated_at"]}, who)
    assert d["review"] == []
    assert (await approve(api, who, d))["status"] == "approved"


async def test_a_failed_review_keeps_the_lesson(api, monkeypatch):
    who = await teacher(api)
    replies(monkeypatch, api, content_authoring=json.dumps(as_ai(lesson())), content_review=TimeoutError())
    d = await make_draft(api, who)
    assert (d["status"], d["review"]) == ("pending_review", None)


async def test_refused_pages_say_why_and_can_be_argued(api, monkeypatch):
    who = await teacher(api)
    refusal = json.dumps({"about": "Truyện Thỏ và Rùa", "kind": "not_math", "lesson": None})
    replies(monkeypatch, api, content_authoring=refusal)
    d = await make_draft(api, who)
    assert (d["status"], d["draft"]) == ("refused", None)
    assert d["refusal"] == {"code": "not_math", "note": "Truyện Thỏ và Rùa"}
    await approve(api, who, d, 409)
    monkeypatch.undo()
    path = f"/drafts/{d['draft_id']}"
    await api.call("POST", f"{path}/redraft", {}, who, 400)
    await api.call("POST", f"{path}/redraft", {"note": "Cuối trang dạy chu vi"}, who, 202)
    await api.app.drain()
    again = await api.call("GET", path, None, who)
    assert (again["status"], again["refusal"]) == ("pending_review", None)


async def test_mock_ai_is_announced(api, monkeypatch):
    who = await teacher(api)
    d = await make_draft(api, who)
    assert d["mock"] is True
    assert (await api.call("GET", "/documents", None, who))["ai_mock"] is True
    assert (await api.call("GET", f"/documents/{d['document_id']}", None, who))["ai_mock"] is True
    monkeypatch.setattr(api.app.llm, "model_for", lambda component: "that-model", raising=False)
    assert (await api.call("GET", "/documents", None, who))["ai_mock"] is False
    assert (await make_draft(api, who))["mock"] is False


async def test_teachers_report_problems_and_the_team_lists_them(api, database, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[2] / "scripts"))
    import lesson_reports

    who, stranger = await teacher(api), await teacher(api)
    d = await make_draft(api, who)
    path = f"/drafts/{d['draft_id']}/reports"
    report_ = {"part": 2, "kind": "wrong_math", "note": "Em Nguyễn Văn An gọi 0987654321: quy tắc sai"}
    await api.call("POST", path, report_, stranger, 404)
    await api.call("POST", path, report_ | {"kind": "khác"}, who, 400)
    await api.call("POST", path, report_ | {"part": 4}, who, 400)
    assert await api.call("POST", path, report_, who, 201) == {"received": True}
    await api.call("DELETE", f"/drafts/{d['draft_id']}", None, who, 204)  # bản nháp mất thì lời báo vẫn đủ để sửa
    engine = create_async_engine(database.owner_url)
    try:
        async with AsyncSession(engine) as db, db.begin():
            (row,) = [r for r in await lesson_reports.pending(db) if r["snapshot_json"]["text"] == d["draft"]["parts"][1]]
            assert "0987654321" not in row["note"] and "quy tắc sai" in row["note"]
            text = lesson_reports.show([row])
            assert "Sai Toán: 1" in text and d["draft"]["parts"][1]["rule"] in text and "mock-" in text
            assert await lesson_reports.resolve(db, [str(row["id"])[:8]]) == 1
            assert row["id"] not in {r["id"] for r in await lesson_reports.pending(db)}
    finally:
        await engine.dispose()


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
    names = ("ContentDraft", "SourceDocument", "DraftReport", "content_drafts", "source_documents", "draft_reports")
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


# ---------- Phông cũ, lời nhắc gom lại, chặn nhầm ----------

TCVN3 = "Bµi 38. Chu vi h×nh ch÷ nhËt. Muèn tÝnh chu vi h×nh ch÷ nhËt ta lÊy chiÒu dµi céng víi chiÒu réng råi nh©n víi 2."
VNI = "Baøi 38. Chu vi hình chöõ nhaät. Muoán tính chu vi hình chöõ nhaät ta laáy chieàu daøi coäng vôùi chieàu roäng."


@pytest.mark.parametrize(
    ("text", "garbled"),
    [
        (TCVN3, True),
        (VNI, True),
        ("Bài 38. Chu vi hình chữ nhật. Muốn tính chu vi hình chữ nhật ta lấy chiều dài cộng với chiều rộng.", False),
        ("Diện tích: 5 × 3 = 15 (m²); 20 : 4 = 5; «Vở bài tập» ½ quả cam, ¼ giờ, 25°C, 7 · 8 ± 1", False),
        ("6 × 7 = 42   8 × 9 = 72   ² ³ ½ ¼ ¾ ° ± · × ÷", False),
        ("The perimeter of a rectangle is twice the sum of its length and width.", False),
        ("", False),
    ],
)
def test_old_fonts_are_noticed(text, garbled):
    assert pdf.is_garbled(pdf.clean(text)) is garbled


async def test_pages_in_old_fonts_are_read_as_pictures(monkeypatch):
    async def worker(*_):
        return json.dumps(
            {"pages": [TCVN3, "Bài 39. Diện tích hình chữ nhật bằng chiều dài nhân chiều rộng, cùng đơn vị."], "toc": []}
        )

    monkeypatch.setattr(pdf, "_run", worker)
    text = await pdf.read(b"%PDF-1.4")
    assert text.pages[0] == ""
    assert [pdf.is_scanned(p) for p in text.pages] == [True, False]


def test_unread_places_become_one_line_per_part():
    data = json.loads(SAMPLE_LESSON)
    part = data["parts"][0]
    part |= {"example": "Góc của quyển vở là góc vuông.", "builder": None}
    part["mistake"] = {"says": "Góc nào có cạnh dài thì lớn.", "try_it": "Bơ kéo dài cạnh. Ơ, sao góc vẫn thế?",
                       "right": "Góc không đổi", "wrong": "Góc to ra"}  # fmt: skip
    part["lie"] = {"says": "Kéo dài cạnh thì góc to ra!", "problem": "So sánh hai góc", "right": None,
                   "steps": ["Kéo dài cạnh", "Góc to ra"], "wrong_step": 2}  # fmt: skip
    found = audit(LessonDraft.model_validate(data), ORIGIN)
    assert len([f for f in found if f.rule == "A12"]) > 1
    lines = [f for f in report(found, ORIGIN.tag) if f["rule"] == "A12"]
    assert [(f["part"], f["message"]) for f in lines] == [
        (1, "Máy không tự kiểm được đúng sai ở: chỗ dễ nhầm và câu Bơ nói sai.")
    ]


def test_comparing_two_numbers_is_not_an_answer_key():
    d = lesson()
    question = d.parts[0].quiz[0]
    question.text, question.solve = "Số nào lớn hơn: 65 hay 56?", "6 chục lớn hơn 5 chục nên 65 > 56."
    question.correct, question.wrong = "65", "56"
    assert "A24" not in blocking(d)
    question.solve = "60 + 5 = 65"
    question.correct, question.wrong = "56", "65"
    assert "A24" in blocking(d)


def test_the_same_false_comparison_said_backwards_matches_the_work():
    d = lesson()
    lie = d.parts[0].lie
    lie.says, lie.right = "0,7 nhỏ hơn 0,70 vì 0,70 có thêm số 0!", "0,7 = 0,70"
    lie.steps, lie.wrong_step = ["0,70 có hai chữ số sau dấu phẩy", "Vậy 0,70 > 0,7."], 2
    assert "A22" not in blocking(d)


def test_filling_in_the_digits_after_the_comma():
    d = lesson()
    question = d.parts[0].quiz[0]
    question.text, question.solve = "Điền số: 4,7 = 4,…", "Thêm 0 vào bên phải: 4,7 = 4,70"
    question.correct, question.wrong = "70", "07"
    assert not [f for f in audit(d, ORIGIN) if f.rule == "A24"]


def test_only_the_question_asked_at_home_may_repeat_the_card():
    data = json.loads(SAMPLE_LESSON)
    data["parts"][1]["at_home"] = "Con kiểm tra giúp bố mẹ: (7 + 4) × 2 = 22 nghĩa là gì?"
    found = [f for f in audit(LessonDraft.model_validate(data), ORIGIN) if f.rule == "A17"]
    assert [f.blocking for f in found] == [False]
    data["parts"][1]["question"] = "Vì sao (7 + 4) × 2 = 22 hả bạn nhỏ?"
    assert "A17" in blocking(LessonDraft.model_validate(data))
