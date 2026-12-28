/** Nghe rảnh tay lúc gọi cho Bơ: tự biết bé bắt đầu nói và nói xong. Chạy hết trên máy, chỉ đoạn có tiếng nói mới gửi đi. */
import { MAX_MS, startRecording, type Clip } from "./recorder";

const TICK_MS = 80;
const ECHO_MS = 300; // chờ đuôi tiếng Bơ ở loa tắt hẳn (§11.6.2)
const QUIET_MS = 1300; // trẻ 9 tuổi hay ngừng giữa câu để nghĩ
const PATIENCE_MS = 7000; // chưa nghe gì thì bỏ đoạn cũ, thu đoạn mới
const TRIES = 4; // khoảng nửa phút không ai nói thì tắt micro

export type Ear = { floor: number; loud: number; heard: boolean; quietFor: number; age: number };
export const freshEar = (floor = 0.06): Ear => ({ floor, loud: 0, heard: false, quietFor: 0, age: 0 });

/** Một nhịp nghe. `floor` là tiếng ồn nền của căn phòng, đo dần lúc chưa ai nói. */
export function listen(ear: Ear, level: number): { ear: Ear; verdict: "wait" | "done" | "nobody" } {
  const age = ear.age + TICK_MS;
  if (!ear.heard) {
    const loud = level > ear.floor + 0.12 ? ear.loud + 1 : 0;
    const floor = loud ? ear.floor : Math.min(0.4, ear.floor * 0.9 + level * 0.1);
    const heard = loud >= 2; // một tiếng cộc không tính là nói
    return { ear: { floor, loud, heard, quietFor: 0, age }, verdict: !heard && age >= PATIENCE_MS ? "nobody" : "wait" };
  }
  const quietFor = level < ear.floor + 0.07 ? ear.quietFor + TICK_MS : 0;
  return { ear: { ...ear, quietFor, age }, verdict: quietFor >= QUIET_MS || age >= MAX_MS - 300 ? "done" : "wait" };
}

type Handlers = { onLevel: (level: number, heard: boolean) => void; onClip: (clip: Clip) => void; onNobody: () => void; onDenied: () => void };

/** Mở micro và nghe một câu. Trả về hàm dừng. */
export function hearOnce({ onLevel, onClip, onNobody, onDenied }: Handlers): () => void {
  let stopped = false;
  let clear = () => {};
  const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

  void (async () => {
    await wait(ECHO_MS);
    let floor: number | undefined;
    for (let i = 0; i < TRIES && !stopped; i++) {
      let recording;
      try {
        recording = await startRecording();
      } catch {
        if (!stopped) onDenied();
        return;
      }
      if (stopped) return recording.cancel();
      const { cancel, level, stop } = recording;
      clear = cancel;
      let ear = freshEar(floor);
      for (;;) {
        await wait(TICK_MS);
        if (stopped) return;
        const now = level();
        const step = listen(ear, now);
        ear = step.ear;
        onLevel(now, ear.heard);
        if (step.verdict === "wait") continue;
        clear = () => {};
        if (step.verdict === "done") {
          const clip = await stop();
          if (!stopped) onClip(clip);
          return;
        }
        cancel();
        floor = ear.floor;
        break;
      }
    }
    if (!stopped) onNobody();
  })();
  return () => { stopped = true; clear(); };
}
