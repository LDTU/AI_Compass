import { afterEach, beforeEach, describe, expect, it, vi as mock } from "vitest";
import { speak, stopSpeaking, unlockAudio, useTalk } from "@/lib/audio";
import { currentItem, judge, newest, resetLearn, retake, sendEvent, sendTaught, sendTurn, takeBreak, useLearn, whyNot } from "@/lib/learn-store";
import { ApiError } from "@/lib/api";
import { setAuth } from "@/lib/auth";
import { inked } from "@/lib/guide";
import type { Note, QuizItemData, Session, TruthCardData } from "@/lib/schemas";

const card: TruthCardData = { card_code: "k", rule_text: "Quy tắc", example_text: "1/3 < 1/2", common_trap: null, source_ref: "SGK", audio_ref: "/audio/k.mp3", reinforce_widget: null };
const item = (item_id: string, change: Partial<QuizItemData> = {}): QuizItemData => ({
  item_id, position: 1, is_review: false, is_retake: false, question_text: "?", options: [], bo_answer: { option_id: "A", explanation: `vì ${item_id}` },
  verify_mode: "judge", signal: null, resolved: false, correct_option_id: null, ...change,
});
const session = (change: Partial<Session>): Session => ({
  session_id: "s", resumed: false, is_demo: false, nickname: "Mun", state: "TEACHING", phase_step: "NONE", input_mode: "text",
  concept: { code: "c", name: "C", draws: true }, is_first_challenge: true, notebook: [], opening: { text: "", widget_suggest: null }, bo_lines: [],
  fake_fact: null, truth_card: null, can_skip_reinforce: false, can_start_exam: false, choices: null, builders: [], quiz: null, summary: null, warnings: [], ...change,
});
const done = (change: object) => ["done", { state: "TEACHING", phase_step: "NONE", action: "NUDGE", notebook: [], ui_hint: null, fake_fact: null, can_skip_reinforce: false, can_start_exam: false, choices: null, more_cards: [], quiz: null, ...change }] as const;
const sse = (...events: (readonly [string, unknown])[]) => new Response(events.map(([e, d]) => `event: ${e}\ndata: ${JSON.stringify(d)}\n\n`).join(""));

const fetcher = mock.fn<(url: string, init?: RequestInit) => Promise<Response>>();
const sent = () => JSON.parse(String(fetcher.mock.calls.at(-1)![1]!.body));
beforeEach(() => mock.stubGlobal("fetch", fetcher));
afterEach(() => { stopSpeaking(); fetcher.mockReset(); mock.unstubAllGlobals(); });
const open = (s: Partial<Session>, rest: Partial<ReturnType<typeof useLearn.getState>> = {}) =>
  useLearn.setState({ session: session(s), lines: [{ text: "Mẫu số là gì?" }], items: [], settled: null, card: null, lastCard: null, exitCards: [], busy: null, problem: null, hint: null, ...rest });

describe("lượt của bé", () => {
  it("bé im lặng: câu hỏi và cách trả lời đang có vẫn còn, lời nhắc nằm thêm bên dưới", async () => {
    open({}, { hint: "suggest_widget" });
    fetcher.mockResolvedValue(sse(["sentence", { text: "Bơ chờ nè!" }], done({})));
    await sendTurn({ kind: "silence" });
    expect(useLearn.getState().lines.map((l) => l.text)).toEqual(["Mẫu số là gì?", "Bơ chờ nè!"]);
    expect(useLearn.getState().hint).toBe("suggest_widget");
  });
  it("im lặng quá lâu lúc Bơ đang nói sai: thẻ được giữ lại cho màn nghỉ", async () => {
    open({ state: "CHALLENGE", phase_step: "CHALLENGE_ACTIVE" });
    fetcher.mockResolvedValue(sse(["truth_card", card], done({ state: "PAUSED", more_cards: [{ ...card, card_code: "k2" }] })));
    await sendTurn({ kind: "silence" });
    expect(useLearn.getState()).toMatchObject({ card: null, exitCards: [card, { card_code: "k2" }], session: { state: "PAUSED" } });
  });
  it("lỗi giữa chừng thì câu hỏi của Bơ trở lại màn, và gửi lại được cả khi bị chặn vì quá nhanh", async () => {
    open({});
    fetcher.mockResolvedValue(new Response(JSON.stringify({ error: { code: "RATE_LIMITED", message: "" } }), { status: 429 }));
    await sendTurn({ kind: "utterance", text: "1/2" });
    const { lines, problem, kidText } = useLearn.getState();
    expect([lines[0]?.text, problem?.message, !!problem?.retry, kidText]).toEqual(["Mẫu số là gì?", "slowDown", true, "1/2"]);
  });
  it("hình bé vừa tô còn trên màn tới khi bé nói được về nó hoặc tới khi Bơ sang câu khác", async () => {
    const widget = { parts: 4, shaded: 3 };
    const answer = (action: string) => fetcher.mockImplementation(async () => sse(["sentence", { text: "Hình này là mấy phần mấy?" }], done({ action })));
    open({});
    answer("ASK_NAIVE");
    await sendTurn({ kind: "widget", widget });
    expect(useLearn.getState()).toMatchObject({ kidShape: widget, kidText: null });
    answer("NUDGE");
    await sendTurn({ kind: "silence" });
    answer("ASK_REPEAT");
    await sendTurn({ kind: "audio", clip: { blob: new Blob(["x"]), durationMs: 900, mime: "audio/webm" } });
    fetcher.mockRejectedValue(new TypeError("mất mạng"));
    await sendTurn({ kind: "utterance", text: "3/4" });
    expect(useLearn.getState()).toMatchObject({ kidShape: widget, kidText: "3/4" });
    answer("ASK_NAIVE");
    await useLearn.getState().problem!.retry!();
    expect(useLearn.getState()).toMatchObject({ kidShape: null, kidText: "3/4" });
    await sendTurn({ kind: "widget", widget });
    fetcher.mockResolvedValue(new Response(JSON.stringify({ next_action: "", bo_reply: { text: "Tới giờ làm bài!" }, truth_card: null, state: "QUIZ", phase_step: "QUIZ_ITEM" })));
    await sendEvent("skip_reinforce");
    expect(useLearn.getState().kidShape).toBeNull();
  });
  /** Nối được máy chủ rồi thì im bặt: mạng rớt mà trình duyệt không báo lỗi. */
  const silentLine = (_: string, init?: RequestInit) =>
    Promise.resolve(new Response(new ReadableStream({ start: (c) => init!.signal!.addEventListener("abort", () => c.error(init!.signal!.reason)) })));

  it("mạng rớt mà không báo lỗi: màn không treo, bé gửi lại được đúng câu đó", async () => {
    mock.useFakeTimers();
    try {
      open({});
      fetcher.mockImplementation(silentLine);
      const turn = sendTurn({ kind: "utterance", text: "1/2" });
      await mock.advanceTimersByTimeAsync(19_000);
      expect(useLearn.getState().busy).toBe("turn");
      await mock.advanceTimersByTimeAsync(2_000);
      await turn;
      expect(useLearn.getState()).toMatchObject({ busy: null, kidText: "1/2", problem: { message: "offline" }, lines: [{ text: "Mẫu số là gì?" }] });
      const first = sent().client_turn_id;
      fetcher.mockResolvedValue(sse(done({})));
      await useLearn.getState().problem!.retry!();
      expect(sent().client_turn_id).toBe(first);
    } finally {
      mock.useRealTimers();
    }
  });
  it("Bơ còn đang nghĩ mà bé bấm nghỉ: nghỉ được ngay, lượt đang chờ không kéo bé trở lại", async () => {
    open({});
    fetcher.mockImplementationOnce(silentLine);
    const turn = sendTurn({ kind: "utterance", text: "1/2" });
    await mock.waitFor(() => expect(fetcher).toHaveBeenCalledTimes(1));
    fetcher.mockResolvedValue(new Response(JSON.stringify({ session_id: "s", state: "PAUSED", truth_card: null, more_cards: [], resume_expires_at: null, summary: null, report: null })));
    await takeBreak();
    await turn;
    expect(sent()).toEqual({ reason: "user_exit" });
    expect(useLearn.getState()).toMatchObject({ busy: null, problem: null, session: { state: "PAUSED" } });
  });
  it("câu quiz vừa khép còn nằm trên màn cùng đáp án đúng", async () => {
    open({ state: "QUIZ", phase_step: "QUIZ_REPAIR" }, { items: [item("q1"), item("q2")] });
    const closed = item("q1", { resolved: true, correct_option_id: "B" });
    fetcher.mockResolvedValue(sse(["sentence", { text: "Bơ nhớ rồi!" }], done({ state: "QUIZ", phase_step: "QUIZ_VERIFY", quiz: { items: [closed, item("q2")] } })));
    await sendTurn({ kind: "utterance", text: "giải thích" });
    expect(useLearn.getState().settled).toEqual(closed);
    expect(currentItem(useLearn.getState())?.item_id).toBe("q2");
  });
});

describe("vòng Bí kíp, dạy, đi thi", () => {
  const note = (change: Partial<Note>): Note => ({ ku_code: "a", title: "Cộng khác mẫu", display: "chua_hoc", quote: null, hint_text: "", applied: null, has_guide: true, ...change });
  const taught = { bo_lines: [{ text: "Bơ sẵn sàng!" }], notebook: [], truth_card: null, fake_fact: null, can_skip_reinforce: false, can_start_exam: false, choices: null };
  it("lắp thẻ: server chỉ nhận thẻ đã chọn, màn hiện nguyên câu, não Bơ khoe điều vừa vào", async () => {
    const wrong = note({ display: "dang_mo", quote: "cộng tử với tử", applied: "1/2 + 1/3 = 2/5" });
    open({ notebook: [note({})] }, { notebook: [note({})] });
    fetcher.mockResolvedValue(sse(done({ notebook: [wrong], can_start_exam: true })));
    await sendTurn({ kind: "tiles", tiles: { ku_code: "a", pick: { x: "1" } }, says: "Cộng tử với tử" });
    expect(sent()).toEqual({ client_turn_id: expect.any(String), kind: "tiles", tiles: { ku_code: "a", pick: { x: "1" } } });
    expect(useLearn.getState()).toMatchObject({ kidText: "Cộng tử với tử", fresh: wrong, session: { can_start_exam: true } });
    fetcher.mockResolvedValue(sse(done({ notebook: [wrong] })));
    await sendTurn({ kind: "utterance", text: "ừm" });
    expect(useLearn.getState().fresh).toBeNull(); // không khoe lại điều cũ
  });
  it("bị bảo quên thì không phải là điều mới vào não", () => {
    expect(newest([note({ quote: "x", display: "dang_mo" })], [note({})])).toBeNull();
  });
  it("cho Bơ đi thi: câu Bơ nói sai có bài làm trong vở", async () => {
    open({ can_start_exam: true });
    const fact = { text: "Bơ làm nè", work: { problem: "1/2 + 1/3", steps: ["a", "b"] }, marked_step: null };
    fetcher.mockResolvedValue(new Response(JSON.stringify({ ...taught, state: "CHALLENGE", phase_step: "CHALLENGE_ACTIVE", fake_fact: fact })));
    await sendTaught("start_exam");
    expect(sent()).toEqual({ event: "start_exam" });
    expect(useLearn.getState()).toMatchObject({ lines: [{ text: "Bơ sẵn sàng!" }], session: { state: "CHALLENGE", fake_fact: fact, can_start_exam: false } });
  });
  it("thi lại: đề mới lên màn, kết quả lần trước không còn", async () => {
    const summary = { exam: { passed: false } } as unknown as Session["summary"];
    open({ state: "SUMMARY", summary }, { items: [item("q1", { resolved: true })] });
    fetcher.mockResolvedValue(new Response(JSON.stringify({ state: "QUIZ", phase_step: "QUIZ_VERIFY", bo_reply: { text: "Bơ thi lại nha!" }, items: [item("q9", { is_retake: true })] })));
    await retake();
    expect(useLearn.getState().session).toMatchObject({ state: "QUIZ", summary: null });
    expect(currentItem(useLearn.getState())?.item_id).toBe("q9");
  });
  it("Bí kíp: chữ ẩn cắt đúng chỗ, từ không có trong câu thì bỏ qua", () => {
    expect(inked("Quy đồng mẫu số rồi cộng tử số", ["tử số", "Quy đồng", "vắng"])).toEqual(["", "Quy đồng", " mẫu số rồi cộng ", "tử số", ""]);
    expect(inked("Không có chữ ẩn", [])).toEqual(["Không có chữ ẩn"]);
  });
});

describe("nghỉ giữa Quiz", () => {
  const out = () => new Response(JSON.stringify({ state: "PAUSED", truth_card: card, more_cards: [], summary: null, report: null }));
  it("đang nhìn đáp án của Bơ thì báo server câu đó để được đính chính", async () => {
    open({ state: "QUIZ", phase_step: "QUIZ_VERIFY" }, { items: [item("q1")] });
    fetcher.mockResolvedValue(out());
    await takeBreak();
    expect(sent()).toEqual({ reason: "user_exit", quiz_item_id: "q1" });
    expect(useLearn.getState().exitCards).toEqual([card]);
  });
  it("đang xem lại câu đã khép thì câu kế chưa hiện, không được lộ thẻ của nó", async () => {
    const settled = item("q1", { resolved: true });
    open({ state: "QUIZ", phase_step: "QUIZ_VERIFY" }, { items: [settled, item("q2")], settled });
    fetcher.mockResolvedValue(out());
    await takeBreak();
    expect(sent()).toEqual({ reason: "user_exit" });
  });
});

it("chấm câu mới thì thẻ của câu trước không còn mở lại được", async () => {
  open({ state: "QUIZ", phase_step: "QUIZ_VERIFY" }, { items: [item("q1")], lastCard: card });
  const after = item("q1", { signal: "wrong" });
  fetcher.mockResolvedValue(new Response(JSON.stringify({ next: "repair", truth_card: null, bo_reply: { text: "Ơ?" }, state: "QUIZ", phase_step: "QUIZ_REPAIR", item: after })));
  await judge(item("q1"), "wrong");
  expect(useLearn.getState()).toMatchObject({ lastCard: null, busy: null });
});

it("không mở được bài thì nói đúng lý do", () => {
  expect(whyNot(new ApiError("OFFLINE", ""))).toContain("kiểm tra mạng");
  expect(whyNot(new ApiError("UNAUTHENTICATED", "x"))).toContain("đăng nhập");
  expect(whyNot(new ApiError("CONSENT_REQUIRED", "Cần bố mẹ đồng ý."))).toBe("Cần bố mẹ đồng ý.");
});

it("đổi người dùng thì buổi học của hồ sơ trước không còn trên máy", () => {
  sessionStorage.setItem("hta.done", "{}");
  sessionStorage.setItem("hta.open", "{}");
  setAuth(null);
  expect([sessionStorage.getItem("hta.done"), sessionStorage.getItem("hta.open")]).toEqual([null, null]);
});

it("dọn màn học không cắt lời Bơ ở màn Tổng kết", async () => {
  speak("Hôm nay Bơ học được nhiều ghê!");
  resetLearn();
  await new Promise((r) => setTimeout(r, 50));
  expect(useTalk.getState()).toMatchObject({ talking: true, current: "Hôm nay Bơ học được nhiều ghê!" });
});

it("bé chen vào giữa câu: tiếng của câu bị dừng không được cắt ngang câu kế", async () => {
  const players: FakeAudio[] = [];
  class FakeAudio {
    src = ""; paused = true; pauses = 0; onended: (() => void) | null = null; onerror = null;
    constructor() { players.push(this); }
    // Như trình duyệt: dừng giữa lúc đang tải thì `play()` báo lỗi
    play() { this.paused = false; return new Promise<void>((_, fail) => { this.pause = () => { this.paused = true; this.pauses++; setTimeout(fail); }; }); }
    pause() { this.paused = true; }
  }
  mock.stubGlobal("Audio", FakeAudio);
  fetcher.mockResolvedValue(new Response(JSON.stringify({ "/audio/a.mp3": "0123456789abcdef", "/audio/b.mp3": "fedcba9876543210" })));
  unlockAudio();
  const player = players[0]!;
  speak("a", "/audio/a.mp3");
  await mock.waitFor(() => expect(player.src).toBe("/audio/a.mp3?v=01234567"));
  stopSpeaking();
  speak("b", "/audio/b.mp3");
  await mock.waitFor(() => expect(player.src).toBe("/audio/b.mp3?v=fedcba98"));
  await new Promise((r) => setTimeout(r, 700)); // lâu hơn thời gian đọc ước lượng của một chữ
  expect([useTalk.getState().current, player.paused]).toEqual(["b", false]);
});
