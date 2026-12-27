import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import { useState } from "react";
import { Bo, MOODS } from "@/components/bo/Bo";
import { FractionBar } from "@/components/learn/FractionBar";
import { LessonBar } from "@/components/learn/LessonBar";
import { Notebook } from "@/components/learn/Notebook";
import { PttFace, type PttState } from "@/components/learn/PttButton";
import { JudgeButtons, QuizSheet } from "@/components/learn/QuizPanel";
import { CardActions, TruthCard } from "@/components/learn/TruthCard";
import { Button, IconButton, Notice } from "@/components/ui/ui";
import type { QuizItemData } from "@/lib/schemas";

export default { title: "Màn của bé" } satisfies Meta;
type Story = StoryObj;
const nothing = () => {};
const sample = { card_code: "k", rule_text: "Hai phân số có cùng tử số: phân số có mẫu số lớn hơn thì bé hơn.", example_text: "1/3 < 1/2 vì chia 3 phần thì mỗi phần nhỏ hơn.", common_trap: "Mẫu số lớn hơn không có nghĩa là phân số lớn hơn.", source_ref: "SGK Toán 4", audio_ref: "", reinforce_widget: null };

export const ChinBieuCam: Story = {
  name: "Bơ: 9 biểu cảm",
  render: () => (
    <div className="grid grid-cols-3 gap-6 md:grid-cols-5">
      {MOODS.map((m) => <figure key={m} className="text-center font-semibold"><Bo mood={m} className="w-full" /><figcaption>{m}</figcaption></figure>)}
    </div>
  ),
};

function Talking() {
  const [level, setLevel] = useState(0.5);
  return (
    <label className="flex max-w-xs flex-col gap-2 font-semibold">
      <Bo mood="talking" talk={level} />
      Độ mở miệng
      <input type="range" min={0} max={1} step={0.05} value={level} onChange={(e) => setLevel(Number(e.target.value))} />
    </label>
  );
}
export const KhauHinh: Story = { name: "Bơ: khẩu hình", render: () => <Talking /> };

const PTT: PttState[] = ["ready", "opening", "recording", "too_short", "waiting", "bo_speaking", "disabled"];
export const NutNoi: Story = {
  name: "Nút nói: 6 trạng thái",
  render: () => <div className="flex flex-wrap gap-10 p-6">{PTT.map((s) => <PttFace key={s} state={s} level={0.6} progress={0.4} />)}</div>,
};

export const NutBam: Story = {
  name: "Nút",
  render: () => (
    <div className="flex max-w-md flex-col gap-4">
      <Button>Gặp Bơ!</Button>
      <Button tone="detective" icon="search">Bơ làm sai</Button>
      <Button tone="truth" icon="check">Đã xem xong</Button>
      <Button tone="paper">Nghỉ</Button>
      <Button isDisabled>Đang chờ</Button>
      <Button tone="quiet">Bỏ qua bước này</Button>
      <div className="flex gap-4"><IconButton name="keyboard" label="Gõ chữ" showLabel /><IconButton name="bar" label="Tô hình" showLabel /><IconButton name="notebook" label="Sổ tay Bơ, có phần Bơ mới hiểu" news /></div>
      <Notice>Thông tin thường</Notice>
      <Notice tone="warn">Ơ, mạng chập chờn rồi.</Notice>
    </div>
  ),
};

export const ThanhPhanSo: Story = { name: "Thanh phân số", render: () => <div className="max-w-md"><FractionBar parts={4} onSend={nothing} /></div> };
export const MuoiHaiPhan: Story = { name: "Thanh phân số: 12 phần trên máy 360 px", render: () => <div className="w-82"><FractionBar parts={12} onSend={nothing} /></div> };

export const TienTrinh: Story = {
  name: "Tiến trình buổi học",
  render: () => <div className="max-w-md">{(["WARMUP", "TEACHING", "CHALLENGE", "QUIZ", "SUMMARY"] as const).map((s) => <LessonBar key={s} state={s} />)}</div>,
};

export const SoTay: Story = {
  name: "Sổ tay Bơ",
  render: () => (
    <div className="paper-grid max-w-md p-4">
      <Notebook
        onForget={nothing}
        notes={[
          { ku_code: "a", title: "So sánh hai phân số cùng mẫu số", display: "bo_da_hieu", quote: "tử số lớn hơn thì lớn hơn", hint_text: "" },
          { ku_code: "b", title: "So sánh hai phân số cùng tử số", display: "dang_mo", quote: "3/4 lớn hơn 3/2", hint_text: "" },
          { ku_code: "c", title: "Nêu được ví dụ", display: "chua_hoc", quote: null, hint_text: "Thử chọn hai phân số cùng tử số nhé." },
        ]}
      />
    </div>
  ),
};

export const TheSuThat: Story = {
  name: "Thẻ Sự Thật",
  render: () => (
    <div className="max-w-lg">
      <TruthCard card={sample} />
      <CardActions card={sample} onAck={nothing} />
    </div>
  ),
};

const item: QuizItemData = {
  item_id: "q", position: 1, is_review: true, question_text: "Dấu nào đúng giữa 1/3 và 1/2?",
  options: [{ id: "A", text: "1/3 > 1/2" }, { id: "B", text: "1/3 < 1/2" }, { id: "C", text: "Bơ chưa được dạy phần này" }],
  bo_answer: { option_id: "A", explanation: "" }, verify_mode: "judge", signal: null, resolved: false, correct_option_id: null,
};
const Quiz = ({ change }: { change: Partial<QuizItemData> }) => {
  const q = { ...item, ...change };
  return <div className="flex max-w-lg flex-col gap-4"><QuizSheet item={q} total={3} />{!q.resolved && <JudgeButtons item={q} busy={false} onJudge={nothing} />}</div>;
};
export const QuizCham: Story = { name: "Quiz: chờ bé chấm", render: () => <Quiz change={{}} /> };
export const QuizChuaDay: Story = { name: "Quiz: Bơ chưa được dạy", render: () => <Quiz change={{ verify_mode: "teach_now" }} /> };
export const QuizXong: Story = { name: "Quiz: đã có đáp án", render: () => <Quiz change={{ resolved: true, correct_option_id: "B" }} /> };
