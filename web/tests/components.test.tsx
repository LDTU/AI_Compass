import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi as mock } from "vitest";
import { Bars, FractionBar } from "@/components/learn/FractionBar";
import { ExamResult, WorkPanel } from "@/components/learn/Extras";
import { QuizSheet } from "@/components/learn/QuizPanel";
import { RuleBuilder } from "@/components/learn/RuleBuilder";
import { ClassRadarView } from "@/components/parent/ClassRadar";
import { ReportView } from "@/components/parent/ReportView";
import { Button, fractionsIn, MathText } from "@/components/ui/ui";
import { sampleReport } from "@/copy/sample-report";
import type { Builder, QuizItemData } from "@/lib/schemas";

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

  it("radar: lời con, điều đúng, đã tự sửa chưa; hai mục cũ không lặp lại", () => {
    const said = read({});
    for (const text of ["Radar chỗ hay nhầm", "Con nói: “", "Con đã tự sửa", "Cuối buổi vẫn còn nhầm", "Có thể Bơ nghe nhầm"]) expect(said).toContain(text);
    expect(said).not.toContain("Chỗ nên hỏi lại con");
    expect(read({ radar: [{ ...sampleReport.radar![0]!, by_tiles: true, learn_together: true }] })).toMatch(/Nên học cùng con phần này.*Con lắp thẻ thành:/);
  });
  it("báo cáo trước khi có radar: vẫn nêu điều Bơ nghe con dạy, điều đúng, và phần con đã sửa", () => {
    const said = read({ radar: undefined });
    for (const text of [sampleReport.mix_ups![0]!.heard!, sampleReport.mix_ups![0]!.truth!, "Có thể Bơ nghe nhầm", "“So sánh hai phân số cùng tử số”, sau đó con đã giảng lại được"]) expect(said).toContain(text);
  });
  it("không biết con nhầm kiểu gì thì nói chung, không bịa", () => {
    const said = read({ radar: undefined, mix_ups: [mix] });
    expect(said).toContain("Bơ nghe con dạy phần này chưa đúng.");
    expect(said).not.toContain("Điều đúng là");
  });
  it("in ngày học dưới tên bài, vì ô chọn buổi có thể không có hoặc bị che", () => {
    expect(read({}, "22/12 lúc 19:30")).toContain("22/12 lúc 19:30, khoảng 7 phút");
    expect(read({})).toContain("Khoảng 7 phút");
  });
  it("báo cáo cũ chưa có các mục này vẫn đọc được", () => {
    expect(read({ radar: undefined, mix_ups: undefined, fixed_in_session: undefined })).not.toMatch(/hỏi lại con|Lúc đầu/);
  });
});

describe("lắp thẻ", () => {
  const builder: Builder = {
    ku_code: "a", title: "Cộng khác mẫu", frame: "Muốn cộng thì {first} rồi {then}.",
    slots: [{ id: "first", options: [{ id: "1", text: "quy đồng" }, { id: "2", text: "để nguyên" }] }, { id: "then", options: [{ id: "1", text: "cộng tử số" }, { id: "2", text: "cộng cả hai" }] }],
  };
  it("chạm thẻ thì vào ô đang chờ, đủ ô mới gửi được, chạm ô để đổi", async () => {
    const send = mock.fn();
    render(<RuleBuilder builders={[builder]} notes={[]} busy={false} onSend={send} />);
    const go = screen.getByRole("button", { name: "Đưa vào não Bơ" });
    await userEvent.click(screen.getByRole("button", { name: "để nguyên" }));
    expect(go).toHaveProperty("disabled", true);
    await userEvent.click(screen.getByRole("button", { name: "cộng cả hai" }));
    await userEvent.click(screen.getByRole("button", { name: "Ô 1: để nguyên, chạm để đổi" }));
    await userEvent.click(screen.getByRole("button", { name: "quy đồng" }));
    await userEvent.click(go);
    expect(send).toHaveBeenCalledWith({ kind: "tiles", tiles: { ku_code: "a", pick: { first: "1", then: "2" } }, says: "Muốn cộng thì quy đồng rồi cộng cả hai." });
  });
});

describe("vở của Bơ", () => {
  const fact = { text: "", work: { problem: "1/2 + 1/3", steps: ["Bơ cộng 1 với 1", "Bơ cộng 2 với 3"] }, marked_step: null };
  it("khoanh bước nào gửi bước đó; khoanh trúng rồi thì khóa lại", async () => {
    const mark = mock.fn();
    const { rerender } = render(<WorkPanel fact={fact} busy={false} onMark={mark} />);
    await userEvent.click(screen.getByRole("button", { name: /^Khoanh bước 2/ }));
    expect(mark).toHaveBeenCalledWith(2);
    rerender(<WorkPanel fact={{ ...fact, marked_step: 2 }} busy={false} onMark={mark} />);
    expect(screen.getByRole("button", { name: /^Đã khoanh/ })).toHaveProperty("disabled", true);
  });
});

it("kết quả thi: chưa đỗ là chuyện của Bơ, không có chữ trượt", () => {
  const { container } = render(<ExamResult exam={{ passed: false, can_retake: true, bo_level: 1, level_up: false }} quiz={{ bo_correct: 1, total: 3 }} />);
  expect(container.textContent).toContain("Bơ cần thi lại");
  expect(container.textContent).not.toMatch(/trượt|sai/i);
});

it("radar lớp: nhóm nhỏ không hiện con số", () => {
  const part = { title: "Cộng khác mẫu", students: 4, still_mixed: null, heard: null, truth: null };
  const data = { days: 30, small_group: 3, members: 9, students: 6, lessons: [{ code: "a", name: "Phép cộng", students: 6, has_small_groups: true, parts: [part] }] };
  const { container, rerender } = render(<ClassRadarView data={data} />);
  expect(container.textContent).toContain("4 trong 6 em từng dạy nhầm phần này, dưới 3 em cuối buổi vẫn còn nhầm");
  rerender(<ClassRadarView data={{ ...data, students: null, lessons: [] }} />);
  expect(container.textContent).toContain("Cần ít nhất 3 em");
  expect(container.textContent).not.toContain("9");
});

describe("QuizSheet", () => {
  const item: QuizItemData = {
    item_id: "q", position: 1, is_review: false, is_retake: false, question_text: "Dấu nào đúng giữa 1/3 và 1/2?",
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
