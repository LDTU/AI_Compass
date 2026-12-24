/** Buổi học minh họa cho báo cáo mẫu ở trang đầu và Storybook. Câu chữ lấy đúng từ nội dung bài và từ máy viết báo cáo. */
import type { Report } from "@/lib/schemas";

export const sampleReport: NonNullable<Report["content"]> = {
  nickname: "Mèo Mun",
  concept: { code: "so-sanh-phan-so", name: "So sánh phân số" },
  duration_minutes: 7,
  completed: true,
  practice_signal: {
    level: "dang_mo",
    units: [
      { title: "So sánh hai phân số cùng mẫu số", display: "bo_da_hieu" },
      { title: "So sánh hai phân số cùng tử số", display: "bo_da_hieu" },
      { title: "Nêu được ví dụ so sánh đúng", display: "dang_mo" },
    ],
  },
  strengths: [],
  needs_practice: [],
  ai_check_skill: { challenge: "caught_and_explained", quiz_verification: { accurate: 2, total: 3 } },
  evidence_notes: ["“cùng mẫu số thì tử số lớn hơn là lớn hơn”", "“chia 3 phần thì mỗi phần nhỏ hơn chia 2 phần”"],
  uncertainty_note: "Đây là tín hiệu từ 1 buổi khoảng 7 phút, chưa phải đánh giá con đã nắm chắc bài.",
  suggested_next: "Thử hỏi con trong 2 phút: “Con tự chọn hai phân số, rồi vẽ hai cái bánh to bằng nhau để chỉ cho bố mẹ thấy phân số nào lớn hơn nhé?”",
  ai_lesson: { text: "AI có thể nói sai mà nghe rất chắc chắn. Mình luôn kiểm tra lại nhé!" },
  safety_notice: null,
};

export const sampleDisclaimer = "Tín hiệu luyện tập theo khái niệm từ phiên học ngắn, không phải điểm số hay đánh giá thành thạo.";
