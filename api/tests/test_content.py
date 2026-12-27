import copy

import pytest
from content.audit import audit_bundle, audit_stock
from content.schema import STOCK_FILE, load_bundle, load_stock

from app.core.mock_llm import _judge
from app.engine.stock_lines import load_library


def test_repository_content_has_no_blocking_findings():
    findings = audit_bundle(load_bundle()) + audit_stock(load_stock())
    assert [str(f) for f in findings if f.blocking] == []


def edit(path, value):
    b = copy.deepcopy(load_bundle())
    obj = b
    for key in path[:-1]:
        obj = obj[key] if isinstance(key, int) else getattr(obj, key)
    if isinstance(path[-1], int):
        obj[path[-1]] = value
    else:
        setattr(obj, path[-1], value)
    return {f.rule for f in audit_bundle(b) if f.blocking}


def index(items, attr, code):
    return next(i for i, x in enumerate(items) if getattr(x, attr) == code)


def test_audit_catches_mistakes():
    b = load_bundle()
    q = index(b.quiz_items, "quiz_item_id", "q_ss_cung_tu_01")
    c = index(b.cards, "knowledge_card_id", "card_ss_cung_tu")
    m = index(b.misconceptions, "misconception_id", "misc_ss_mau_lon_hon_thi_lon_hon")
    assert "A5" in edit(["quiz_items", q, "correct_option_id"], "A")
    assert "A6" in edit(["quiz_items", q, "required_ku_ids"], ["ku_ss_cung_mau_quy_tac"])
    assert "A4" in edit(["cards", c, "example_text"], "1/3 > 1/2 vì 3 lớn hơn 2.")
    assert "A7" in edit(["misconceptions", m, "statement"], "Bơ nghĩ 1/3 bé hơn 1/2.")
    assert "A14" in edit(["misconceptions", m, "type"], "misunderstanding")
    assert "A17" in edit(["topic", "concepts", 1, "knowledge_units", 1, "hint_text"], "Nhớ là 1/3 bé hơn 1/2 nhé.")
    assert "A17" in edit(["topic", "concepts", 1, "knowledge_units", 1, "parent_prompt"], "Con thấy 1/3 bé hơn 1/2 chưa?")


def test_audit_checks_every_way_to_build_a_rule_and_every_step_of_bo():
    b = load_bundle()
    lesson = index(b.topic.concepts, "concept_id", "phep-cong-phan-so")
    outcomes = ["topic", "concepts", lesson, "knowledge_units", 0, "rule_builder", "outcomes"]
    assert "A19" in edit([*outcomes, 0, "check"], "1/5 + 2/5 = 3/10")  # cách lắp đúng mà phép tính sai
    assert "A19" in edit([*outcomes, 1, "result"], "misc_cong_khac_mau_ca_mau")  # lỗi của phần khác
    assert "A19" in edit([*outcomes, 1, "check"], "1/5 + 2/5 = 3/5")
    assert "A19" in edit([*outcomes, 2, "result"], "correct")  # hai cách cùng đúng
    assert "A19" in edit([*outcomes, 3, "pick"], {"tu": "giu", "mau": "cong"})  # thiếu một cách lắp
    card = index(b.cards, "knowledge_card_id", "card_cong_cung_mau")
    assert "A20" in edit(["cards", card, "secret_words"], ["nhân chéo"])
    wrong = index(b.misconceptions, "misconception_id", "misc_cong_ca_mau")
    assert "A21" in edit(["misconceptions", wrong, "ladder", "right"], "1/2 + 1/2 = 2/4")
    assert "A21" in edit(["misconceptions", wrong, "ladder", "counterexample"], "Bơ thử nha: 1/2 + 1/2 = 2/2.")
    fake = index(b.misconceptions, "misconception_id", "misc_cong_ff_ca_mau")
    work = ["misconceptions", fake, "work"]
    assert "A22" in edit([*work, "error_step"], 4)
    assert "A22" in edit([*work, "steps", 0], "Tử số: 1 + 2 = 4")
    assert "A22" in edit([*work, "steps", 2], "Vậy 1/5 + 2/5 = 3/5")
    assert "A22" in edit([*work, "steps", 0], "Bơ đoán 1/5 + 2/5 = 3/10")  # đã sai trước error_step


def test_stock_covers_every_category_the_engine_uses():
    import re
    from pathlib import Path

    lib = load_library(STOCK_FILE)
    source = Path("app/engine/turn_engine.py").read_text(encoding="utf-8")
    used = set(re.findall(r'_stock\(\s*"([a-z0-9_]+)"', source)) | set(re.findall(r'category="([a-z_]+)"', source))
    assert used and used <= lib.categories


def test_stock_rotation():
    lib = load_library(STOCK_FILE)
    a = lib.pick("nudge", 1)
    assert lib.pick("nudge", 1, avoid={a.id}).id != a.id
    with pytest.raises(KeyError):
        lib.pick("khong_co", 1)


@pytest.mark.parametrize(
    ("title", "say", "status"),
    [
        ("Ý nghĩa của tử số và mẫu số", "mẫu số là tổng số phần bằng nhau, tử số là số phần được lấy", "taught_correct"),
        ("Ý nghĩa của tử số và mẫu số", "tử số là số phần được lấy, mẫu số là tổng số phần bằng nhau", "taught_correct"),
        ("Ý nghĩa của tử số và mẫu số", "mẫu số là số phần được tô", "taught_wrong"),
        ("Phải chia thành các phần bằng nhau", "không phải cắt miếng to miếng nhỏ, phải cắt bằng nhau", "taught_correct"),
        ("Phải chia thành các phần bằng nhau", "không chia đều cũng được", "taught_wrong"),
        ("Phải chia thành các phần bằng nhau", "chia đều hay không đều cũng được", "taught_wrong"),
        ("So sánh hai phân số cùng mẫu số", "cùng mẫu số thì tử số lớn hơn thì lớn hơn, tử số bé hơn thì bé hơn",
         "taught_correct"),
        ("So sánh hai phân số cùng mẫu số", "cùng mẫu số thì tử số bé hơn thì lớn hơn", "taught_wrong"),
        ("So sánh hai phân số cùng tử số", "Cùng tử số thì mẫu số lớn hơn thì phân số lớn hơn.", "taught_wrong"),
        ("So sánh hai phân số cùng tử số", "cùng tử số thì mẫu số bé hơn thì phân số lớn hơn", "taught_correct"),
        ("Rút gọn được một phân số", "rút gọn không phải là trừ, mà là chia cả hai số", "taught_correct"),
        ("Rút gọn được một phân số", "rút gọn là trừ cả hai số đi 2", "taught_wrong"),
        ("Nhân cả tử số và mẫu số với cùng một số", "không được chỉ nhân tử số, phải nhân cả tử và mẫu", "taught_correct"),
    ],
)  # fmt: skip
def test_mock_llm_judges_textbook_sentences(title, say, status):
    ctx = {"ku": [{"k": "K1", "title": title}], "mc": [{"m": "M1", "k": "K1"}]}
    assert [k["st"] for k in _judge(ctx, {"t": 1, "say": say})["ku"]] == [status]


def test_review_sheet_covers_all_content():
    """Giáo viên chỉ thấy phiếu, nên câu nào trẻ hay bố mẹ sẽ đọc cũng phải có trong đó."""
    import sys

    sys.path.append("../scripts")
    from export_review_sheet import WHEN, render, rich

    b, stock, page = load_bundle(), load_stock(), render()
    texts = [t for c in b.topic.concepts for t in (c.title, c.warmup.prompt)]
    texts += [
        t for c in b.topic.concepts for k in c.knowledge_units
        for t in (k.title, k.goal, k.naive_prompt, k.hint_text, k.parent_prompt)
    ]  # fmt: skip
    builders = [k.rule_builder for c in b.topic.concepts for k in c.knowledge_units if k.rule_builder]
    texts += [
        r.frame.format(**{s.id: next(o.text for o in s.options if o.id == x.pick[s.id]) for s in r.slots})
        for r in builders for x in r.outcomes
    ]  # fmt: skip
    texts += [m.statement for m in b.misconceptions]
    texts += [t for m in b.misconceptions if m.ladder for t in m.ladder.model_dump().values()]
    texts += [t for m in b.misconceptions if m.work for t in (m.work.problem, *m.work.steps)]
    texts += [t for c in b.cards for t in (c.rule_text, c.example_text, c.common_trap or "")]
    texts += [t for q in b.quiz_items for t in (q.question_text, *(o.text for o in q.options))]
    texts += [line.text for line in stock.lines]
    assert [t for t in texts if rich(t) not in page] == []
    assert "{{" not in page
    assert {line.category for line in stock.lines} <= set(WHEN)
    names = [f'name="{x}"' for x in (*(c.knowledge_card_id for c in b.cards), *(line.id for line in stock.lines))]
    assert all(page.count(n) == 2 for n in names)  # mỗi mục đúng một cặp Duyệt / Cần sửa
