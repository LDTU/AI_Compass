import { describe, expect, it } from "vitest";
import { byWork, niceTop, split } from "@/lib/admin";
import { dayOf } from "@/lib/chat";
import { freshEar, listen } from "@/lib/hands-free";

/** Chạy một dãy âm lượng, mỗi số là một nhịp 80 ms; trả về kết luận đầu tiên và số nhịp đã nghe. */
function hear(levels: number[], floor?: number) {
  let ear = freshEar(floor);
  for (const [i, level] of levels.entries()) {
    const step = listen(ear, level);
    ear = step.ear;
    if (step.verdict !== "wait") return { verdict: step.verdict, ticks: i + 1, heard: ear.heard };
  }
  return { verdict: "wait", ticks: levels.length, heard: ear.heard };
}
const of = (ticks: number, level: number) => Array<number>(ticks).fill(level);

describe("nghe rảnh tay", () => {
  it("bé nói rồi im khoảng một giây rưỡi thì gửi", () => {
    const { verdict, ticks } = hear([...of(5, 0.03), ...of(20, 0.6), ...of(40, 0.03)]);
    expect(verdict).toBe("done");
    expect(ticks - 25).toBeGreaterThanOrEqual(16);
    expect(ticks - 25).toBeLessThanOrEqual(18);
  });
  it("ngừng một nhịp giữa câu để nghĩ thì chưa cắt lời", () => {
    expect(hear([...of(10, 0.5), ...of(12, 0.03), ...of(10, 0.5)]).verdict).toBe("wait");
  });
  it("phòng ồn đều hoặc một tiếng cộc không phải là bé nói", () => {
    expect(hear(of(200, 0.15))).toMatchObject({ verdict: "nobody", heard: false });
    expect(hear([...of(5, 0.03), 0.9, ...of(200, 0.03)])).toMatchObject({ verdict: "nobody", heard: false });
  });
  it("nói mãi không nghỉ thì gửi trước khi chạm giới hạn 15 giây", () => {
    const { verdict, ticks } = hear(of(400, 0.6));
    expect(verdict).toBe("done");
    expect(ticks * 80).toBeLessThan(15_000);
  });
});

describe("chi phí", () => {
  it("mỗi khoản vào đúng một nhóm, không mất đồng nào", () => {
    const parts = split({ bo_chat: 5, analyzer: 2, bo_speaker: 3, stt: 0, tts: 1, content_authoring: 7 });
    expect(parts.map((p) => p.vnd)).toEqual([5, 5, 7, 1]);
  });
  it("chia tiền theo việc, và ra trung bình mỗi buổi, mỗi lượt, mỗi bài", () => {
    const row = (component: string, cost_vnd: number, calls = 1) => ({ component, model_or_provider: "m", calls, tokens_in: 0, tokens_out: 0, errors: 0, latency_ms: null, cost_vnd });
    const works = byWork({ by_model: [row("bo_chat", 10, 5), row("analyzer", 20), row("bo_speaker", 10), row("content_authoring", 50), row("content_review", 10)], units: { chat: 5, lesson: 3, authoring: 0 } });
    expect(works.map((w) => [w.id, w.vnd, w.share, w.each])).toEqual([["chat", 10, 0.1, 2], ["lesson", 30, 0.3, 10], ["authoring", 60, 0.6, null]]);
    expect(byWork({ by_model: [], units: { chat: 0, lesson: 0, authoring: 0 } })).toEqual([]);
  });
  it("trục luôn cao hơn cột cao nhất và là số tròn", () => {
    for (const [max, top] of [[0, 1], [0.7, 1], [3, 4], [41, 50], [2600, 4000], [9100, 10_000]] as const) expect(niceTop(max)).toBeCloseTo(top);
  });
});

it("ngày học đọc theo kiểu Việt Nam", () => expect(dayOf("2026-12-05")).toBe("5/12"));
