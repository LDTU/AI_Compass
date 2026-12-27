"""Bảng test chuẩn hóa bắt buộc ở §11.2.5, cộng các cách nói mà bản v2.2 bắt sai hoặc bỏ sót."""

import random
import re
import time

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
    same_topic,
    strip_accents,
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


@pytest.mark.parametrize(
    "text", ["3/0 bằng 5/8 - 2/0", "5/8 + 2/8 = 7/0", "5/8 - 1/2 = 4/0", "1/2 = 3/0", "5/0 - 2/0 = 3/0"]
)
def test_zero_denominator_elsewhere_is_never_blamed(text):
    assert {child_is_right(c) for c in extract_claims(text)} <= {None}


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
     ("6/8 = 3/8", "equal"), ("1/4 bằng 2/4", "equal"), ("2/3 = 2/9", "equal"),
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


def _read_out(text: str) -> str:
    """Như tiếng nói chuyển thành chữ: số đọc thành lời, không còn dấu câu."""
    words = {"1": "một", "2": "hai", "3": "ba", "4": "tư", "5": "năm", "10": "mười"}
    text = re.sub(r"(\d+)/(\d+)", lambda m: f"{words[m[1]]} phần {words[m[2]]}", text)
    return " ".join(re.sub(r"[^\w\s]", " ", text).split())


MEANINGS = [
    # Bác câu sai của Bơ, hoặc nói điều đúng rồi chê Bơ: thiếu dấu phẩy vẫn hiểu
    ("1/3 bé hơn 1/2, Bơ sai rồi vì chia ba thì miếng nhỏ hơn", True),
    ("1/3 lớn hơn 1/2, Bơ ơi sai rồi", True),
    ("1/3 lớn hơn 1/2. Bơ sai rồi!", True),
    ("1/3 lớn hơn 1/2, như vậy là sai", True),
    ("1/3 lớn hơn 1/2 cái bánh là sai", True),
    ("1/4 cộng 2/4 bằng 3/4, Bơ sai rồi", True),
    ("1/5 cộng 2/5 bằng 3/10, Bơ sai rồi", True),
    # Gõ tắt, giọng miền Nam
    ("1/3 lớn hơn 1/2 là hông đúng", True),
    ("1/3 lớn hơn 1/2 là ko đúng", True),
    ("1/3 ko lớn hơn 1/2", True),
    ("1/3 hong lớn hơn 1/2", True),
    ("1/5 cộng 2/5 ko bằng 3/10", True),
    ("1/3 không thể lớn hơn 1/2", True),
    # Phủ định đứng sau
    ("1/3 có lớn hơn 1/2 đâu", True),
    ("1/3 không lớn hơn 1/2 đâu Bơ", True),
    ("1/3 lớn hơn 1/2 hồi nào", True),
    ("1/3 lớn hơn 1/2 đâu có đúng", True),
    ("1/3 lớn hơn 1/2 có đúng đâu", True),
    ("1/3 đâu có lớn hơn 1/2", True),
    ("1/5 cộng 2/5 bằng 3/10 đâu", True),
    ("không phải 1/3 lớn hơn 1/2 đâu Bơ", True),
    ("không phải 1/2 lớn hơn 1/3 đâu", False),
    ("ai nói 1/3 lớn hơn 1/2 đâu", True),
    ("đừng có nói 1/3 lớn hơn 1/2", True),
    ("đâu có 1/3 lớn hơn 1/2", True),
    ("đâu có 1/2 lớn hơn 1/3 mà", True),  # nói liền "đâu có, 1/2 lớn hơn 1/3 mà"
    ("không phải 1/5 cộng 2/5 bằng 3/10 đâu", True),
    ("1/3 lớn hơn 1/2 sao được", True),
    ("làm sao mà 1/3 lớn hơn 1/2 được", True),
    ("1/3 lớn hơn 1/2 là không có đâu", True),
    ("không có 1/3 lớn hơn 1/2 đâu", True),
    ("1/3 lớn hơn 1/2 là bị sai", True),
    ("1/3 lớn hơn 1/2 cái đó sai", True),
    ("1/2 lớn hơn 1/3 cái này không đúng", False),
    # "đâu", "nhầm" mà không phải là bác
    ("1/2 lớn hơn 1/3 đâu có sai", True),
    ("1/2 lớn hơn 1/3 đâu phải nhỏ hơn", True),
    ("1/2 lớn hơn 1/3 nhầm sao được", True),
    ("1/2 lớn hơn 1/3 sai ở đâu", True),
    ("1/3 cái bánh ít hơn 1/2 cái bánh", True),
    # Miền Nam chê sai
    ("1/3 lớn hơn 1/2 là trật lất", True),
    ("1/3 lớn hơn 1/2 trật rồi", True),
    ("Bơ nói trật rồi, 1/3 nhỏ hơn 1/2", True),
    ("Bơ nói bậy rồi, 1/3 nhỏ hơn 1/2", True),
    ("làm gì có chuyện 1/3 lớn hơn 1/2", True),
    ("sao 1/3 lớn hơn 1/2 được", True),
    # Bé tự sửa lời mình
    ("1/3 lớn hơn 1/2, ý lộn, 1/3 nhỏ hơn 1/2", True),
    ("1/3 lớn hơn 1/2, à không, 1/3 bé hơn 1/2", True),
    ("con dạy nhầm rồi, 1/3 bé hơn 1/2 mới đúng", True),
    ("con nói nhầm rồi, 1/3 lớn hơn 1/2", False),
    # Bé kể điều nhầm của mình hay của người khác: không phải lời dạy
    ("hồi trước con tưởng 1/3 lớn hơn 1/2", None),
    ("hồi nãy con nói lộn là 1/3 lớn hơn 1/2", None),
    ("nhiều bạn hay nhầm 1/3 lớn hơn 1/2", None),
    ("bạn con nói 1/3 lớn hơn 1/2", None),
    ("con không chắc 1/3 lớn hơn 1/2", None),
    ("chưa chắc 1/3 lớn hơn 1/2", None),
    ("mình tưởng 1/2 lớn hơn 1/3 chứ", True),
    ("chắc là 1/3 lớn hơn 1/2", False),
    ("Bơ đừng nhìn số 3 lớn hơn mà nói 1/3 lớn hơn 1/2", None),
    ("2/4 bằng 1/2 mà 1/2 không rút gọn được nữa", True),
    # So hai tử số hoặc hai mẫu số thì không phải so hai phân số
    ("mẫu số của 1/3 lớn hơn mẫu số của 1/2", None),
    ("tử số của 2/3 nhỏ hơn 3/4", None),
    ("mẫu số của 1/3 lớn hơn nên 1/3 bé hơn 1/2", True),
    ("cùng tử số 1/3 lớn hơn 1/2", False),
    # "không phải … mà là …"
    ("1/5 cộng 2/5 không phải 3/10 mà là 3/5", True),
    ("1/5 cộng 2/5 không phải 3/5 mà là 3/10", False),
    # Bé hiểu sai thật
    ("1/3 lớn hơn 1/2", False),
    ("1/3 bé hơn 1/2 là sai", False),
    ("1/3 bé hơn 1/2 đâu có đúng", False),
    ("1/3 không bé hơn 1/2 đâu", False),
    ("1/3 lớn hơn 1/2, Bơ đúng rồi", False),
    ("1/3 lớn hơn 1/2 chứ sao", False),
    ("1/3 lớn hơn 1/2, sai đâu mà sai", False),
    ("sai rồi Bơ, 1/3 lớn hơn 1/2", False),
    ("1/2 cái bánh nhỏ hơn 1/3 cái bánh", False),
    # Câu hỏi
    ("1/3 lớn hơn 1/2 đúng ko", None),
    ("1/2 lớn hơn 1/3 là sai hả Bơ?", None),
    ("1/3 lớn hơn hay bé hơn 1/2", None),
    ("1/3 lớn hơn 1/2 hay bé hơn", None),
    ("1/2 hay 1/3 lớn hơn", None),
    # Hai vật khác cỡ, khác loại: không phải so sánh hai phân số
    ("1/2 cái bánh nhỏ bé hơn 1/3 cái bánh to", None),
    ("1/3 quả dưa lớn hơn 1/2 quả cam", None),
]  # fmt: skip


@pytest.mark.parametrize("form", [str, _read_out, strip_accents, lambda t: strip_accents(_read_out(t))],
                         ids=["gõ có dấu câu", "nói", "gõ không dấu", "nói, không dấu"])  # fmt: skip
@pytest.mark.parametrize(("text", "right"), MEANINGS)
def test_same_meaning_however_it_is_typed_or_heard(text, right, form):
    judged = {child_is_right(c) for c in extract_claims(form(text))} - {None}
    assert judged == ({right} if right is not None else set())


@pytest.mark.parametrize("form", [str, _read_out], ids=["gõ có dấu câu", "nói"])
@pytest.mark.parametrize(("text", "right"), MEANINGS)
def test_dropping_some_accents_never_flips_the_meaning(text, right, form):
    """Bé gõ thiếu dấu vài chữ: có thể chưa đọc được, nhưng không bao giờ thành kết luận ngược."""
    words, rng = form(text).split(), random.Random(0)
    for _ in range(40):
        typed = " ".join(strip_accents(w) if rng.random() < 0.5 else w for w in words)
        assert {child_is_right(c) for c in extract_claims(typed)} <= {right, None}, typed


def test_other_ways_to_reject_or_correct():
    assert [child_is_right(c) for c in extract_claims("1/3 làm sao lớn hơn 1/2 được")] == [True]
    assert child_is_right(extract_claims("1/2 lớn hơn 1/3, à không, 1/2 bé hơn 1/3")[-1]) is False
    assert [child_is_right(c) for c in extract_claims("1/3 lớn hơn 1/2? Sai rồi!")] == [True]
    # "không phải" là lời đáp hay phủ định cả câu thì không rõ: chỉ ghi nhận khi bé đúng
    assert [child_is_right(c) for c in extract_claims("không phải một phần hai mới lớn hơn một phần ba")] == [True]
    assert [child_is_right(c) for c in extract_claims("không phải một phần ba mới lớn hơn một phần hai")] == [None]


@pytest.mark.parametrize(
    ("text", "right"),
    [
        ("1/3 be hon 1/2 vì chia 3 nhỏ hơn", True),
        ("1/3 bé hon 1/2", True),
        ("mot phần ba nhỏ hơn một phan hai", True),
        ("1/2 lon hơn mot phần bon", True),
        ("3/4 lớn hơn 1 phần tu", True),
        ("1/3 lon hon 1/2 là khong đúng", True),
        ("1/3 lớn hơn 1/2 la sai", True),
        ("1/3 lớn hơn 1/2 khong dung dau Bơ", True),
        ("Bơ noi 1/3 lớn hơn 1/2", None),
        ("1/3 lớn hơn 1/2 dung khong Bơ", None),
        ("1/3 lon hon 1/2 đó Bơ", False),
        ("1/5 cong 2/5 bằng 3/5", True),
        ("1/5 cộng 2/5 bang 3/10", False),
        # Chữ không dấu nhưng vốn viết đúng như vậy
        ("mình tô mot phần sau đó tô tiếp, 1/2 bé hơn 1/3 là sai", True),
        ("bà lớn hơn 1/2 ba nhiều", None),
        ("bạn tí hon 1/2 con 1/3", None),
    ],
)
def test_a_few_missing_accents(text, right):
    judged = {child_is_right(c) for c in extract_claims(text)} - {None}
    assert judged == ({right} if right is not None else set())


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("bà phần tư", []), ("mot phần bốn", [(1, 4)]), ("ba phần tu", [(3, 4)]), ("ba phần từ", []), ("ba phần tử", []),
        ("một phần sau đó mình tô", []), ("khong biết một phần tam giác", []), ("con khong hiểu nua", []),
        ("3/4 khong rut gon duoc nua", [(3, 4)]), ("cho minh them 1/4 nua di", [(1, 4)]), ("nua cai banh", [(1, 2)]),
        ("nua lon hon 1/3", [(1, 2), (1, 3)]), ("ba phan nam tu bang nhau", [(3, 5)]), ("mot phan hai muoi tu", [(1, 24)]),
        ("mot nua cái bánh", [(1, 2)]), ("chia làm 4 phan, tô 3 phần", [(3, 4)]),
    ],
)  # fmt: skip
def test_only_sure_words_are_read_without_accents(text, expected):
    assert fractions(text) == expected


def test_right_statement_then_rejecting_the_opposite():
    claims = extract_claims("1/2 lớn hơn 1/3, không phải 1/3 lớn hơn 1/2")
    assert [child_is_right(c) for c in claims] == [True, True]


@pytest.mark.parametrize(
    ("text", "target"),
    [("4/3", "4/3"), ("hình này là 3/4 đó Bơ", "3/4"), ("không phải 4/3 đâu", None), ("là 4/3 hả Bơ?", None),
     ("4/3 là sai", None), ("4/3 đâu Bơ", None), ("3/4 chứ không phải 4/3", None)],
)  # fmt: skip
def test_reading_of_a_shaded_shape(text, target):
    claim = reading_of((3, 4), text)
    assert (str(claim.target) if claim else None) == target


@pytest.mark.parametrize(
    ("text", "expected", "kind"),
    [
        ("1/5 + 2/5 = 3/5", "1/5 + 2/5 = 3/5", "add_same_den"),
        ("một phần năm cộng hai phần năm bằng ba phần năm", "1/5 + 2/5 = 3/5", "add_same_den"),
        ("mot phan nam cong hai phan nam bang ba phan nam", "1/5 + 2/5 = 3/5", "add_same_den"),
        ("cộng 1/5 với 2/5 được 3/5", "1/5 + 2/5 = 3/5", "add_same_den"),
        ("tổng của 1/5 và 2/5 là 3/5", "1/5 + 2/5 = 3/5", "add_same_den"),
        ("1/5 với 2/5 cộng lại thì mình được 3/5", "1/5 + 2/5 = 3/5", "add_same_den"),
        ("3/5 = 1/5 + 2/5", "1/5 + 2/5 = 3/5", "add_same_den"),
        ("1/2 + 1/6 = 4/6", "1/2 + 1/6 = 4/6", "add_other"),
        ("lấy 5/8 trừ đi 2/8 thì còn 3/8", "5/8 − 2/8 = 3/8", "sub_same_den"),
        ("5/8 − 2/8 = 3/8", "5/8 − 2/8 = 3/8", "sub_same_den"),
        ("5/8 - 2/8 = 3/8", "5/8 − 2/8 = 3/8", "sub_same_den"),
        ("hiệu của 5/6 và 1/2 là 2/6", "5/6 − 1/2 = 2/6", "sub_other"),
    ],
)
def test_right_sums_and_differences(text, expected, kind):
    (claim,) = extract_claims(text)
    assert (str(claim), claim_kind(claim), child_is_right(claim)) == (expected, kind, True)


@pytest.mark.parametrize(
    ("text", "detector"),
    [
        ("1/5 + 2/5 = 3/10", "OP_ON_DENOMINATORS"),
        ("2/9 + 4/9 = 6/18 = 1/3", "OP_ON_DENOMINATORS"),
        ("1/4 cộng 1/8 bằng 2/12", "OP_ON_DENOMINATORS"),
        ("5/8 − 2/8 = 3/16", "OP_ON_DENOMINATORS"),
        ("5/8 - 2/8 = 3/0", "OP_ON_DENOMINATORS"),  # lấy luôn 8 trừ 8
        ("6/7 trừ 2/7 còn 4 trên 0", "OP_ON_DENOMINATORS"),
        ("5/6 trừ 1/2 bằng 4/4", "OP_ON_DENOMINATORS"),
        ("1/4 + 1/8 = 2/8", "OP_WITHOUT_COMMON_DEN"),
        ("4/5 trừ 3/10 còn 1/10", "OP_WITHOUT_COMMON_DEN"),
        ("3/6 lớn hơn 1/2", "EQUAL_CLAIM_ORDER"),
        ("1/5 + 2/5 = 4/5", None),
    ],
)
def test_wrong_sums_name_the_mistake(text, detector):
    claim = next(c for c in extract_claims(text) if child_is_right(c) is False)
    kinds = ("OP_ON_DENOMINATORS", "OP_WITHOUT_COMMON_DEN", "EQUAL_CLAIM_ORDER")
    assert [k for k in kinds if match_detector(claim, k)] == ([detector] if detector else [])


@pytest.mark.parametrize(
    ("text", "right"),
    [
        ("1/5 + 2/5 không bằng 3/10", True),
        ("Bơ nói 1/5 + 2/5 = 3/10 là sai", True),
        ("1/5 + 2/5 = 3/10, Bơ sai rồi", True),
        ("Bơ sai rồi, 1/5 + 2/5 = 3/5 vì giữ nguyên mẫu số", True),
        ("1/5 cộng 2/5 có bằng 3/10 không?", None),
        ("1/5 + 2/5 = 3/10 hả Bơ", None),
    ],
)
def test_denied_and_asked_sums(text, right):
    (claim,) = extract_claims(text)
    assert child_is_right(claim) is right


def test_each_step_of_a_long_sum_is_checked():
    text = "1/2 + 1/4 = 2/4 + 1/4 = 3/4"
    assert [(str(c), child_is_right(c)) for c in extract_claims(text)] == [
        ("1/2 + 1/4 = 3/4", True),
        ("2/4 + 1/4 = 3/4", True),
    ]
    # Quy đồng nhầm ở giữa mà kết quả vẫn đúng: bước giữa bị bắt
    claims = extract_claims("1/2 + 1/4 = 2/6 + 1/4 = 3/4")
    assert [child_is_right(c) for c in claims] == [True, False]


@pytest.mark.parametrize(
    "text",
    ["1/4 + 1/4 + 1/4 = 3/4", "1 + 1/4 + 2/4 = 7/4", "1/5 + 2/5 lớn hơn 2/5", "1/5 cộng 2/5 dễ lắm"],
)
def test_sums_the_code_cannot_read_are_left_alone(text):
    assert extract_claims(text) == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1/2 + 1/2 = 1", "1/2 + 1/2 = 1/1"),
        ("một phần hai cộng một phần hai bằng một vì hai nửa là cả cái", "1/2 + 1/2 = 1/1"),
        ("cong 1/4 voi 3/4 duoc 1 do Bo", "1/4 + 3/4 = 1/1"),
        ("1/2 + 1/4 = 1 là sai", None),
        ("1 - 1/4 = 3/4", "1/1 − 1/4 = 3/4"),
        ("Bơ ơi, một trừ một phần tư còn ba phần tư", "1/1 − 1/4 = 3/4"),
        ("mình lấy 1 trừ đi 1/4 thì còn 3/4 nha", "1/1 − 1/4 = 3/4"),
        # Số đếm, hoặc câu nói dở: để nguyên, không đoán
        ("1/2 cộng 1/2 bằng 1 cái bánh", None),
        ("1/4 + 1/4 = 1 phần mấy ta", None),
        ("1/4 cộng 1/4 bằng một", None),  # đang nói dở "bằng một phần hai"
        ("1/2 với 1/2 thì mình cộng 1 miếng thêm 1 miếng", None),
        ("bài 1 - 1/4 cộng 2/4 bằng 3/4", None),
        ("2 1 - 1/4 = 3/4", None),
        ("1 - 1/4 = 2/4", None),
        ("4/4 bằng 1", None),
        ("6/8 chia cả hai cho 2 được 3/4, 2 chia 2 bằng 1", "6/8 = 3/4"),
    ],
)
def test_the_whole_cake_in_a_sum(text, expected):
    """Số 1 chỉ được đọc trong phép cộng ra 1 hoặc phép "1 trừ …", và chỉ để ghi nhận bé đúng."""
    claims = extract_claims(text)
    assert [(str(c), child_is_right(c)) for c in claims] == ([(expected, True)] if expected else [])
    assert (1, 1) not in fractions(text)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1/2 quy đồng thành 3/6", [("1/2 = 3/6", True)]),
        ("quy đồng 1/2 được 3/6", [("1/2 = 3/6", True)]),
        ("quy đồng 1/2 thành 1/6", [("1/2 = 1/6", False)]),
        ("đổi 1/2 và 1/3 thành 3/6 và 2/6", [("1/2 = 3/6", True), ("1/3 = 2/6", True)]),
        ("1/2 và 1/6 quy đồng thành 3/6", []),  # không rõ 3/6 đổi từ phân số nào
        ("đổi 1/2 thành 1/3 đi", []),  # xin đổi ví dụ, không phải quy đồng
    ],
)
def test_changing_to_a_common_denominator(text, expected):
    assert [(str(c), child_is_right(c)) for c in extract_claims(text)] == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1/2 công 1/6 bằng 4/6", []),
        ("4/5 triệu 3/10 bằng 5/10", []),
        ("6/7 chỉ đi 2/7 bằng 4/7", []),
        ("1/2 nhé 1/6 bằng 4/6", ["1/6 = 4/6"]),
        ("1/3 bé hơn 1/2 vì 1/2 bằng 2/3 mà bạn", ["1/3 < 1/2", "1/2 = 2/3"]),
        ("1/2 ghép 2/4 bằng 1/2", ["2/4 = 1/2"]),
    ],
)
def test_a_misheard_sign_does_not_make_the_child_wrong(text, expected):
    """Nghe "cộng" thành "công": bé đúng, chỉ là chưa đọc được phép tính, nên không ghi là bé dạy sai."""
    assert [str(c) for c in extract_claims(text)] == expected


@pytest.mark.parametrize(
    ("bo", "kid", "answers"),
    [
        ("3/6 lớn hơn 1/2", "3/6 bằng 1/2 mà", True),
        ("2/3 bằng 2/9", "2/3 bằng 6/9 chứ", True),
        ("2/3 bằng 2/9", "2/3 lớn hơn 2/9", True),
        ("1/5 + 2/5 = 3/10", "1/5 cộng 2/5 bằng 3/5", True),
        ("1/4 + 1/8 = 2/8", "1/5 + 2/5 = 3/5", False),
        ("1/3 lớn hơn 1/2", "1/2 bằng 2/4", False),
        ("2/3 bằng 2/9", "1/2 bằng 2/4", False),
        ("6/8 bằng 3/8", "6/8 bằng 3/4", True),
        ("6/8 bằng 3/8", "5/8 lớn hơn 1/8", False),  # cùng mẫu số nhưng không nói gì về câu của Bơ
    ],
)
def test_the_child_answers_what_bo_said(bo, kid, answers):
    assert bool(same_topic(extract_claims(kid), extract_claims(bo))) is answers


@pytest.mark.parametrize("word", ["là", "thì được", "cộng lại", "có không", "quy đồng thành", "và với"])
def test_repeated_words_do_not_stall_the_reader(word):
    start = time.perf_counter()
    extract_claims(f"1/2 {f'{word} ' * 60}1/3 {f'{word} ' * 40}1/4")
    assert time.perf_counter() - start < 0.5


@pytest.mark.parametrize(
    "phrase",
    [
        "1/3 lớn hơn 1/2 đâu có",
        "1/2 cái bánh hay",
        "không phải Bơ sai rồi",
        "có lớn hơn hay bé hơn",
        "khong lon hơn 1/2 dau",
    ],
)
def test_a_long_repeated_sentence_is_read_quickly(phrase):
    text = f"1/3 {f'{phrase} ' * 50}"[:500]
    extract_claims(text)
    start = time.perf_counter()
    extract_claims(text)
    assert time.perf_counter() - start < 0.02
