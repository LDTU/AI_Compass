"""Bảng test chuẩn hóa bắt buộc ở §11.2.5, cộng các cách nói mà bản v2.2 bắt sai hoặc bỏ sót."""

import pytest

from app.engine.math_check import (
    Claim,
    RawFraction,
    Stance,
    child_is_right,
    claim_kind,
    extract_claims,
    match_detector,
    normalize,
    parse_vn_int,
    reading_of,
    verify,
)


def fractions(text: str) -> list[tuple[int, int]]:
    return [(f.num, f.den) for f in normalize(text)[1]]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("ba phần tư", [(3, 4)]),
        ("3 trên 4", [(3, 4)]),
        ("ba trên bốn", [(3, 4)]),
        ("một phần hai", [(1, 2)]),
        ("một nửa", [(1, 2)]),
        ("nửa cái bánh", [(1, 2)]),
        ("hai phần mười hai", [(2, 12)]),
        ("mười lăm phần mười sáu", [(15, 16)]),
        ("hai mươi mốt phần hai mươi tư", [(21, 24)]),
        ("chia làm 4 phần, tô 3 phần", [(3, 4)]),
        ("tô 3 phần trong 4 phần", [(3, 4)]),
        ("lấy ba phần tư cái bánh", [(3, 4)]),
        ("năm 2015", []),
        ("3/4/2015", []),
        ("ngày 3/4 con đi chơi", []),
        ("không biết", []),
        ("con không biết phần này", []),
        ("chia 3 phần một bạn lấy một miếng", []),
        ("một phần hai một phần ba", [(1, 2), (1, 3)]),
        ("Bơ ơi 1/3 với 1/2 nè", [(1, 3), (1, 2)]),
        # gõ không dấu
        ("ba phan tu", [(3, 4)]),
        ("mot nua", [(1, 2)]),
        ("muoi hai phan hai muoi", [(12, 20)]),
    ],
)
def test_normalize(text, expected):
    assert fractions(text) == expected


def test_normalized_text_is_readable():
    assert normalize("Ba phần tư lớn hơn một phần tư")[0] == "3/4 lớn hơn 1/4"


@pytest.mark.parametrize(
    ("words", "value"),
    [("mười hai", 12), ("hai mươi mốt", 21), ("hai mốt", 21), ("hai mươi tư", 24), ("một trăm", 100),
     ("mười", 10), ("ba mươi", 30), ("tư năm", None), ("phần", None)],
)  # fmt: skip
def test_parse_vn_int(words, value):
    assert parse_vn_int(words.split()) == value


def test_keeps_original_numerator_and_denominator():
    (raw,) = normalize("hai phần mười hai")[1]
    assert (raw.value.numerator, raw.value.denominator) == (1, 6)
    assert not raw.is_reduced


def test_zero_denominator_is_invalid_not_wrong():
    (claim,) = extract_claims("5/0 lớn hơn 1/2")
    assert verify(claim) == "invalid_input"
    assert child_is_right(claim) is None


def test_reduce_step_and_full():
    step = Claim("reduce_step", RawFraction(8, 12), right=RawFraction(4, 6))
    assert verify(step) is True
    assert verify(Claim("reduce_full", RawFraction(8, 12), right=RawFraction(4, 6))) is False
    assert verify(Claim("reduce_full", RawFraction(4, 6), right=RawFraction(2, 3))) is True


@pytest.mark.parametrize(
    ("text", "claim", "right"),
    [
        ("1/3 lớn hơn 1/2", "1/3 > 1/2", False),
        ("một phần ba bé hơn một phần hai", "1/3 < 1/2", True),
        ("1/3 thì bé hơn 1/2", "1/3 < 1/2", True),
        ("1/2 to hơn 1/3", "1/2 > 1/3", True),
        ("1/2 và 2/4 bằng nhau", "1/2 = 2/4", True),
        ("giữa 1/3 và 1/2 thì 1/2 lớn hơn", "1/2 > 1/3", True),
        ("8/12 rút gọn thành 4/6", "8/12 → 4/6", True),
        ("rút gọn 4/6 thành 2/3", "4/6 → 2/3", True),
        ("4/6 rút gọn được 2/3", "4/6 → 2/3", True),
        ("4/6 rút gọn thành 2/4", "4/6 → 2/4", False),
        ("nhân cả tử và mẫu của 1/2 với 2 được 2/4", "1/2 = 2/4", True),
        ("chia làm 4 phần, tô 3 phần là 3/4", "tô 3/4 = 3/4", True),
        ("chia làm 4 phần, tô 3 phần thì viết là 4/3", "tô 3/4 = 4/3", False),
        ("mot phan ba be hon mot phan hai", "1/3 < 1/2", True),
    ],
)
def test_claims(text, claim, right):
    (found,) = extract_claims(text)
    assert str(found) == claim
    assert found.stance is Stance.ASSERTED
    assert child_is_right(found) is right


@pytest.mark.parametrize(
    ("text", "stance", "right"),
    [
        ("Bơ sai rồi, 1/3 lớn hơn 1/2 là sai", Stance.DENIED, True),
        ("Bơ nói 1/3 lớn hơn 1/2 là không đúng", Stance.DENIED, True),
        ("1/3 không lớn hơn 1/2", Stance.DENIED, True),
        ("không phải 1/3 lớn hơn 1/2", Stance.DENIED, True),
        ("1/3 bé hơn 1/2 là sai", Stance.DENIED, False),
        ("Bơ bảo 1/3 lớn hơn 1/2", Stance.QUOTED, None),
        ("Bơ bảo 1/3 lớn hơn 1/2 là đúng rồi", Stance.ASSERTED, False),
        ("1/3 lớn hơn 1/2 hả Bơ?", Stance.QUESTION, None),
        ("1/3 lớn hơn 1/2 đúng không", Stance.QUESTION, None),
        ("tại sao 1/3 lớn hơn 1/2", Stance.QUESTION, None),
        ("nếu 1/3 lớn hơn 1/2 thì lạ lắm", Stance.HYPOTHETICAL, None),
        ("Bơ sai rồi 1/3 bé hơn 1/2", Stance.ASSERTED, True),
        ("không, 1/3 bé hơn 1/2 vì chia nhiều phần hơn", Stance.ASSERTED, True),
        ("1/3 lớn hơn 1/2 vì 3 lớn hơn 2", Stance.ASSERTED, False),
    ],
)
def test_stance(text, stance, right):
    (claim,) = extract_claims(text)
    assert claim.stance is stance
    assert child_is_right(claim) is right


def test_quote_then_correction_in_one_sentence():
    claims = extract_claims("Bơ nghĩ 1/3 lớn hơn 1/2 nhưng 1/3 bé hơn 1/2 chứ, vì chia 3 thì miếng nhỏ hơn")
    assert [(c.stance, child_is_right(c)) for c in claims] == [(Stance.QUOTED, None), (Stance.ASSERTED, True)]


@pytest.mark.parametrize(
    ("text", "detector"),
    [
        ("1/3 lớn hơn 1/2", "SAME_NUM_BIGGER_DEN_BIGGER"),
        ("2/8 lớn hơn 3/8", "SAME_DEN_SMALLER_NUM_BIGGER"),
        ("1/3 bằng 1/2", "SAME_NUM_CLAIM_EQUAL"),
        ("4/6 rút gọn thành 2/4", "REDUCE_BY_SUBTRACTION"),
        ("4/6 rút gọn thành 2/6", "REDUCE_ONLY_ONE_SIDE"),
        ("1/2 bằng 2/3", "EQUAL_BY_SAME_DIFFERENCE"),
        ("chia làm 4 phần, tô 3 phần là 4/3", "NUM_DEN_SWAP"),
    ],
)
def test_detectors(text, detector):
    (claim,) = extract_claims(text)
    assert match_detector(claim, detector)


def test_detector_ignores_true_claims():
    (claim,) = extract_claims("1/2 lớn hơn 1/3")
    assert not match_detector(claim, "SAME_NUM_BIGGER_DEN_BIGGER")


@pytest.mark.parametrize(
    ("text", "kind"),
    [("1/3 < 1/2", "compare_same_num"), ("3/8 > 2/8", "compare_same_den"), ("1/2 = 2/4", "equal"),
     ("2/3 > 1/4", "compare_other"), ("4/6 rút gọn được 2/3", "reduce"), ("2/3 là tối giản", "irreducible")],
)  # fmt: skip
def test_claim_kind(text, kind):
    (claim,) = extract_claims(text)
    assert claim_kind(claim) == kind


@pytest.mark.parametrize(
    "text",
    [
        "một phần ba không lớn hơn một phần hai",
        "một phần hai không bằng một phần ba",
        "một phần mười không lớn hơn một phần hai",
        "hai phần mười không bằng một phần hai",
    ],
)
def test_spoken_khong_is_a_denial_not_a_zero(text):
    (claim,) = extract_claims(text)
    assert claim.stance is Stance.DENIED
    assert child_is_right(claim) is True


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("chia cho ba một phần ba", [(1, 3)]),
        ("cắt thành 4 phần không đều nhau", []),
        ("hai mốt phần hai tư", [(21, 24)]),
    ],
)
def test_numbers_next_to_other_words(text, expected):
    assert fractions(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "1/4 cộng 1/4 bằng 2/4",
        "1/4 + 1/4 = 2/4",
        "2/4 = 1/4 + 1/4",
        "2 lần 1/4 bằng 2/4",
        "1 - 1/4 = 3/4",
        "1 1/2 = 3/2",
        "một và một phần hai bằng ba phần hai",
        "2 1/3 lớn hơn 1/2",
        "một nửa của 1/2 bằng 1/4",
        "1/4 nhân 2 bằng 2/4",
        "1/2 nhân 2 bằng 2/2",
    ],
)
def test_arithmetic_and_mixed_numbers_are_never_a_wrong_claim(text):
    assert all(child_is_right(c) is not False for c in extract_claims(text))


@pytest.mark.parametrize(
    ("text", "right"),
    [
        ("1/3 bé hơn 1/2, không phải lớn hơn", True),
        ("1/2 lớn hơn 1/3 chứ!", True),
        ("1/3 lớn hơn 1/2 là Bơ sai rồi", True),
        ("1/3 lớn hơn 1/2 hả, sai rồi", True),
        ("1/3 lớn hơn 1/2, Bơ sai rồi", True),
        ("1/3 bé hơn 1/2, Bơ sai rồi", True),
        ("1/3 bé hơn 1/2, sai rồi Bơ ơi", True),
        ("ai bảo 1/3 lớn hơn 1/2", True),
        ("mình không nghĩ 1/3 lớn hơn 1/2", True),
        ("1/3 lớn hơn 1/2 không phải đâu Bơ", True),
        ("Bơ nhớ là 1/2 lớn hơn 1/3 nha", True),
        ("Bơ nhớ là 1/3 lớn hơn 1/2 nha", False),
        ("nếu cùng tử số thì 1/2 lớn hơn 1/3", True),
        ("nếu cùng tử số thì 1/3 lớn hơn 1/2", False),
        ("nếu vậy thì 1/3 lớn hơn 1/2", None),
        ("1/3 lớn hơn 1/2 đúng không Bơ", None),
        ("1/3 lớn hơn 1/2 hả Bơ", None),
        ("không 1/3 bé hơn 1/2 mà", True),
        ("Bơ ơi 1/3 lớn hơn 1/2 đó", False),
    ],
)
def test_ways_children_correct_or_ask(text, right):
    (claim,) = extract_claims(text)
    assert child_is_right(claim) is right


def test_right_statement_then_rejecting_the_opposite():
    claims = extract_claims("1/2 lớn hơn 1/3, không phải 1/3 lớn hơn 1/2")
    assert [child_is_right(c) for c in claims] == [True, True]


@pytest.mark.parametrize(
    ("text", "target"),
    [("4/3", "4/3"), ("hình này là 3/4 đó Bơ", "3/4"), ("không phải 4/3 đâu", None), ("là 4/3 hả Bơ?", None),
     ("4/3 là sai", None), ("3/4 chứ không phải 4/3", None)],
)  # fmt: skip
def test_reading_of_a_shaded_shape(text, target):
    claim = reading_of((3, 4), text)
    assert (str(claim.target) if claim else None) == target
