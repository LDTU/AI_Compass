/** Trò chuyện với Bơ (kế hoạch §11.10): dữ liệu và việc gửi nhận. */
import * as z from "zod/mini";
import { create } from "zustand";
import { ApiError, get, post, request } from "./api";
import { hum, speakBlob, stopSpeaking } from "./audio";
import type { Clip } from "./recorder";
import { truthCard, type TruthCardData } from "./schemas";

const memoryNote = z.object({
  id: z.string(),
  source: z.enum(["lesson", "chat"]),
  topic: z.string(),
  content: z.string(),
  status: z.enum(["verified", "checked", "unverified"]),
  level: z.enum(["nho_ro", "mang_mang", "quen"]),
  strength: z.number(), // 0–100
  days: z.number(), // số ngày chưa ôn
  learned_on: z.string(),
  reviews: z.number(),
});
export type MemoryNote = z.infer<typeof memoryNote>;

const memory = z.object({ notes: z.array(memoryNote), total: z.number(), sure: z.number(), longest_days: z.number() });
export type Memory = z.infer<typeof memory>;

const message = z.object({
  id: z.string(),
  speaker: z.enum(["kid", "bo", "card"]),
  text: z.nullable(z.string()),
  card: z.nullable(truthCard),
  note: z.nullable(memoryNote),
  stance: z.nullable(z.string()),
});
export type Message = z.infer<typeof message>;

const opened = z.object({ messages: z.array(message), owed_card: z.nullable(truthCard), memory, voice: z.boolean() });
const replied = z.object({
  heard: z.object({ id: z.string(), text: z.string() }),
  messages: z.array(message),
  stance: z.string(),
  learned: z.nullable(memoryNote),
  memory,
  closed: z.nullable(z.enum(["limit", "safety"])),
});
const left = z.object({ owed_card: z.nullable(truthCard) });

type Saying = { text: string; note_id?: string } | { clip: Clip };
type Chat = {
  ready: boolean;
  voice: boolean; // bố mẹ và bé đã đồng ý dùng giọng nói chưa
  messages: Message[];
  memory: Memory;
  stance: string | null; // Bơ đang ở thế nào sau lượt vừa rồi: đổi nét mặt và nút gợi ý
  learned: MemoryNote | null;
  owed: TruthCardData | null; // câu Bơ nói sai lần trước chưa có thẻ
  busy: boolean;
  closed: "limit" | "safety" | null;
  problem: { text: string | null; retry?: () => void; parent?: boolean } | null; // text null: mất mạng; parent: phải nhờ bố mẹ
};
const EMPTY: Chat = { ready: false, voice: false, messages: [], memory: { notes: [], total: 0, sure: 0, longest_days: 0 }, stance: null, learned: null, owed: null, busy: false, closed: null, problem: null };
export const useChat = create<Chat>(() => EMPTY);
const set = useChat.setState;

const words = (error: unknown) => (error instanceof ApiError && error.code !== "OFFLINE" ? error.message : null);

/** Thiếu đồng ý thì thử lại cũng vậy, phải nhờ bố mẹ. */
function problem(error: unknown, retry: () => void): Chat["problem"] {
  const parent = error instanceof ApiError && error.code === "CONSENT_REQUIRED";
  return { text: words(error), parent, retry: parent ? undefined : retry };
}

export async function openChat(): Promise<void> {
  set(EMPTY);
  try {
    const { messages, owed_card, memory, voice } = await get(opened, "/chat");
    set({ ready: true, voice, messages, memory, owed: owed_card });
  } catch (error) {
    set({ problem: problem(error, () => void openChat()) });
  }
}

const mine = (id: string, text: string): Message => ({ id, speaker: "kid", text, card: null, note: null, stance: null });

/** Gửi lại dùng đúng `client_id` cũ, nên mạng rớt giữa chừng thì server không tính bé nói hai lần. */
export async function sayToBo(saying: Saying, client_id = crypto.randomUUID()): Promise<void> {
  if (useChat.getState().busy) return;
  stopSpeaking();
  const before = useChat.getState().messages.filter((m) => m.id !== client_id);
  set({ busy: true, problem: null, learned: null, messages: "text" in saying ? [...before, mine(client_id, saying.text)] : before });
  if ("clip" in saying) hum();
  try {
    const response = await request("/chat/turn", { method: "POST", body: body(saying, client_id) });
    const { heard, messages, ...rest } = replied.parse(await response.json());
    for (const m of messages) if (m.speaker === "bo" && m.text) speakBlob(m.text, request(`/chat/voice/${m.id}`).then((r) => r.blob()));
    set({ busy: false, messages: [...before, ...(heard.text ? [mine(heard.id, heard.text)] : []), ...messages], ...rest });
  } catch (error) {
    set({ busy: false, problem: problem(error, () => void sayToBo(saying, client_id)) });
  }
}

function body(saying: Saying, client_id: string): BodyInit {
  if (!("clip" in saying)) return JSON.stringify({ client_id, ...saying });
  const form = new FormData();
  form.set("client_id", client_id);
  form.set("duration_ms", String(saying.clip.durationMs));
  form.set("audio", saying.clip.blob, "clip");
  return form;
}

/** Rời trang: câu Bơ nói sai mà chưa đính chính thì trả về thẻ để cho bé xem trước khi đi. */
export async function leaveChat(): Promise<TruthCardData | null> {
  stopSpeaking();
  try {
    return (await post(left, "/chat/leave")).owed_card;
  } catch {
    return null; // mất mạng: lần mở sau server vẫn đưa thẻ
  }
}

const forgotten = z.object({ memory });
export async function forget(id: string): Promise<void> {
  try {
    const { memory } = forgotten.parse(await (await request(`/chat/notes/${id}`, { method: "DELETE" })).json());
    set((s) => ({ memory, learned: s.learned?.id === id ? null : s.learned }));
  } catch (error) {
    set({ problem: { text: words(error) } });
  }
}

/** "2026-12-20" → "20/12" */
export const dayOf = (iso: string) => iso.split("-").slice(1).reverse().map(Number).join("/");
