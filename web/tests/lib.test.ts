import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { CHALLENGE_TEXT, LEVEL_TEXT, SCOPES } from "@/copy/parent";
import { vi } from "@/copy/vi";
import { inAppBrowser } from "@/lib/browser";
import { moodOf, type MoodInput } from "@/lib/mood";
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

describe("chữ trên giao diện", () => {
  const strings = (v: unknown): string[] => (typeof v === "string" ? [v] : typeof v === "function" ? [] : Object.values(v as object).flatMap(strings));
  const kid = strings(vi);
  const all = [...kid, ...strings([SCOPES, LEVEL_TEXT, CHALLENGE_TEXT])];

  it("không chê, không xếp loại", () => {
    const banned = /điểm kém|\byếu\b|kém cỏi|thành thạo|thất bại|sai rồi|xếp hạng|dốt/i;
    expect(all.filter((s) => banned.test(s))).toEqual([]);
  });
  it("câu cho bé ngắn", () => {
    expect(kid.filter((s) => s.split(/(?<=[.!?…])\s/).some((x) => x.split(/\s+/).length > 20))).toEqual([]);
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
    ["todo", "todo-bg"], ["fuzzy", "fuzzy-bg"], ["done", "done-bg"], ["fix-700", "bg"], ["ink", "fuzzy-bg"], ["seed-600", "bg"],
  ])("chữ %s trên nền %s ≥ 4,5:1", (fg, bg) => expect(contrast(fg, bg)).toBeGreaterThanOrEqual(4.5));
  it("viền ô bấm được ≥ 3:1", () => expect(contrast("line-strong", "bg")).toBeGreaterThanOrEqual(3));
});
