/** Ghi âm giữ-để-nói. GĐ2 thay bằng plugin native qua Capacitor, giữ nguyên giao diện này. */
export type Clip = { blob: Blob; durationMs: number; mime: string };
export type Recording = { stop: () => Promise<Clip>; cancel: () => void; level: () => number };

export const MIN_MS = 400;
export const MAX_MS = 15_000;
const MIMES = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus"];

export const canRecord = () =>
  typeof MediaRecorder !== "undefined" && !!navigator.mediaDevices?.getUserMedia && MIMES.some((m) => MediaRecorder.isTypeSupported(m));

export async function micPermission(): Promise<PermissionState | "unknown"> {
  try {
    return (await navigator.permissions.query({ name: "microphone" as PermissionName })).state;
  } catch {
    return "unknown"; // Safari cũ và Firefox không cho hỏi trước
  }
}

export async function startRecording(): Promise<Recording> {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
  });
  const mime = MIMES.find((m) => MediaRecorder.isTypeSupported(m)) ?? "";
  const recorder = new MediaRecorder(stream, { mimeType: mime, audioBitsPerSecond: 32_000 });
  const chunks: Blob[] = [];
  recorder.ondataavailable = (e) => chunks.push(e.data);

  const context = new AudioContext();
  const analyser = context.createAnalyser();
  analyser.fftSize = 256;
  context.createMediaStreamSource(stream).connect(analyser);
  const samples = new Uint8Array(analyser.fftSize);

  const release = () => {
    stream.getTracks().forEach((t) => t.stop()); // tắt đèn báo micro ngay khi thả tay
    void context.close();
  };
  const started = performance.now();
  recorder.start();
  return {
    level() {
      analyser.getByteTimeDomainData(samples);
      return Math.min(1, Math.max(...samples.map((s) => Math.abs(s - 128))) / 64);
    },
    stop: () =>
      new Promise((resolve) => {
        const durationMs = Math.round(performance.now() - started);
        recorder.onstop = () => {
          release();
          const type = mime.split(";")[0] ?? mime;
          resolve({ blob: new Blob(chunks, { type }), durationMs, mime: type });
        };
        recorder.stop();
      }),
    cancel() {
      recorder.onstop = null;
      if (recorder.state !== "inactive") recorder.stop();
      release();
    },
  };
}
