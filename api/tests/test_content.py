import copy

import pytest
from content.audit import audit_bundle, audit_stock
from content.schema import STOCK_FILE, load_bundle, load_stock

from app.engine.stock_lines import load_library


def test_repository_content_has_no_blocking_findings():
    findings = audit_bundle(load_bundle()) + audit_stock(load_stock())
    assert [str(f) for f in findings if f.blocking] == []


def edit(path, value):
    b = copy.deepcopy(load_bundle())
    obj = b
    for key in path[:-1]:
        obj = obj[key] if isinstance(key, int) else getattr(obj, key)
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
