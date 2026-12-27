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
  radar: [
    {
      title: "So sánh hai phân số cùng tử số",
      heard: "Khi tử số giống nhau, mẫu số lớn hơn thì phân số lớn hơn.",
      quote: "1/8 lớn hơn 1/4 vì 8 lớn hơn 4",
      by_tiles: false,
      truth: "Hai phân số có cùng tử số: phân số có mẫu số lớn hơn thì bé hơn.",
      fixed: true,
      learn_together: false,
    },
    {
      title: "Nêu được ví dụ so sánh đúng",
      heard: "Phân số nào có các chữ số to hơn thì phân số đó lớn hơn.",
      quote: null,
      by_tiles: false,
      truth: "Trước khi so sánh, xem hai phân số cùng mẫu số hay cùng tử số để chọn cách làm.",
      fixed: false,
      learn_together: false,
    },
  ],
  mix_ups: [
    {
      title: "Nêu được ví dụ so sánh đúng",
      heard: "Phân số nào có các chữ số to hơn thì phân số đó lớn hơn.",
      truth: "Trước khi so sánh, xem hai phân số cùng mẫu số hay cùng tử số để chọn cách làm.",
    },
  ],
  fixed_in_session: ["So sánh hai phân số cùng tử số"],
  ai_check_skill: { challenge: "caught_and_explained", quiz_verification: { accurate: 2, total: 3 } },
  evidence_notes: ["“cùng mẫu số thì tử số lớn hơn là lớn hơn”", "“chia 3 phần thì mỗi phần nhỏ hơn chia 2 phần”"],
  uncertainty_note: "Đây là tín hiệu từ 1 buổi khoảng 7 phút, chưa phải đánh giá con đã nắm chắc bài.",
  suggested_next: "Thử hỏi con trong 2 phút: “Con tự chọn hai phân số, rồi vẽ hai cái bánh to bằng nhau để chỉ cho bố mẹ thấy phân số nào lớn hơn nhé?”",
  ai_lesson: { text: "Bạn nhỏ sửa cho Bơ nên Bơ mới nhớ đúng. AI cũng cần con người kiểm tra và sửa giúp nha!" },
  safety_notice: null,
};

export const sampleDisclaimer = "Tín hiệu luyện tập theo khái niệm từ phiên học ngắn, không phải điểm số hay đánh giá thành thạo.";
