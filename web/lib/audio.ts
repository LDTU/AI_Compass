/**
 * Hàng đợi tiếng của Bơ. Mỗi câu luôn có chữ; tiếng có thể thiếu (chưa dựng, lỗi, tắt tiếng) thì hàng đợi
 * giữ nhịp theo thời gian đọc ước lượng để biểu cảm của Bơ vẫn khớp.
 */
import { create } from "zustand";
import { voiceOf } from "./api";

type Item = { text: string; src: Promise<string | undefined> };

/** Độ mở miệng 0..1 và cờ "đang nói", tách khỏi store phiên học vì đổi ~30 lần/giây. */
export const useTalk = create<{ talking: boolean; current: string | null; level: number; muted: boolean }>(() => ({
  talking: false, current: null, level: 0, muted: false,
}));

const SILENCE = "data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEARKwAAIhYAQACABAAZGF0YQAAAAA=";
let element: HTMLAudioElement | null = null;
let analyser: AnalyserNode | null = null;
let context: AudioContext | null = null;
let queue: Item[] = [];
let running = false;
let stops = 0;
let stopCurrent: (() => void) | null = null;
let manifest: Promise<Record<string, string>> | null = null;

/** Gọi trong lúc xử lý một cú chạm: trình duyệt chỉ cho phát tiếng sau đó. */
export function unlockAudio(): void {
  if (element || typeof Audio === "undefined") return;
  element = new Audio(SILENCE);
  element.play().catch(() => {});
  try {
    context = new AudioContext();
    analyser = context.createAnalyser();
    analyser.fftSize = 512;
    context.createMediaElementSource(element).connect(analyser);
    analyser.connect(context.destination);
  } catch {
    analyser = null; // không đo được biên độ thì miệng Bơ mở theo nhịp
  }
}

let session = "";
/** Phiên đang học: tiếng của bài giáo viên soạn được máy chủ đọc theo phiên. */
export const voiceSession = (id: string) => { session = id; };

/** Câu của bài giáo viên soạn: mã trong `ref` có `gv` + 8 ký tự hex, không có file dựng sẵn. */
const UPLOADED = /([\w-]*[_-]gv[0-9a-f]{8}\w*)(?:\.mp3)?$/;
const urlOf = (blob: Promise<Blob>) => blob.then((b) => (b.size ? URL.createObjectURL(b) : undefined), () => undefined);

/** Chỉ tải file đã dựng (scripts/build_stock_tts.py ghi manifest), tránh 404 cho câu chưa có tiếng. */
async function resolve(ref: string | null | undefined): Promise<string | undefined> {
  if (!ref) return undefined;
  const line = UPLOADED.exec(ref)?.[1];
  if (line) return session ? urlOf(voiceOf(session, line)) : undefined;
  manifest ??= fetch("/audio/manifest.json")
    .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
    .catch(() => { manifest = null; return {}; }); // mạng rớt một lần không được làm Bơ im cả buổi
  const hash = (await manifest)[ref];
  return hash && `${ref}?v=${hash.slice(0, 8)}`; // câu dựng lại thì đổi địa chỉ, máy bé không phát bản cũ
}

export function speak(text: string, ref?: string | null): void {
  queue.push({ text, src: resolve(ref) });
  void run();
}

const HUMS = 8; // FILLER_01…08 trong content/stock_lines.yaml
/** "Để Bơ nghĩ xíu…" trong lúc nghe và nghĩ. Chỉ có tiếng, chữ trên màn là "Bơ đang nghĩ…". Bơ trả lời ngay thì thôi. */
export function hum(): void {
  const before = stops;
  const src = resolve(`/audio/stock/bo_v1/FILLER_0${1 + Math.floor(Math.random() * HUMS)}.mp3`);
  setTimeout(async () => {
    if ((await src) && before === stops && !running && !useTalk.getState().muted) {
      queue.push({ text: "", src });
      void run();
    }
  }, 700);
}

export function speakBlob(text: string, blob: Promise<Blob>): void {
  queue.push({ text, src: urlOf(blob) });
  void run();
}

export function speakBase64(text: string, b64: string): void {
  speakBlob(text, Promise.resolve(new Blob([Uint8Array.from(atob(b64), (c) => c.charCodeAt(0))], { type: "audio/mpeg" })));
}

export function stopSpeaking(): void {
  queue = [];
  stops++;
  stopCurrent?.();
}

export function setMuted(muted: boolean): void {
  useTalk.setState({ muted });
  if (element) element.muted = muted;
}

export const readingMs = (text: string) => Math.min(6000, 500 + text.length * 48);

async function run(): Promise<void> {
  if (running) return;
  running = true;
  useTalk.setState({ talking: true });
  for (let item = queue.shift(); item; item = queue.shift()) {
    const before = stops;
    const src = await item.src;
    if (before !== stops) continue; // bé đã chen vào trong lúc tải tiếng
    useTalk.setState({ current: item.text });
    await play(item.text, src);
  }
  running = false;
  useTalk.setState({ talking: false, current: null, level: 0 });
}

function play(text: string, src: string | undefined): Promise<void> {
  return new Promise((done) => {
    const started = performance.now();
    let frame = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let finished = false;
    const finish = () => {
      if (finished) return;
      finished = true;
      cancelAnimationFrame(frame);
      clearTimeout(timer);
      stopCurrent = null;
      if (element) {
        element.onended = element.onerror = null;
        element.pause();
      }
      if (src?.startsWith("blob:")) URL.revokeObjectURL(src);
      done();
    };
    const byTimer = () => {
      if (finished || timer) return; // dừng giữa chừng cũng làm play() báo lỗi: không được đụng tới câu kế
      timer = setTimeout(finish, Math.max(0, readingMs(text) - (performance.now() - started)));
    };
    stopCurrent = finish;
    if (src && element) {
      void context?.resume();
      element.src = src;
      element.onended = finish;
      element.onerror = byTimer;
      element.play().catch(byTimer);
    } else byTimer();

    let last = 0;
    const tick = (now: number) => {
      frame = requestAnimationFrame(tick);
      if (now - last < 66) return;
      last = now;
      useTalk.setState({ level: src && element && !element.paused && analyser ? loudness(analyser) : beat(now) });
    };
    frame = requestAnimationFrame(tick);
  });
}

const beat = (now: number) => (Math.sin(now / 95) + 1) / 2;

function loudness(node: AnalyserNode): number {
  const samples = new Uint8Array(node.fftSize);
  node.getByteTimeDomainData(samples);
  let sum = 0;
  for (const s of samples) sum += ((s - 128) / 128) ** 2;
  const rms = Math.sqrt(sum / samples.length);
  return rms < 0.05 ? 0 : Math.min(1, rms * 4);
}
