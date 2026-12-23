/** Trạng thái màn học. Server là nguồn sự thật: mỗi phản hồi ghi đè `state`, `phase_step`, Sổ tay và câu quiz. */
import { create } from "zustand";
import { speak, speakBase64, stopSpeaking } from "./audio";
import { ApiError, get, patch, post, request } from "./api";
import {
  doneEvent, ended, eventResult, forgotten, quizOpened, session as sessionSchema, spoken, truthCard, verified,
  type Note, type QuizItemData, type Session, type Spoken, type Summary, type TruthCardData,
} from "./schemas";
import { readSse } from "./sse";
import type { Clip } from "./recorder";

export type KidTurn =
  | { kind: "utterance"; text: string }
  | { kind: "widget"; widget: { parts: number; shaded: number } }
  | { kind: "silence" }
  | { kind: "audio"; clip: Clip };

type Problem = { message: string; retry?: () => Promise<void> };

type Learn = {
  session: Session | null;
  notebook: Note[];
  /** Những câu Bơ đang hiện trong bong bóng */
  lines: Spoken[];
  kidText: string | null;
  boAction: string | null;
  hint: string | null;
  card: TruthCardData | null;
  /** Thanh phân số bé cần tô để chốt lại Thẻ vừa xem */
  cardWidget: TruthCardData["reinforce_widget"];
  items: QuizItemData[];
  /** Câu vừa chấm xong, giữ trên màn cho tới khi bé bấm sang câu kế */
  settled: QuizItemData | null;
  /** Thẻ phải hiện khi bé nghỉ lúc câu sai của Bơ chưa được đính chính */
  exitCard: TruthCardData | null;
  busy: "turn" | "action" | null;
  problem: Problem | null;
};

const EMPTY: Learn = {
  session: null, notebook: [], lines: [], kidText: null, boAction: null, hint: null, card: null, cardWidget: null, items: [], settled: null, exitCard: null,
  busy: null, problem: null,
};

export const useLearn = create<Learn>(() => EMPTY);
const set = useLearn.setState;
const now = useLearn.getState;
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

// ---------- Mở phiên ----------

export type OpenOptions = { concept_code: string; input_mode?: "voice_ptt" | "text"; replace_paused?: boolean; demo?: boolean };

export async function openSession(options: OpenOptions): Promise<void> {
  stopSpeaking();
  adopt(await post(sessionSchema, "/sessions", options));
  const { session, lines, card } = now();
  if (card || session?.state === "SUMMARY") return;
  lines.forEach((l) => speak(l.text, l.audio_ref));
}

function adopt(s: Session): void {
  set({
    ...EMPTY,
    session: s,
    notebook: s.notebook,
    lines: s.bo_lines.length ? s.bo_lines : s.state === "WARMUP" ? [s.opening] : [],
    boAction: s.phase_step === "CHALLENGE_ACTIVE" ? "FAKE_FACT" : null,
    card: s.truth_card && ["TRUTH_CARD", "QUIZ_CARD"].includes(s.phase_step) ? s.truth_card : null,
    cardWidget: s.truth_card?.reinforce_widget ?? null,
    items: s.quiz?.items ?? [],
  });
}

async function resync(): Promise<void> {
  const { session } = now();
  if (session) adopt(await get(sessionSchema, `/sessions/${session.session_id}`));
}

function move(state: Session["state"], phase_step: string, extra: Partial<Learn> = {}): void {
  const { session } = now();
  if (session) set({ session: { ...session, state, phase_step }, ...extra });
}

function say(line: Spoken | null): void {
  if (!line) return;
  set({ lines: [line], kidText: null });
  speak(line.text, line.audio_ref);
}

// ---------- Lượt của bé ----------

export async function sendTurn(turn: KidTurn): Promise<void> {
  if (now().busy) return;
  await deliver(turn, crypto.randomUUID());
}

/** Gửi lại dùng đúng `client_turn_id` cũ, nên server không tính bé nói hai lần. */
async function deliver(turn: KidTurn, id: string): Promise<void> {
  const { session } = now();
  if (!session) return;
  stopSpeaking();
  set({ busy: "turn", problem: null, hint: null, kidText: turn.kind === "utterance" ? turn.text : null });
  try {
    const response = await openStream(`/sessions/${session.session_id}/turn`, encode(turn, id));
    let finished = false;
    let first = true;
    const said: Spoken[] = [];
    for await (const { event, data } of readSse(response.body!)) {
      if (event === "transcript") set({ kidText: (data as { masked_text: string }).masked_text || null });
      else if (event === "sentence") {
        if (first) set({ lines: [] });
        first = false;
        const line = spoken.parse(data);
        said.push(line);
        set({ lines: [...said] });
      } else if (event === "audio") {
        const { idx, audio_ref, b64 } = data as { idx: number; audio_ref?: string; b64?: string };
        flush(said, idx);
        const text = said[idx]?.text ?? "";
        spokenUpTo = idx + 1;
        if (b64) speakBase64(text, b64);
        else speak(text, audio_ref);
      } else if (event === "truth_card") {
        const card = truthCard.parse(data);
        set({ card, cardWidget: card.reinforce_widget });
      }
      else if (event === "error") {
        const { code, message } = data as { code?: string; message?: string };
        throw new ApiError(code === "INVALID_PHASE" ? code : "TURN_FAILED", message ?? "");
      }
      else if (event === "done") {
        flush(said, said.length);
        const done = doneEvent.parse(data);
        finished = true;
        move(done.state, done.phase_step, { notebook: done.notebook, hint: done.ui_hint, boAction: done.action });
        if (done.quiz_next === "next_item" || done.quiz_next === "summary") settleCurrent();
      }
    }
    if (!finished) throw new ApiError("OFFLINE", "");
    set({ busy: null });
  } catch (error) {
    await failed(error, () => deliver(turn, id));
  }
}

let spokenUpTo = 0;
/** Câu không kèm tiếng vẫn vào hàng đợi, để miệng Bơ và chữ cùng nhịp. */
function flush(said: Spoken[], until: number): void {
  for (; spokenUpTo < until; spokenUpTo++) speak(said[spokenUpTo]!.text);
}

function encode(turn: KidTurn, id: string): BodyInit {
  if (turn.kind !== "audio") return JSON.stringify({ client_turn_id: id, ...turn });
  const form = new FormData();
  form.set("client_turn_id", id);
  form.set("duration_ms", String(turn.clip.durationMs));
  form.set("audio", turn.clip.blob, "clip");
  return form;
}

async function openStream(path: string, body: BodyInit): Promise<Response> {
  spokenUpTo = 0;
  for (let attempt = 0; ; attempt++) {
    try {
      return await request(path, { method: "POST", body });
    } catch (error) {
      // Lượt trước còn đang xử lý (mạng rớt giữa chừng): chờ rồi hỏi lại
      if (!(error instanceof ApiError && error.code === "TURN_IN_PROGRESS") || attempt >= 8) throw error;
      await wait(1200);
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
  set({ problem: { message: kind ?? (code === "OFFLINE" ? "offline" : "oops"), retry: kind ? undefined : retry } });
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
    const before = currentItem(now());
    const out = await post(eventResult, `${path}/event`, { event });
    const settled = out.quiz && before ? (out.quiz.items.find((i) => i.item_id === before.item_id && i.resolved) ?? null) : null;
    move(out.state, out.phase_step, { card: out.truth_card, items: out.quiz?.items ?? now().items, settled });
    say(out.bo_reply);
  });

export const openQuiz = () =>
  action(async (path) => {
    const out = await post(quizOpened, `${path}/quiz`);
    move(out.state, out.phase_step, { items: out.items, settled: null, lines: [], kidText: null });
    explainCurrent();
  });

export const judge = (item: QuizItemData, signal: "correct" | "wrong" | "skipped") =>
  action(async (path) => {
    const out = await post(verified, `${path}/quiz/${item.item_id}/verify`, { signal });
    const items = now().items.map((i) => (i.item_id === out.item.item_id ? out.item : i));
    if (out.truth_card) set({ cardWidget: out.truth_card.reinforce_widget });
    move(out.state, out.phase_step, { items, card: out.truth_card, settled: out.item.resolved ? out.item : null });
    say(out.bo_reply);
  });

export function nextItem(): void {
  stopSpeaking();
  set({ settled: null, lines: [], kidText: null });
  explainCurrent();
}

function explainCurrent(): void {
  const item = currentItem(now());
  if (item) say({ text: item.bo_answer.explanation });
}

export const currentItem = (s: Pick<Learn, "items">) => s.items.find((i) => !i.resolved) ?? null;

function settleCurrent(): void {
  const item = currentItem(now());
  if (!item) return;
  const resolved = { ...item, resolved: true };
  set({ items: now().items.map((i) => (i === item ? resolved : i)), settled: resolved });
}

export const forgetNote = (ku_code: string) =>
  action(async (path) => {
    const out = await patch(forgotten, `${path}/memory/${ku_code}`, { action: "forget" });
    set({ notebook: out.notebook });
    say(out.bo_reply);
  });

// ---------- Kết thúc ----------

const DONE_KEY = "hta.done";
export type Finished = { summary: Summary; concept: string; nickname: string };

export async function finish(): Promise<boolean> {
  let ok = false;
  await action(async (path) => {
    const out = await post(ended, `${path}/end`, { reason: "completed" });
    const { session } = now();
    if (!out.summary || !session) return;
    const finished: Finished = { summary: out.summary, concept: session.concept.name, nickname: session.nickname };
    sessionStorage.setItem(DONE_KEY, JSON.stringify(finished));
    ok = true;
  });
  return ok;
}

export const readFinished = (): Finished | null => JSON.parse(sessionStorage.getItem(DONE_KEY) ?? "null");

export const takeBreak = () =>
  action(async (path) => {
    const out = await post(ended, `${path}/end`, { reason: "user_exit" });
    move(out.state, "NONE", { card: null, exitCard: out.truth_card });
  });

/** Đóng tab: báo server tạm dừng. `keepalive` gửi được cả header đăng nhập, `sendBeacon` thì không. */
export function pauseOnLeave(): void {
  const { session } = now();
  if (!session || ["PAUSED", "SAFETY_PAUSED", "ABORTED", "SUMMARY"].includes(session.state)) return;
  request(`/sessions/${session.session_id}/end`, {
    method: "POST", keepalive: true, body: JSON.stringify({ reason: "user_exit" }),
  }).catch(() => {});
}

export const resetLearn = () => {
  stopSpeaking();
  set(EMPTY, true);
};
