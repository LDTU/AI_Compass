import { readFileSync } from "node:fs";
import { describe, expect, it, vi as mock } from "vitest";
import { crash, lost } from "@/copy/crash";
import { demoLines } from "@/copy/demo";
import * as parent from "@/copy/parent";
import { shared } from "@/copy/shared";
import * as site from "@/copy/site";
import { vi } from "@/copy/vi";
import { sampleReport } from "@/copy/sample-report";
import { lessonIn, lessonLink, rememberLesson, splitAssigned } from "@/lib/assigned";
import { inAppBrowser } from "@/lib/browser";
import { bubble } from "@/lib/bubble";
import { moodOf, type MoodInput } from "@/lib/mood";
import { changeSince } from "@/lib/report";
import { report, type NoteDisplay, type Report } from "@/lib/schemas";
import { readSse } from "@/lib/sse";

function stream(...chunks: Uint8Array[]): ReadableStream<Uint8Array> {
  return new ReadableStream({ start(c) { chunks.forEach((x) => c.enqueue(x)); c.close(); } });
}
async function collect(body: ReadableStream<Uint8Array>) {
  const out = [];
  for await (const e of readSse(body)) out.push(e);
  return out;
}

describe("readSse", () => {
  const raw = ': ping\r\n\r\nevent: sentence\r\ndata: {"text":"Bơ hiểu rồi"}\r\n\r\nevent: done\r\ndata: {"a":1}\r\n\r\n';
  const bytes = new TextEncoder().encode(raw);
  const want = [{ event: "sentence", data: { text: "Bơ hiểu rồi" } }, { event: "done", data: { a: 1 } }];

  it("đọc đúng dù gói mạng bị cắt ở bất kỳ byte nào, kể cả giữa chữ có dấu", async () => {
    for (let cut = 1; cut < bytes.length; cut++) expect(await collect(stream(bytes.slice(0, cut), bytes.slice(cut)))).toEqual(want);
  });
  it("đọc đúng khi mỗi gói chỉ một byte", async () => {
    expect(await collect(stream(...Array.from(bytes, (b) => Uint8Array.of(b))))).toEqual(want);
  });
});

describe("bong bóng của Bơ", () => {
  const line = (text: string) => ({ text });
  const claim = line("1/3 lớn hơn 1/2");
  const reply = [line("Bơ ghi lời bạn nhỏ"), line("Tới giờ làm thám tử"), claim];
  const texts = (...args: Parameters<typeof bubble>) => bubble(...args).map((l) => l.text);

  it.each([
    ["chưa kịp nói câu nào", { talking: true, current: null }, ["Bơ ghi lời bạn nhỏ"]],
    ["đang báo trước", { talking: true, current: "Tới giờ làm thám tử" }, ["Tới giờ làm thám tử"]],
    ["đang nói câu sai", { talking: true, current: claim.text }, [claim.text]],
    ["nói xong", { talking: false, current: null }, [claim.text]],
  ])("câu sai chỉ hiện khi Bơ nói tới nó: %s", (_, talk, want) => expect(texts(reply, talk, claim, false)).toEqual(want));
  it("câu sai đứng yên trên các câu gợi mở sau đó", () => {
    expect(texts([line("Vì sao vậy?")], { talking: true, current: "Vì sao vậy?" }, claim, false)).toEqual([claim.text, "Vì sao vậy?"]);
    expect(texts([claim, line("Bơ chờ nè")], { talking: false, current: null }, claim, false)).toEqual([claim.text, "Bơ chờ nè"]);
  });
  it("nhiều câu thì đi theo câu đang đọc", () => {
    const lines = ["a", "b", "c"].map(line);
    expect(texts(lines, { talking: true, current: "b" }, null, false)).toEqual(["a", "b"]);
    expect(texts(lines, { talking: false, current: null }, null, false)).toEqual(["b", "c"]);
    expect(texts(lines, { talking: false, current: null }, null, true)).toEqual(["c"]);
  });
});

describe("moodOf", () => {
  const base: MoodInput = { state: "TEACHING", step: "NONE", action: null, hint: null, attending: false, waiting: false, talking: false, broken: false, celebrate: false };
  it.each<[Partial<MoodInput>, string]>([
    [{}, "idle"],
    [{ attending: true, waiting: true }, "listening"],
    [{ waiting: true }, "thinking"],
    [{ talking: true }, "talking"],
    [{ celebrate: true, talking: true }, "happy"],
    [{ step: "CHALLENGE_ACTIVE", action: "FAKE_FACT", talking: true }, "proud"],
    [{ step: "CHALLENGE_ACTIVE" }, "detective"],
    [{ broken: true, waiting: true }, "sleepy"],
    [{ state: "SAFETY_PAUSED", celebrate: true, talking: true }, "idle"],
  ])("%o → %s", (change, want) => expect(moodOf({ ...base, ...change })).toBe(want));
});

it("nhận ra trình duyệt trong Zalo và Facebook", () => {
  expect(inAppBrowser("Mozilla/5.0 (Linux; Android 14) Zalo android/12091234")).toBe("Zalo");
  expect(inAppBrowser("Mozilla/5.0 (iPhone) [FBAN/FBIOS;FBAV/450.0]")).toBe("Facebook");
  expect(inAppBrowser("Mozilla/5.0 (Linux; Android 14) Chrome/140 Mobile Safari/537.36")).toBeNull();
});

describe("bài giáo viên giao", () => {
  it.each([
    ["?bai=so-sanh-phan-so", "so-sanh-phan-so"], ["?utm_source=zalo&bai=quy-dong-mau-so", "quy-dong-mau-so"],
    ["", null], ["?bai=", null], ["?bai=So-Sanh", null], ["?bai=a%0A", null], ["?bai=%3Cb%3E", null], [`?bai=${"a".repeat(61)}`, null],
  ])("mã trong địa chỉ %s → %s", (search, want) => expect(lessonIn(search)).toBe(want));
  it("link không nêu bài thì giữ mã cũ, bài mới thì thay, storage bị chặn thì thôi", () => {
    for (const search of ["?bai=bai-1", "", "?bai=BAI", "?bai=bai-2"]) rememberLesson(search);
    expect(localStorage.getItem("hta.lesson")).toBe("bai-2");
    const blocked = mock.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("blocked"); });
    expect(() => rememberLesson("?bai=bai-3")).not.toThrow();
    blocked.mockRestore();
  });
  it("bài được giao tách ra trước, mã lạ thì danh sách như cũ", () => {
    const [a, b, c] = ["a", "b", "c"].map((code) => ({ code }));
    expect(splitAssigned([a!, b!, c!], "b")).toEqual({ assigned: [b], others: [a, c] });
    for (const code of ["x", null]) expect(splitAssigned([a!, b!], code)).toEqual({ assigned: [], others: [a, b] });
  });
  it("tin nhắn nêu tên bài và link có mã; không chọn bài thì link trần", () => {
    const about = { className: "4A3", teacher: "Cô Hoa", code: "ABC234" };
    const one = parent.adult.teacher.invite({ ...about, lesson: "So sánh phân số", link: lessonLink("https://a.vn", "so-sanh-phan-so") });
    expect(one).toContain("“So sánh phân số”, bài lớp vừa học");
    expect(one).toContain("https://a.vn/?bai=so-sanh-phan-so ");
    const none = parent.adult.teacher.invite({ ...about, link: lessonLink("https://a.vn", "") });
    expect(none).toContain("Mời các con dạy phân số cho Bơ, một học trò AI hay nói nhầm.");
    expect(none).toContain("https://a.vn/ ");
    // Sang trang tạo tài khoản rồi mới rời Zalo thì mất mã bài và phải đăng nhập lại từ đầu
    for (const text of [one, none]) expect(text).toMatch(/bấm ⋯ rồi chọn “Mở bằng trình duyệt”[^]+Tạo tài khoản/);
  });
});

describe("chữ trên giao diện", () => {
  const strings = (v: unknown): string[] => (typeof v === "string" ? [v] : typeof v === "function" ? [] : Object.values(v as object).flatMap(strings));
  const kid = strings(vi);
  const all = [...kid, ...strings([{ ...parent }, shared, { ...site }, crash, lost])];

  it("không chê, không xếp loại", () => {
    const banned = /điểm kém|\byếu\b|kém cỏi|thành thạo|thất bại|sai rồi|xếp hạng|dốt/i;
    expect(all.filter((s) => banned.test(s.replace("không xếp hạng", "")))).toEqual([]); // trang đầu hứa là không xếp hạng
  });
  it("câu cho bé ngắn", () => {
    expect(kid.filter((s) => s.split(/(?<=[.!?…])\s/).some((x) => x.split(/\s+/).length > 20))).toEqual([]);
  });
});

it("hai câu mẫu của phím Alt+1 đúng là câu trong runbook", () => {
  const book = readFileSync("../docs/runbook-demo.md", "utf8");
  for (const line of Object.values(demoLines)) expect(book).toContain(line);
});

describe("trang đầu chỉ dùng câu chữ đã có trong nội dung bài", () => {
  const content = ["toan4-phan-so/knowledge_cards", "toan4-phan-so/concepts", "toan4-phan-so/misconceptions", "stock_lines"]
    .map((f) => readFileSync(`../content/${f}.yaml`, "utf8")).join();
  it("Thẻ Sự Thật", () => {
    for (const text of Object.values(site.landing.try.card)) expect(content).toContain(text);
  });
  it("báo cáo mẫu", () => {
    expect(report.shape.content.parse(sampleReport)).toEqual(sampleReport);
    const old = JSON.parse(JSON.stringify({ ...sampleReport, mix_ups: undefined, fixed_in_session: undefined }));
    expect(report.shape.content.parse(old)).toEqual(old); // báo cáo viết trước report-v3
    for (const u of sampleReport.practice_signal.units) expect(content).toContain(u.title);
    for (const text of sampleReport.mix_ups!.flatMap((m) => [m.title, m.heard, m.truth])) expect(content).toContain(text);
    for (const text of [...sampleReport.fixed_in_session!, sampleReport.ai_lesson!.text]) expect(content).toContain(text);
    expect(content).toContain(/“(.+)”/.exec(sampleReport.suggested_next)![1]);
  });
});

describe("báo cáo so với lần trước", () => {
  const PARTS = ["Cùng mẫu số", "Cùng tử số", "Ví dụ"];
  const session = (day: number, displays: NoteDisplay[], code = "so-sanh-phan-so"): Report => ({
    report_id: `r${day}`, status: "ready", studied_at: `2026-12-${day}T12:00:00Z`, voice_note_available: false, disclaimer: "",
    content: { ...sampleReport, concept: { code, name: code }, practice_signal: { level: "dang_mo", units: displays.map((display, i) => ({ title: PARTS[i]!, display })) } },
  });
  const first = session(20, ["bo_da_hieu", "dang_mo", "chua_hoc"]);
  const last = (...older: Report[]) => {
    const shown = session(24, ["dang_mo", "bo_da_hieu", "dang_mo"]);
    return changeSince([shown, ...older], shown);
  };

  it("nêu phần rõ thêm và phần lùi lại, bỏ qua phần vẫn chưa rõ", () => {
    expect(last(first)).toEqual({ since: first.studied_at, clearer: ["Cùng tử số"], slipped: ["Cùng mẫu số"] });
  });
  it("so với buổi gần nhất của đúng bài đó, không so với buổi học sau", () => {
    const between = session(22, ["bo_da_hieu", "bo_da_hieu", "bo_da_hieu"], "khai-niem-phan-so");
    expect(last(between, first)?.since).toBe(first.studied_at);
    expect(changeSince([session(24, ["dang_mo", "bo_da_hieu", "dang_mo"]), first], first)).toBeNull();
  });
  it("con bấm “Bảo Bơ quên” thì không khuyên ôn lại", () => {
    const forgot = session(26, ["bo_da_hieu", "chua_hoc", "dang_mo"]);
    expect(changeSince([forgot, session(24, ["bo_da_hieu", "bo_da_hieu", "dang_mo"])], forgot)).toBeNull();
  });
  it("buổi đầu, bài khác hay không đổi gì thì không nói gì", () => {
    expect(last()).toBeNull();
    expect(last(session(20, ["bo_da_hieu", "dang_mo", "dang_mo"], "khai-niem-phan-so"))).toBeNull();
    expect(last(session(20, ["chua_hoc", "bo_da_hieu", "chua_hoc"]))).toBeNull();
  });
  it("câu đọc lên không chê con", () => {
    const t = parent.adult.report;
    expect(t.change({ day: "22/12", clearer: ["A", "B"], slipped: ["C"] })).toBe("So với lần trước con dạy bài này (22/12): con giảng rõ thêm phần “A”, “B”; nên cùng con ôn lại phần “C”.");
    expect(t.change({ day: "22/12", clearer: [], slipped: ["C"] })).toBe("So với lần trước con dạy bài này (22/12): nên cùng con ôn lại phần “C”.");
    expect([t.fixed(["A"]), t.heardUnclear].join()).not.toMatch(/con sai|sai rồi/i);
  });
});

describe("màu", () => {
  const css = readFileSync("design/tokens.css", "utf8");
  const color = (name: string) => css.match(new RegExp(`--color-${name}: (#[0-9a-f]{6})`))![1]!;
  const luminance = (hex: string) => {
    const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!;
  };
  const contrast = (a: string, b: string) => {
    const [x, y] = [luminance(color(a)), luminance(color(b))].sort((m, n) => n - m);
    return (x! + 0.05) / (y! + 0.05);
  };
  it.each([
    ["ink", "bg"], ["ink-soft", "bg"], ["ink-soft", "paper"], ["ink-soft", "bo-100"], ["ink", "bo-100"], ["white", "bo-600"], ["bo-600", "bg"],
    ["white", "truth-600"], ["truth-700", "white"], ["ink", "truth-50"], ["white", "detective-600"], ["detective-600", "detective-50"],
    ["todo", "todo-bg"], ["fuzzy", "fuzzy-bg"], ["done", "done-bg"], ["fix-700", "bg"], ["ink", "fuzzy-bg"], ["ink", "done-bg"], ["white", "done"], ["seed-600", "bg"],
  ])("chữ %s trên nền %s ≥ 4,5:1", (fg, bg) => expect(contrast(fg, bg)).toBeGreaterThanOrEqual(4.5));
  it("viền ô bấm được ≥ 3:1", () => expect(contrast("line-strong", "bg")).toBeGreaterThanOrEqual(3));
});
