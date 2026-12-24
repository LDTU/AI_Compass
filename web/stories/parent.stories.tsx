import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import { ReportView } from "@/components/parent/ReportPage";
import type { Report } from "@/lib/schemas";

export default { title: "Phụ huynh" } satisfies Meta;

const content: NonNullable<Report["content"]> = {
  nickname: "Mèo Mun", concept: { code: "so-sanh-phan-so", name: "So sánh phân số" }, duration_minutes: 7, completed: true,
  practice_signal: { level: "dang_mo", units: [{ title: "So sánh hai phân số cùng mẫu số", display: "bo_da_hieu" }, { title: "So sánh hai phân số cùng tử số", display: "dang_mo" }] },
  strengths: [], needs_practice: [], ai_check_skill: { challenge: "caught_and_explained", quiz_verification: { accurate: 2, total: 3 } },
  evidence_notes: ["“cùng mẫu số thì tử số lớn hơn là lớn hơn”"], uncertainty_note: "Đây là tín hiệu từ 1 buổi khoảng 7 phút, chưa phải đánh giá con đã nắm chắc bài.",
  suggested_next: "Thử hỏi con trong 2 phút: “Cùng một cái bánh, chia đều cho 3 người hay chia đều cho 4 người thì mỗi người được miếng to hơn? Vì sao hả con?”", ai_lesson: { text: "AI có thể nói sai mà nghe rất chắc chắn." }, safety_notice: null,
};
const disclaimer = "Tín hiệu luyện tập theo khái niệm từ phiên học ngắn, không phải điểm số hay đánh giá thành thạo.";
type Story = StoryObj;

export const BaoCao: Story = { name: "Báo cáo", render: () => <div className="max-w-2xl"><ReportView content={content} disclaimer={disclaimer} /></div> };
export const BaoCaoCanhBao: Story = {
  name: "Báo cáo có lời nhắn an toàn",
  render: () => <div className="max-w-2xl"><ReportView disclaimer={disclaimer} content={{ ...content, completed: false, safety_notice: { text: "Trong buổi học, con có nói một điều khiến Bơ dừng bài để con nghỉ. Bố mẹ dành thời gian trò chuyện nhẹ nhàng với con nhé.", helpline: "Tổng đài quốc gia bảo vệ trẻ em 111 (miễn phí, 24/7)" } }} /></div>,
};
