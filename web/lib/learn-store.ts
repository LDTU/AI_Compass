/** Trạng thái màn học. Server là nguồn sự thật: mỗi phản hồi ghi đè `state`, `phase_step`, Sổ tay và câu quiz. */
import { create } from "zustand";
import { vi } from "@/copy/vi";
import { hum, speak, speakBase64, speakBlob, stopSpeaking, voiceSession } from "./audio";
import { ApiError, get, patch, post, request, voiceOf, watchdog } from "./api";
import {
  doneEvent, ended, eventResult, forgotten, quizOpened, session as sessionSchema, spoken, taught, truthCard, verified,
  type Note, type QuizItemData, type Session, type Spoken, type Summary, type TruthCardData,
} from "./schemas";
import { DONE } from "./auth";
import { readSse } from "./sse";
import type { Clip } from "./recorder";

type Shape = { parts: number; shaded: number };
export type KidTurn =
  | { kind: "utterance"; text: string }
  | { kind: "widget"; widget: Shape }
  | { kind: "tiles"; tiles: { ku_code: string; pick: Record<string, string> }; says: string }
  | { kind: "choice"; choice: "a" | "b"; says: string }
  | { kind: "mark"; mark: number }
  | { kind: "silence" }
  | { kind: "audio"; clip: Clip };

type Problem = { message: string; retry?: () => Promise<void> };

type Learn = {
  session: Session | null;
  notebook: Note[];
  /** Điều vừa vào não Bơ ở lượt này */
  fresh: Note | null;
  /** Những câu Bơ đang hiện trong bong bóng */
  lines: Spoken[];
  kidText: string | null;
  /** Hình bé vừa tô, còn trên màn tới khi Bơ trả lời lượt nói kế tiếp */
  kidShape: Shape | null;
  boAction: string | null;
  hint: string | null;
  card: TruthCardData | null;
  /** Thẻ gần nhất của câu đang học, để bé mở xem lại khi nói lại cho Bơ */
  lastCard: TruthCardData | null;
  items: QuizItemData[];
  /** Câu vừa chấm xong, giữ trên màn cho tới khi bé bấm sang câu kế */
  settled: QuizItemData | null;
  /** Thẻ phải hiện khi bé nghỉ lúc câu sai của Bơ chưa được đính chính */
  exitCards: TruthCardData[];
  busy: "turn" | "action" | null;
  problem: Problem | null;
};

const EMPTY: Learn = {
  session: null, notebook: [], fresh: null, lines: [], kidText: null, kidShape: null, boAction: null, hint: null, card: null, lastCard: null, items: [], settled: null, exitCards: [],
  busy: null, problem: null,
};

export const useLearn = create<Learn>(() => EMPTY);
const set = useLearn.setState;
const now = useLearn.getState;
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

// ---------- Mở phiên ----------

export type OpenOptions = { concept_code: string; input_mode?: "voice_ptt" | "text"; replace_paused?: boolean; demo?: boolean; demo_from?: "teaching" };

export async function openSession(options: OpenOptions): Promise<void> {
  stopSpeaking();
  adopt(await post(sessionSchema, "/sessions", options));
  const { session, lines, card } = now();
  if (card || session?.state === "SUMMARY") return;
  lines.forEach((l) => speak(l.text, l.audio_ref));
}

/** Vì sao không mở được bài, bằng lời cho bé. */
export function whyNot(error: unknown): string {
  if (!(error instanceof ApiError) || error.code === "OFFLINE") return vi.problem.cantOpen!;
  return error.code === "UNAUTHENTICATED" ? vi.problem.signedOut! : error.message;
}

function adopt(s: Session): void {
  const items = s.quiz?.items ?? [];
  voiceSession(s.session_id);
  const judging = s.phase_step === "QUIZ_VERIFY" && currentItem({ items });
  set({
    ...EMPTY,
    session: s,
    notebook: s.notebook,
    lines: judging ? [{ text: judging.bo_answer.explanation }] : s.bo_lines.length ? s.bo_lines : s.state === "WARMUP" ? [s.opening] : [],
    boAction: s.phase_step === "CHALLENGE_ACTIVE" ? "FAKE_FACT" : null,
    card: s.truth_card && ["TRUTH_CARD", "QUIZ_CARD", "RULE_REVIEW"].includes(s.phase_step) ? s.truth_card : null,
    lastCard: s.truth_card,
    items,
  });
}

async function resync(): Promise<void> {
  const { session } = now();
  if (session) adopt(await get(sessionSchema, `/sessions/${session.session_id}`));
}

const LIVE = ["fake_fact", "can_skip_reinforce", "can_start_exam", "choices"] as const;
type Moved = Pick<Session, "state" | "phase_step"> & Partial<Pick<Session, (typeof LIVE)[number]>>;
function move(to: Moved, extra: Partial<Learn> = {}): void {
  const { session } = now();
  if (!session) return;
  const { state, phase_step } = to;
  const changed = Object.fromEntries(LIVE.filter((k) => to[k] !== undefined).map((k) => [k, to[k]]));
  set({ session: { ...session, ...changed, state, phase_step }, ...extra });
  if (state === "SUMMARY" && !session.summary) void loadResult(session.session_id);
}

/** Kết quả thi: đỗ chưa, được thi lại không. Không tải được thì bé vẫn xem tổng kết như thường. */
async function loadResult(id: string): Promise<void> {
  const { summary } = await get(sessionSchema, `/sessions/${id}`).catch(() => ({ summary: null }));
  const { session } = now();
  if (summary && session?.session_id === id && session.state === "SUMMARY") set({ session: { ...session, summary } });
}

function say(line: Spoken | null): void {
  if (!line) return;
  set({ lines: [line], kidText: null, kidShape: null });
  speak(line.text, line.audio_ref);
}

// ---------- Lượt của bé ----------

export async function sendTurn(turn: KidTurn): Promise<void> {
  if (now().busy) return;
  await deliver(turn, crypto.randomUUID());
}

/** Server nhắn "vẫn còn đây" mỗi 5 giây trong lúc Bơ nghĩ; lâu hơn mức này mà im thì mạng đã rớt. */
const QUIET_MS = 20_000;
let live: ReturnType<typeof watchdog> | null = null;

/** Gửi lại dùng đúng `client_turn_id` cũ, nên server không tính bé nói hai lần. */
async function deliver(turn: KidTurn, id: string): Promise<void> {
  const { session, lines: before, hint, kidShape } = now();
  if (!session) return;
  stopSpeaking();
  // Bé im lặng: câu hỏi và cách trả lời đang có trên màn phải còn nguyên, Bơ chỉ nhắc thêm
  const silent = turn.kind === "silence";
  const kept = silent ? before.slice(-1) : [];
  const said: Spoken[] = [];
  const drew = turn.kind === "widget";
  set({
    busy: "turn", problem: null, hint: silent ? hint : null, lines: kept,
    kidText: turn.kind === "utterance" ? turn.text : "says" in turn ? turn.says : null, kidShape: drew ? turn.widget : kidShape,
    ...(!silent && { fresh: null }),
  });
  const line = (live = watchdog(QUIET_MS));
  if (turn.kind === "audio") hum();
  try {
    const response = await openStream(`/sessions/${session.session_id}/turn`, encode(turn, id), line);
    let finished = false;
    for await (const { event, data } of readSse(response.body!, line.extend)) {
      if (line !== live) return; // bé đã bấm nghỉ
      if (event === "transcript") set({ kidText: (data as { masked_text: string }).masked_text || null });
      else if (event === "sentence") {
        said.push(spoken.parse(data));
        set({ lines: [...kept, ...said] });
      } else if (event === "audio") {
        const { idx, audio_ref, b64 } = data as { idx: number; audio_ref?: string; b64?: string };
        flush(said, idx);
        const text = said[idx]?.text ?? "";
        spokenUpTo = idx + 1;
        if (b64) speakBase64(text, b64);
        else speak(text, audio_ref);
      } else if (event === "truth_card") {
        const card = truthCard.parse(data);
        set({ card, lastCard: card });
      } else if (event === "error") {
        const { code, message } = data as { code?: string; message?: string };
        throw new ApiError(code === "INVALID_PHASE" ? code : "TURN_FAILED", message ?? "");
      } else if (event === "done") {
        flush(said, said.length);
        const done = doneEvent.parse(data);
        finished = true;
        move(done, {
          notebook: done.notebook, fresh: newest(now().notebook, done.notebook) ?? now().fresh, boAction: done.action, hint: done.ui_hint ?? (silent ? hint : null), ...settle(done.quiz?.items),
          ...(!drew && !["NUDGE", "ASK_REPEAT"].includes(done.action) && { kidShape: null }), // im lặng hay nghe chưa rõ: bé còn phải nói về hình
          ...(done.state === "PAUSED" && { card: null, exitCards: cards(now().card, done.more_cards) }),
        });
      }
    }
    if (!finished) throw new ApiError("OFFLINE", "");
    set({ busy: null });
  } catch (error) {
    if (line !== live) return;
    if (!said.length) set({ lines: before });
    await failed(line.signal.aborted ? new ApiError("OFFLINE", "") : error, () => deliver(turn, id));
  } finally {
    line.stop();
  }
}

const cards = (first: TruthCardData | null, more: TruthCardData[]) => [...(first ? [first] : []), ...more];

/** Điều Bơ vừa ghi nhớ: phần có lời dạy mới, hoặc phép tính mới Bơ tự làm theo lời dạy đó. */
export function newest(before: Note[], after: Note[]): Note | null {
  return after.find((n) => {
    const old = before.find((b) => b.ku_code === n.ku_code);
    return !!n.quote && (n.quote !== old?.quote || n.applied !== old.applied || n.display !== old.display);
  }) ?? null;
}

let spokenUpTo = 0;
/** Câu không kèm tiếng vẫn vào hàng đợi, để miệng Bơ và chữ cùng nhịp. */
function flush(said: Spoken[], until: number): void {
  for (; spokenUpTo < until; spokenUpTo++) speak(said[spokenUpTo]!.text);
}

function encode(turn: KidTurn, id: string): BodyInit {
  if (turn.kind !== "audio") return JSON.stringify({ client_turn_id: id, ...turn, says: undefined });
  const form = new FormData();
  form.set("client_turn_id", id);
  form.set("duration_ms", String(turn.clip.durationMs));
  form.set("audio", turn.clip.blob, "clip");
  return form;
}

async function openStream(path: string, body: BodyInit, line: ReturnType<typeof watchdog>): Promise<Response> {
  spokenUpTo = 0;
  for (let attempt = 0; ; attempt++) {
    try {
      return await request(path, { method: "POST", body, signal: line.signal });
    } catch (error) {
      // Lượt trước còn đang xử lý (mạng rớt giữa chừng): chờ rồi hỏi lại
      if (!(error instanceof ApiError && error.code === "TURN_IN_PROGRESS") || attempt >= 8) throw error;
      await wait(1200);
      line.extend();
    }
  }
}

async function failed(error: unknown, retry: () => Promise<void>): Promise<void> {
  set({ busy: null });
  const code = error instanceof ApiError ? error.code : "";
  if (["INVALID_PHASE", "SESSION_ENDED", "ALREADY_VERIFIED"].includes(code)) {
    await resync().catch(() => set({ problem: { message: "offline", retry: resync } }));
    return;
  }
  if (!(error instanceof ApiError)) console.error(error);
  const kinds: Record<string, string> = { CLIP_TOO_SHORT: "tooShort", CLIP_TOO_LARGE: "tooLong", RATE_LIMITED: "slowDown", UNAUTHENTICATED: "signedOut" };
  const kind = kinds[code];
  set({ problem: { message: kind ?? (code === "OFFLINE" ? "offline" : "oops"), retry: kind && kind !== "slowDown" ? undefined : retry } });
}

async function action(run: (path: string) => Promise<void>): Promise<void> {
  const { session, busy } = now();
  if (!session || busy) return;
  stopSpeaking();
  set({ busy: "action", problem: null, hint: null });
  try {
    await run(`/sessions/${session.session_id}`);
    set({ busy: null });
  } catch (error) {
    await failed(error, () => action(run));
  }
}

// ---------- Nút bấm ----------

type EventName = "ack_truth_card" | "skip_reinforce" | "close_hint" | "ack_quiz_card" | "skip_repair";

export const sendEvent = (event: EventName) =>
  action(async (path) => {
    const out = await post(eventResult, `${path}/event`, { event });
    move(out, { card: out.truth_card, ...settle(out.quiz?.items), ...(out.truth_card && { lastCard: out.truth_card }) });
    say(out.bo_reply);
  });

/** Mở Bí kíp xong, xem lại Bí kíp cùng Bơ xong, hoặc cho Bơ đi thi. */
export const sendTaught = (event: "start_teaching" | "close_rule" | "start_exam") =>
  action(async (path) => {
    const out = await post(taught, `${path}/event`, { event });
    move(out, {
      card: out.truth_card, lastCard: out.truth_card, notebook: out.notebook, fresh: null, kidText: null, kidShape: null,
      ...(out.bo_lines.length && { lines: out.bo_lines }), boAction: out.fake_fact ? "FAKE_FACT" : null,
    });
    out.bo_lines.forEach((l) => speak(l.text, l.audio_ref));
  });

export const retake = () =>
  action(async (path) => {
    const out = await post(quizOpened, `${path}/retake`);
    set({ session: { ...now().session!, summary: null } });
    move(out, { items: out.items, settled: null, lastCard: null });
    say(out.bo_reply ?? null);
    explainCurrent();
  });

export const openQuiz = () =>
  action(async (path) => {
    const out = await post(quizOpened, `${path}/quiz`);
    move(out, { kidText: null, kidShape: null, items: out.items, settled: null, lastCard: null });
    explainCurrent();
  });

export const judge = (item: QuizItemData, signal: "correct" | "wrong" | "skipped") =>
  action(async (path) => {
    const out = await post(verified, `${path}/quiz/${item.item_id}/verify`, { signal });
    const items = now().items.map((i) => (i.item_id === out.item.item_id ? out.item : i));
    move(out, { items, card: out.truth_card, lastCard: out.truth_card, settled: out.item.resolved ? out.item : null });
    say(out.bo_reply);
  });

export function nextItem(): void {
  stopSpeaking();
  set({ settled: null, lastCard: null });
  explainCurrent();
}

function explainCurrent(): void {
  const item = currentItem(now());
  if (!item) return;
  const text = item.bo_answer.explanation;
  set({ lines: [{ text }], kidText: null, fresh: null });
  speakBlob(text, voiceOf(now().session!.session_id, item.item_id));
}

export const currentItem = (s: Pick<Learn, "items">) => s.items.find((i) => !i.resolved) ?? null;

/** Danh sách câu mới từ server. Câu đang làm vừa khép thì còn nằm trên màn để bé xem đáp án đúng. */
function settle(items: QuizItemData[] | undefined): Partial<Learn> {
  const before = currentItem(now());
  return items ? { items, settled: items.find((i) => i.item_id === before?.item_id && i.resolved) ?? null } : {};
}

export const forgetNote = (ku_code: string) =>
  action(async (path) => {
    const out = await patch(forgotten, `${path}/memory/${ku_code}`, { action: "forget" });
    set({ notebook: out.notebook });
    say(out.bo_reply);
  });

// ---------- Kết thúc ----------

export type Finished = { session: string; summary: Summary; concept: string; nickname: string };

export const finish = (then: () => void) =>
  action(async (path) => {
    const out = await post(ended, `${path}/end`, { reason: "completed" });
    const { session } = now();
    if (!out.summary || !session) return;
    const finished: Finished = { session: session.session_id, summary: out.summary, concept: session.concept.name, nickname: session.nickname };
    sessionStorage.setItem(DONE, JSON.stringify(finished));
    then();
  });

export const readFinished = (): Finished | null => JSON.parse(sessionStorage.getItem(DONE) ?? "null");

/** Nghỉ được cả khi Bơ đang nghĩ: mạng chậm thì bé càng cần lối ra. Lượt đang gửi vẫn được server ghi trọn vẹn. */
export function takeBreak(): Promise<void> {
  if (now().busy === "turn") {
    const line = live;
    live = null;
    line?.abort();
    set({ busy: null });
  }
  return leave();
}

const leave = () =>
  action(async (path) => {
    const { session, settled } = now();
    // Bé đang nhìn đáp án Bơ chọn mà nghỉ: báo server để câu sai của Bơ được đính chính ngay
    const seen = session?.phase_step === "QUIZ_VERIFY" && !settled ? currentItem(now())?.item_id : undefined;
    const out = await post(ended, `${path}/end`, { reason: "user_exit", quiz_item_id: seen });
    move({ state: out.state, phase_step: "NONE" }, { card: null, exitCards: cards(out.truth_card, out.more_cards) });
  });

/** Đóng tab: báo server tạm dừng. `keepalive` gửi được cả header đăng nhập, `sendBeacon` thì không. */
export function pauseOnLeave(): void {
  const { session } = now();
  if (!session || ["PAUSED", "SAFETY_PAUSED", "ABORTED", "SUMMARY"].includes(session.state)) return;
  request(`/sessions/${session.session_id}/end`, {
    method: "POST", keepalive: true, body: JSON.stringify({ reason: "user_exit" }),
  }).catch(() => {});
}

/** Không dừng tiếng ở đây: màn kế tiếp (Tổng kết) có thể đã bắt đầu nói. */
export const resetLearn = () => set(EMPTY, true);
