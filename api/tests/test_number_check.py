"""Kiểm phép tính ngoài phân số (§11.2.5)."""

import pytest

from app.engine.math_check import Stance, child_is_right, extract_claims, verify
from app.engine.number_check import statements


@pytest.mark.parametrize(
    "text",
    [
        "25 × 4 = 100", "12 345 + 5 = 12 350", "12.345 + 5 = 12.350", "Ví dụ: 5 + 3 = 8.", "(5 + 3) × 2 = 16 (cm)",
        "(5 + 3) × 2 = 16 cm", "5 cm × 3 cm = 15 cm²", "Diện tích là 5 × 3 = 15 (cm2)", "3 m 5 cm = 305 cm", "1 giờ 30 phút = 90 phút",
        "2 tấn 5 tạ = 2500 kg", "1 giờ là 60 phút", "4,5 > 4,45", "17 : 5 = 3 dư 2", "17 : 5 = 3 (dư 2)", "25% = 0,25",
        "3/4 = 0,75", "hai mươi lăm nhân bốn bằng một trăm", "một nghìn hai trăm linh năm lớn hơn chín trăm chín mươi",
        "ba phẩy năm cộng một phẩy năm bằng năm", "1 m² = 100 dm²", "1 thế kỉ = 100 năm", "8 : 2 × 4 = 16", "(vì 5 > 3)", "3x4=12",
        "1 hm² = 10 000 m²", "lấy 25 nhân 4 được 100", "2 000 000 > 999 999", "kết quả của 25 × 4 là 100",
    ],
)  # fmt: skip
def test_true_statements(text):
    assert [s.truth for s in statements(text)] == [True]


@pytest.mark.parametrize(
    "text",
    [
        "25 × 4 = 90", "(5 + 3) × 2 = 13 (cm)", "5 cm × 3 cm = 15 cm", "3 m 5 cm = 35 cm", "4,45 > 4,5", "17 : 5 = 2 dư 7",
        "17 : 5 = 3 dư 1", "1 giờ là 100 phút", "bảy nhân tám bằng năm mươi tư", "Bơ nghĩ 15 lớn hơn 51", "1 m² = 10 dm²",
        "2 + 3 × 4 = 20", "2,5 + 1,5 = 3,10",
    ],
)  # fmt: skip
def test_false_statements(text):
    assert [s.truth for s in statements(text)] == [False]


@pytest.mark.parametrize(
    "text",
    [
        "chữ số hàng chục của số 45 là 4", "chữ số hàng chục của 45 bằng 4", "Trung bình cộng của 4 và 6 bằng 5", "25% của 80 = 20",
        "Trung bình cộng của 4 và 6 = 5", "12 chia hết cho 3", "chiều dài × 2 = 10", "3 m = 300",
        "hai cạnh bằng nhau", "3 kg = 3 m", "x + 3 = 8", "25 × 4 = ?", "5 : 0 = 0", "hai trăm ba lớn hơn hai", "Hình vuông cạnh 5 cm là 20 cm",
        "1 năm = 365 ngày", "9 5 = 14", "",
    ],
)  # fmt: skip
def test_unsure_statements_are_left_to_people(text):
    assert statements(text) == []


def test_every_link_of_a_chain_is_judged():
    assert [s.truth for s in statements("25 × 4 = 100 = 10 × 11")] == [True, False]
    assert [s.truth for s in statements("5 cộng 3 bằng 8 nhân 2 bằng 16")] == [True]  # nói liền hai bước, bước đầu bỏ qua


def test_stance_decides_whether_the_child_is_right():
    def right(text):
        return [child_is_right(c) for c in extract_claims(text)]

    assert right("7 × 8 = 54 là sai") == [True]
    assert right("7 nhân 8 không bằng 54") == [True]
    assert right("7 × 8 = 56") == [True]
    assert right("Bơ ơi 7 × 8 = 54") == [False]
    assert extract_claims("7 × 8 = 56 hả Bơ?")[0].stance is Stance.QUESTION


def test_fractions_keep_their_own_reader():
    kinds = {c.kind for c in extract_claims("Bơ thấy 3 lớn hơn 2, nên Bơ nghĩ 1/3 lớn hơn 1/2.")}
    assert kinds == {"compare"}


def test_a_length_in_the_question_is_not_the_left_side():
    assert not statements("Chu vi tam giác có các cạnh 4 cm, 5 cm, 8 cm là 17 cm")
    assert [s.truth for s in statements("1 m là 100 cm")] == [True]


@pytest.mark.parametrize(
    ("text", "truth"),
    [
        ("Tách số 3507: 3507 = 3000 + 500 + 7", True),
        ("Tách số 3507: 3507 = 3000 + 50 + 7", False),
        ("Đổi 3 m: 3 m = 300 cm", True),
        ("Bài 2: 14 : 4 = 3 (dư 2)", True),
        ("72: 8 = 9", True),  # dấu chia viết dính số vẫn là dấu chia
        ("72: 8 = 8", False),
        ("Đổi 7 m = 700 cm", True),
        ("Đổi 7 m = 70 cm", False),
    ],
)
def test_a_colon_after_a_label_is_not_a_division(text, truth):
    assert [verify(c) for c in extract_claims(text)] == [truth]


@pytest.mark.parametrize(
    ("text", "truth"), [("60 km/giờ = 1 km/phút", True), ("5 m/giây = 300 m/phút", True), ("60 km/giờ = 6 km/phút", False)]
)
def test_speed_units(text, truth):
    assert [verify(c) for c in extract_claims(text)] == [truth]


@pytest.mark.parametrize("text", ["Một yến nặng hơn một ki-lô-gam bao nhiêu lần?", "Hãy tính 4 x (2 + 3) bằng hai cách."])
def test_questions_and_ways_are_not_claims(text):
    assert extract_claims(text) == []
