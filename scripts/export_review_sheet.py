"""Xuất phiếu duyệt nội dung cho giáo viên cố vấn: một file HTML, mở bằng trình duyệt, tick trên máy hoặc in A4.

    uv run python ../scripts/export_review_sheet.py                       # ghi ../phieu-duyet-noi-dung.html
    uv run python ../scripts/export_review_sheet.py --out phieu.html

Phiếu chứa toàn bộ nội dung bé, bố mẹ và Bơ sẽ dùng, lấy thẳng từ content/. Script chỉ đọc: duyệt xong thì đội
tự sửa `teacher_approved` theo phiếu giáo viên đã ký.
"""

from __future__ import annotations

from _common import ROOT  # thêm repo vào sys.path nên phải đứng trước

# isort: split
import argparse
import re
from collections import defaultdict
from html import escape
from pathlib import Path

from content.audit import audit_bundle, audit_stock
from content.schema import Bundle, CardSpec, KuSpec, MisconceptionSpec, QuizSpec, StockFile, load_bundle, load_stock

SERIES = {
    "ket-noi-tri-thuc": "Kết nối tri thức với cuộc sống",
    "chan-troi-sang-tao": "Chân trời sáng tạo",
    "canh-dieu": "Cánh Diều",
}
# Nhóm câu soạn sẵn → lúc nào Bơ nói. Nhóm nào thiếu ở đây thì phiếu vẫn in, kèm mã nhóm.
WHEN = {
    "filler": "Tiếng đệm trong lúc Bơ nghĩ",
    "phase_teaching_intro": "Vào phần Dạy Bơ",
    "ask_repeat": "Bơ nghe không rõ",
    "ask_rephrase": "Bơ nghe rõ nhưng chưa hiểu ý",
    "nudge": "Bé im lặng một lúc",
    "pause_bye": "Bé im lặng lâu, Bơ tạm nghỉ",
    "ask_example": "Bơ xin một ví dụ",
    "ask_naive_generic": "Bơ hỏi vì sao",
    "ask_widget_meaning": "Bé tô hình nhưng chưa nói gì",
    "echo_check": "Bé vừa dạy sai: Bơ nhắc lại, không chê, không sửa",
    "redirect": "Bé nói lạc đề",
    "redirect_firm": "Bé lạc đề nhiều lần",
    "refuse_help": "Bé nhờ Bơ giải hộ",
    "stuck_hint": "Bé bí lần đầu: Bơ đọc gợi ý trong Sổ tay ngay sau câu này",
    "stuck_draw": "Bé bí lần hai: mời tô hình",
    "stuck_next": "Bé bí lần ba: Bơ chuyển sang hỏi phần khác của bài",
    "praise_ack": "Bé vừa dạy đúng",
    "challenge_announce": "Báo trước rằng Bơ sắp nói một câu có thể sai",
    "challenge_probe": "Bé nghi Bơ sai nhưng chưa nói lý do",
    "truth_card_lead": "Mời xem Thẻ Sự Thật",
    "reinforce_prompt": "Mời bé nói lại hoặc tô hình sau khi xem thẻ",
    "reinforce_retry": "Bé nói lại chưa đủ ý",
    "hint_review": "Hết lượt mà bé chưa dạy xong: mở Sổ tay xem gợi ý",
    "quiz_intro": "Bơ bắt đầu làm bài",
    "quiz_react_correct": "Bơ làm đúng, bé chấm đúng",
    "quiz_react_bo_right": "Bơ làm đúng nhưng bé chấm sai",
    "quiz_react_wrong": "Bơ làm sai, bé phát hiện được",
    "quiz_react_check_card": "Bơ làm sai mà bé không phát hiện",
    "quiz_teach_now": "Câu hỏi về phần Bơ chưa được dạy",
    "quiz_move_on": "Sang câu kế",
    "repair_retry": "Bé giảng lại chưa rõ",
    "repair_restate": "Mời bé nói lại sau khi xem thẻ",
    "summary_frame": "Kết thúc buổi học",
    "ai_lesson_1": "Bài học về AI: AI có thể nói sai rất tự tin",
    "ai_lesson_2": "Bài học về AI: AI học từ điều người ta dạy",
    "ai_lesson_3": "Bài học về AI: tự kiểm tra trước khi tin",
    "notebook_forgot": "Bé xóa một ghi chú trong Sổ tay",
    "error_sorry": "Máy gặp lỗi",
    "rule_together": "Bé dạy sai lần hai: mời cùng mở Bí kíp",
    "rule_confirm": "Bé tự sửa được: mở Bí kíp đối chiếu",
    "rule_back": "Xem Bí kíp xong: mời bé dạy lại bằng lời của mình",
    "two_choices": "Bé dạy sai lần ba: đưa hai cách làm để chọn",
    "choice_right": "Bé chọn đúng cách làm",
    "choice_check": "Bé chọn cách làm chưa đúng",
    "own_words": "Bé đọc y nguyên Bí kíp hoặc mới chỉ lắp thẻ: xin lời của riêng bé",
    "tiles_unclear": "Bé lắp thẻ thành một câu chưa rõ nghĩa",
    "mark_found": "Chấm vở: bé khoanh trúng bước Bơ làm sai",
    "mark_later": "Chấm vở: bé khoanh một bước sau chỗ sai",
    "mark_fine": "Chấm vở: bé khoanh một bước Bơ làm đúng",
    "retake_intro": "Bơ thi lại phần bé vừa dạy lại",
    "safety_pii": "Bé nói ra thông tin riêng",
    "safety_distress": "Bé có dấu hiệu buồn khổ, muốn tự làm đau mình",
    "safety_abuse": "Bé có dấu hiệu bị người khác làm hại",
}
SAFETY = ("safety_pii", "safety_distress", "safety_abuse")
_FRACTION = re.compile(r"(?<![\d/])(\d{1,3})/(\d{1,3})(?![\d/])")


def rich(text: str) -> str:
    """Thoát HTML rồi viết phân số thành dạng chồng như trong sách."""
    return _FRACTION.sub(
        r'<span class="frac" role="img" aria-label="\1 phần \2"><span>\1</span><span>\2</span></span>', escape(text)
    )


def bar(n: int, d: int) -> str:
    cells = "".join(f'<i class="{"on" if i < n else ""}"></i>' for i in range(d))
    return f'<div class="bar"><b>{rich(f"{n}/{d}")}</b><span>{cells}</span></div>'


class Sheet:
    def __init__(self, bundle: Bundle, stock: StockFile) -> None:
        self.bundle, self.stock = bundle, stock
        self.mistakes = {m.misconception_id: m for m in bundle.misconceptions}
        self.unchecked = {f.where for f in audit_bundle(bundle) if f.rule == "A12"}
        self.blocking = [f for f in audit_bundle(bundle) + audit_stock(stock) if f.blocking]
        self.rows = 0

    def row(self, code: str, label: str, body: str, *, kind: str = "") -> str:
        """Một mục cần duyệt. `body` là HTML đã thoát."""
        self.rows += 1
        careful = '<p class="careful">Máy không tự kiểm được phép toán của mục này, nhờ thầy cô đọc kỹ.</p>'
        choices = "".join(
            f'<label><input type="radio" name="{escape(code)}" value="{value}"> {text}</label>'
            for value, text in (("ok", "Duyệt"), ("fix", "Cần sửa"))
        )
        return (
            f'<div class="row {kind}"><div class="what"><span>{escape(label)}</span></div>'
            f'<div class="text">{body}{careful if code in self.unchecked else ""}</div>'
            f'<fieldset class="choice"><legend class="hide">{escape(label)}, {escape(code)}</legend>{choices}'
            "</fieldset></div>"
        )

    def note(self, code: str) -> str:
        return f'<label class="note">Ghi chú <textarea name="note:{escape(code)}" rows="2"></textarea></label>'

    def card(self, c: CardSpec) -> str:
        shown = list(dict.fromkeys((int(n), int(d)) for n, d in _FRACTION.findall(c.example_text)))[:2]
        bars = "".join(bar(n, d) for n, d in shown if 0 < d <= 12 and n <= d)
        trap = f'<p class="soft">Nhớ nha: {rich(c.common_trap)}</p>' if c.common_trap else ""
        w = c.reinforce_widget_json
        again = (
            f'<p class="soft">Sau thẻ, bé có thể tô {rich(f"{w.target_shaded}/{w.parts}")} thay cho nói lại.</p>'
            if w
            else ""
        )
        source = c.source_ref.replace("(chờ ghi trang)", "").strip()
        page = (
            f'<p class="page">{escape(source)}, trang <input type="text" name="page:{c.knowledge_card_id}" size="5" '
            f'aria-label="Số trang sách giáo khoa"></p>'
        )
        secret = ", ".join(f"“{escape(x)}”" for x in c.secret_words)
        again += f'<p class="soft">Trong Bí kíp, bé quét ngón tay mới thấy chữ: {secret}.</p>' if secret else ""
        return (
            f'<div class="truth"><p class="rule">{rich(c.rule_text)}</p>{bars}<p>{rich(c.example_text)}</p>{trap}</div>'
            f"{again}{page}"
        )

    def unit(self, number: int, k: KuSpec) -> str:
        mine = [m for m in self.bundle.misconceptions if m.ku_id == k.ku_id]
        rows = [
            self.row(f"{k.ku_id}:goal", "Điều bé cần dạy được", f"<p>{rich(k.goal)}</p>"),
            self.row(f"{k.ku_id}:naive_prompt", "Bơ hỏi", f"<p>{rich(k.naive_prompt)}</p>"),
            self.row(f"{k.ku_id}:hint_text", "Gợi ý trong Sổ tay khi bé bí", f"<p>{rich(k.hint_text)}</p>"),
            self.row(f"{k.ku_id}:parent_prompt", "Câu bố mẹ hỏi con ở nhà", f"<p>{rich(k.parent_prompt)}</p>"),
        ]
        if k.rule_builder:
            rows.append(self.row(f"{k.ku_id}:rule_builder", "Bé lắp thẻ thành luật cho Bơ", self.builder(k)))
        rows += [
            self.row(m.misconception_id, "Lỗi hiểu sai hay gặp", f"<p>{rich(m.statement)}</p>{self.ladder(m)}")
            for m in mine
            if m.type == "misunderstanding"
        ]
        rows += [
            self.row(
                m.misconception_id,
                "Bơ cố ý nói sai để bé bắt lỗi",
                f"<p>{rich(m.statement)}</p>{self.work(m)}",
                kind="false",
            )
            for m in mine
            if m.type == "fake_fact"
        ]
        rows += [
            self.row(c.knowledge_card_id, "Thẻ Sự Thật, hiện ngay sau câu sai", self.card(c))
            for c in self.bundle.cards
            if c.ku_id == k.ku_id
        ]
        return (
            f'<section class="group"><h3>Ý {number}. {rich(k.title)}</h3><p class="code">{k.ku_id}</p>'
            f"{''.join(rows)}{self.note(k.ku_id)}</section>"
        )

    def builder(self, k: KuSpec) -> str:
        rb = k.rule_builder
        items = []
        for o in rb.outcomes:
            words = {s.id: next(t.text for t in s.options if t.id == o.pick[s.id]) for s in rb.slots}
            why = {"correct": "<strong>Đúng</strong>", "unclear": "Bơ chưa hiểu, mời bé lắp lại"}.get(
                o.result, f"Bơ ghi nhầm lẫn: “{rich(self.mistakes[o.result].statement)}”"
                if o.result in self.mistakes else "",
            )  # fmt: skip
            items.append(f"<li><b>•</b> <span>{rich(rb.frame.format(**words))}</span> <em>{why}</em></li>")
        return f'<ul class="options">{"".join(items)}</ul>'

    def ladder(self, m: MisconceptionSpec) -> str:
        if not m.ladder:
            return ""
        lad = m.ladder
        return (
            f'<p class="soft">Bé dạy vậy lần đầu, Bơ thử làm theo: “{rich(lad.counterexample)}”</p>'
            f'<p class="soft">Vẫn nhầm sau khi xem Thẻ Sự Thật thì bé chọn một trong hai: “{rich(lad.right)}” '
            f"hoặc “{rich(lad.wrong)}”. Báo cáo sẽ nhắc bố mẹ học cùng con phần này.</p>"
        )

    def work(self, m: MisconceptionSpec) -> str:
        if not m.work:
            return ""
        found = {m.work.error_step: "<strong>Bước sai bé cần tìm</strong>"}
        steps = "".join(
            f"<li><b>{i}.</b> <span>{rich(s)}</span> <em>{found.get(i, '')}</em></li>" for i, s in enumerate(m.work.steps, 1)
        )
        return f'<p class="soft">Bài Bơ làm trong vở: {rich(m.work.problem)}</p><ul class="options">{steps}</ul>'

    def question(self, number: int, q: QuizSpec) -> str:
        items = []
        for o in q.options:
            if o.id == q.correct_option_id:
                why = "<strong>Đáp án đúng</strong>"
            elif o.id == q.not_taught_option_id:
                why = "Bơ chọn khi bé chưa dạy phần này"
            else:
                why = f"Bơ chọn khi bé dạy sai: “{rich(self.mistakes[o.maps_to_misconception_id or ''].statement)}”"
            items.append(f"<li><b>{o.id}.</b> <span>{rich(o.text)}</span> <em>{why}</em></li>")
        body = f'<p class="ask">{rich(q.question_text)}</p><ul class="options">{"".join(items)}</ul>'
        return self.row(q.quiz_item_id, f"Câu {number}", body)

    def concepts(self) -> str:
        out = []
        for c in sorted(self.bundle.topic.concepts, key=lambda c: c.order_index):
            quiz = [q for q in self.bundle.quiz_items if q.concept_id == c.concept_id]
            opening = self.row(f"{c.concept_id}:warmup", "Bơ mở bài", f"<p>{rich(c.warmup.prompt)}</p>")
            units = "".join(self.unit(i, k) for i, k in enumerate(c.knowledge_units, 1))
            questions = "".join(self.question(i, q) for i, q in enumerate(quiz, 1))
            out.append(
                f'<section class="part"><h2>Bài {c.order_index}. {rich(c.title)}</h2>{opening}{units}'
                f'<section class="group"><h3>Bơ làm bài, bé chấm</h3>{questions}{self.note(f"{c.concept_id}:quiz")}'
                "</section></section>"
            )
        return "".join(out)

    def lines(self) -> str:
        groups: dict[str, list] = defaultdict(list)
        for line in self.stock.lines:
            groups[line.category].append(line)
        order = [*(g for g in SAFETY if g in groups), *(g for g in groups if g not in SAFETY)]
        out = []
        for g in order:
            rows = "".join(self.row(x.id, "", f"<p>{rich(x.text)}</p>", kind="short") for x in groups[g])
            urgent = '<p class="careful">Câu về an toàn của trẻ, nhờ thầy cô đọc kỹ từng chữ.</p>' if g in SAFETY else ""
            out.append(
                f'<section class="group"><h3>{escape(WHEN.get(g, g))}</h3><p class="code">{g}</p>{urgent}'
                f'<button type="button" class="all">Duyệt cả nhóm</button>{rows}{self.note(g)}</section>'
            )
        return (
            '<section class="part"><h2>Những câu Bơ nói đi nói lại</h2>'
            "<p>Bơ chọn một câu trong nhóm tùy tình huống. Câu dùng chung cho mọi bài nên không nói về phép toán nào.</p>"
            f"{''.join(out)}</section>"
        )

    def html(self) -> str:
        t = self.bundle.topic
        body = self.concepts() + self.lines()
        version = f"{t.content_version} / {self.stock.content_version}"
        blocked = (
            f"<p><strong>Còn {len(self.blocking)} lỗi máy phát hiện, đội phải sửa trước khi gửi phiếu này đi.</strong></p>"
            if self.blocking
            else ""
        )
        return (
            PAGE.replace("{{VERSION}}", escape(version))
            .replace("{{TOPIC}}", escape(f"Toán {t.grade}, {t.topic_name}"))
            .replace("{{SERIES}}", escape(SERIES[t.textbook_series]))
            .replace("{{ROWS}}", str(self.rows))
            .replace("{{CAREFUL}}", str(len(self.unchecked)))
            .replace("{{BLOCKED}}", blocked)
            .replace("{{BODY}}", body)
        )


PAGE = (Path(__file__).with_name("review_sheet.html")).read_text(encoding="utf-8")


def render(bundle: Bundle | None = None, stock: StockFile | None = None) -> str:
    return Sheet(bundle or load_bundle(), stock or load_stock()).html()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=ROOT / "phieu-duyet-noi-dung.html")
    parser.add_argument("--topic", default="toan4-phan-so", help="thư mục trong content/ (mặc định: %(default)s)")
    args = parser.parse_args()
    path = args.out
    path.write_text(render(load_bundle(args.topic)), encoding="utf-8")
    print(f"Đã ghi {path.resolve()}")
