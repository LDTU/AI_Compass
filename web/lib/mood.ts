import type { Mood } from "@/components/bo/Bo";

export type MoodInput = {
  state: string;
  step: string;
  action: string | null;
  hint: string | null;
  attending: boolean; // bé đang giữ nút nói hoặc đang gõ
  waiting: boolean;
  talking: boolean;
  broken: boolean;
  celebrate: boolean; // một mục Sổ tay vừa thành "Bơ đã hiểu"
};

/** Bảng §14.7.2: trạng thái → biểu cảm. Không biểu cảm nào buồn hay giận bé. */
export function moodOf(m: MoodInput): Mood {
  if (m.state === "SAFETY_PAUSED") return "idle"; // yên tĩnh, không diễn vui
  if (m.broken) return "sleepy";
  if (m.attending) return "listening";
  if (m.waiting) return "thinking";
  if (m.celebrate) return "happy";
  if (m.state === "SUMMARY") return "proud";
  if (m.step === "CHALLENGE_ACTIVE") return m.action === "FAKE_FACT" && m.talking ? "proud" : "detective";
  if (m.step === "QUIZ_REPAIR") return "confused";
  if (m.action === "ECHO_CHECK" && !m.talking) return "confused";
  return m.talking ? "talking" : "idle";
}
