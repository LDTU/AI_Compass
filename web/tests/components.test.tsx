import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi as mock } from "vitest";
import { Bars, FractionBar } from "@/components/learn/FractionBar";
import { QuizSheet } from "@/components/learn/QuizPanel";
import { ReportView } from "@/components/parent/ReportView";
import { Button, fractionsIn, MathText } from "@/components/ui/ui";
import { sampleReport } from "@/copy/sample-report";
import type { QuizItemData } from "@/lib/schemas";

afterEach(cleanup);

describe("MathText", () => {
  it("vẽ phân số chồng và đọc được bằng trình đọc màn hình", () => {
    const { container } = render(<MathText>1/3 bé hơn 1/2.</MathText>);
    expect(container.textContent).toContain("1 phần 3");
    expect(container.textContent).toContain("bé hơn");
  });
  it("trong bong bóng thoại giữ một dòng", () => {
    const { container } = render(<MathText inline>Bơ nghĩ 1/3 lớn hơn 1/2.</MathText>);
    expect(container.textContent).toBe("Bơ nghĩ 1/3 lớn hơn 1/2.");
  });
  it("dấu câu sau phân số dính liền với nó, không rơi xuống đầu dòng", () => {
    const { container } = render(<MathText>So sánh 3/8 và 2/8: cách viết nào đúng?</MathText>);
    expect([...container.querySelectorAll(".whitespace-nowrap")].map((e) => e.textContent!.slice(-1))).toEqual(["8", ":"]);
    expect(container.textContent).toMatch(/: cách viết nào đúng\?$/);
  });
  it("chỉ vẽ thanh cho phân số hợp lệ, không trùng", () => {
    expect(fractionsIn("1/3 < 1/2 vì 1/3, 5/4 và 7/20")).toEqual([[1, 3], [1, 2]]);
  });
});

it("thanh phân số gửi đúng số phần đã tô, kể cả khi bớt phần", async () => {
  const user = userEvent.setup();
  const send = mock.fn();
  render(<FractionBar parts={4} onSend={send} />);
  for (const i of [1, 3, 4]) await user.click(screen.getByRole("button", { name: new RegExp(`^Phần ${i},`) }));
  await user.click(screen.getByRole("button", { name: "Bớt một phần" }));
  await user.click(screen.getByRole("button", { name: "Cho Bơ xem hình" }));
  expect(send).toHaveBeenCalledWith({ parts: 3, shaded: 2 });
});

it("cắt đôi mỗi miếng: phần đã tô vẫn là phần đã tô", async () => {
  const send = mock.fn();
  render(<FractionBar parts={3} onSend={send} />);
  await userEvent.click(screen.getByRole("button", { name: "Phần 2, chưa tô" }));
  const cut = screen.getByRole("button", { name: "Cắt đôi mỗi miếng" });
  await userEvent.click(cut);
  expect(screen.getAllByRole("button", { name: /đã tô$/ }).map((b) => b.getAttribute("aria-label"))).toEqual(["Phần 3, đã tô", "Phần 4, đã tô"]);
  await userEvent.click(cut);
  expect(cut).toHaveProperty("disabled", true); // 12 phần là hết cỡ
  await userEvent.click(screen.getByRole("button", { name: "Cho Bơ xem hình" }));
  expect(send).toHaveBeenCalledWith({ parts: 12, shaded: 4 });
});

it("gióng mép phần tô khi so hai độ dài, nhiều hơn thì thôi cho đỡ rối", () => {
  const ends = (list: [number, number][]) => [...render(<Bars list={list} />).container.querySelectorAll<HTMLElement>("[aria-hidden] > .border-dashed")].map((e) => Math.round(parseFloat(e.style.left)));
  expect(ends([[1, 3], [1, 2]])).toEqual([33, 50]);
  expect(ends([[1, 2], [2, 4]])).toEqual([50]); // bằng nhau thì một đường là đủ
  expect(ends([[1, 4], [2, 4], [3, 4]])).toEqual([]);
  expect(ends([[3, 4]])).toEqual([]);
});

it("nút đang gửi: bấm thêm hay nhấn Enter đều không gửi lần hai, và không mất focus", async () => {
  const user = userEvent.setup();
  const [press, submit] = [mock.fn(), mock.fn((e: { preventDefault: () => void }) => e.preventDefault())];
  render(<form onSubmit={submit}><input aria-label="tên" /><Button type="submit" isBusy onPress={press}>Lưu</Button></form>);
  screen.getByRole("button", { name: "Lưu" }).focus();
  await user.keyboard("{Enter}");
  expect(document.activeElement?.textContent).toBe("Lưu");
  await user.type(screen.getByLabelText("tên"), "a{Enter}");
  expect(press).not.toHaveBeenCalled();
  expect(submit).not.toHaveBeenCalled();
});

describe("báo cáo", () => {
  const read = (change: Partial<typeof sampleReport>, when?: string) => render(<ReportView content={{ ...sampleReport, ...change }} disclaimer="" when={when} />).container.textContent!;
  const mix = { title: "Nêu được ví dụ so sánh đúng", heard: null, truth: null };

  it("nêu điều Bơ nghe con dạy, điều đúng, và phần con đã sửa", () => {
    const said = read({});
    for (const text of [sampleReport.mix_ups![0]!.heard!, sampleReport.mix_ups![0]!.truth!, "Có thể Bơ nghe nhầm", "“So sánh hai phân số cùng tử số”, sau đó con đã giảng lại được"]) expect(said).toContain(text);
  });
  it("không biết con nhầm kiểu gì thì nói chung, không bịa", () => {
    const said = read({ mix_ups: [mix] });
    expect(said).toContain("Bơ nghe con dạy phần này chưa đúng.");
    expect(said).not.toContain("Điều đúng là");
  });
  it("in ngày học dưới tên bài, vì ô chọn buổi có thể không có hoặc bị che", () => {
    expect(read({}, "22/12 lúc 19:30")).toContain("22/12 lúc 19:30, khoảng 7 phút");
    expect(read({})).toContain("Khoảng 7 phút");
  });
  it("báo cáo cũ chưa có các mục này vẫn đọc được", () => {
    expect(read({ mix_ups: undefined, fixed_in_session: undefined })).not.toMatch(/hỏi lại con|Lúc đầu/);
  });
});

describe("QuizSheet", () => {
  const item: QuizItemData = {
    item_id: "q", position: 1, is_review: false, question_text: "Dấu nào đúng giữa 1/3 và 1/2?",
    options: [{ id: "A", text: "1/3 > 1/2" }, { id: "B", text: "1/3 < 1/2" }],
    bo_answer: { option_id: "A", explanation: "" }, verify_mode: "judge", signal: null, resolved: false, correct_option_id: null,
  };
  it("không lộ đáp án khi server chưa gửi", () => {
    render(<QuizSheet item={item} total={3} />);
    expect(screen.queryByText("Đáp án đúng")).toBeNull();
    expect(screen.getByText("Bơ chọn")).toBeTruthy();
  });
  it("ô Bơ chọn và đáp án đúng có nền riêng, mỗi ô chỉ một màu nền", () => {
    const { container } = render(<QuizSheet item={{ ...item, resolved: true, correct_option_id: "B" }} total={3} />);
    const fills = [...container.querySelectorAll("li")].map((e) => [...e.classList].filter((c) => c.startsWith("bg-")));
    expect(fills).toEqual([["bg-bo-100"], ["bg-done-bg"]]);
  });
  it("Bơ chưa được dạy thì không đánh dấu lựa chọn nào", () => {
    render(<QuizSheet item={{ ...item, verify_mode: "teach_now" }} total={3} />);
    expect(screen.queryByText("Bơ chọn")).toBeNull();
  });
});
