"use client";

import { useTalk } from "@/lib/audio";
import { getAuth } from "@/lib/auth";
import { useChat } from "@/lib/chat";
import { Bo, type Mood } from "../bo/Bo";

/** Nét mặt theo điều vừa xảy ra (kế hoạch §11.10.4). Không nét mặt nào buồn hay giận bé. */
const AFTER: Record<string, Mood> = {
  tra_loi: "talking", giu_y: "proud", nhan_sai: "happy", chua_biet: "confused", quen: "confused", ghi_nho: "happy", doi_chieu: "detective", tro_chuyen: "talking", an_toan: "idle",
};
const STAYS = ["giu_y", "chua_biet", "quen", "doi_chieu"]; // nói xong vẫn giữ nét mặt đó để bé hiểu Bơ đang chờ gì

export function ChatBo({ listening, className }: { listening?: boolean; className?: string }) {
  const { busy, stance, problem } = useChat();
  const talking = useTalk((s) => s.talking);
  const level = useTalk((s) => s.level);
  const mood: Mood = problem ? "sleepy" : busy ? "thinking" : stance && (talking || (!listening && STAYS.includes(stance))) ? (AFTER[stance] ?? "talking") : listening ? "listening" : "idle";
  return <Bo mood={mood} wears={getAuth()?.profile.wears} talk={level} className={className} />;
}
