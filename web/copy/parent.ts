/** Chữ phía phụ huynh và giáo viên: trung tính, rõ ràng. */
import type { Scope } from "@/lib/schemas";

export const SCOPES: Record<Scope, { title: string; body: string; required?: boolean; kid: string; kidYes: string }> = {
  app_use: {
    title: "Dùng Học Trò AI",
    required: true,
    body: "Lưu biệt danh, năm sinh, lời con gõ (đã che tên, số điện thoại, địa chỉ, trường) và tiến độ từng bài. Lời con đã che được gửi tới dịch vụ AI để soạn câu trả lời. Không dùng để quảng cáo.",
    kid: "Con dạy Bơ học phân số. Bơ nhớ những gì con dạy để lần sau học tiếp.",
    kidYes: "Con muốn dạy Bơ",
  },
  voice_stt: {
    title: "Nói chuyện bằng giọng",
    body: "Tiếng của con được chuyển thành chữ rồi bỏ ngay. Chúng tôi không lưu bản ghi âm. Không đồng ý thì con vẫn học được bằng cách gõ chữ và tô hình.",
    kid: "Bơ nghe con nói rồi đổi thành chữ. Bơ không giữ lại tiếng của con.",
    kidYes: "Con muốn nói cho Bơ nghe",
  },
  teacher_csv_share: {
    title: "Chia sẻ tiến độ với giáo viên",
    body: "Giáo viên nhận bảng tiến độ theo từng bài, chỉ có biệt danh của con. Không có lời con nói. Không phải bảng điểm.",
    kid: "Cô hoặc thầy sẽ biết con đã dạy Bơ bài nào và phần nào cần ôn thêm.",
    kidYes: "Con đồng ý cho giáo viên xem",
  },
};

export const LEVEL_TEXT = {
  chua_hoc: "Con chưa dạy Bơ phần nào của bài này",
  dang_mo: "Con đã dạy được một phần, còn phần cần ôn",
  bo_da_hieu: "Con đã giảng rõ các phần chính của bài",
} as const;

export const CHALLENGE_TEXT: Record<string, string> = {
  caught_and_explained: "Bơ nói sai một câu và con chỉ ra được chỗ sai, kèm lý do.",
  suspected_only: "Con thấy câu của Bơ có gì đó chưa đúng nhưng chưa nói rõ vì sao. Con đã xem Thẻ Sự Thật.",
  missed: "Con chưa nhận ra câu Bơ nói sai. Con đã xem Thẻ Sự Thật để biết điều đúng.",
  na: "Buổi này chưa tới phần bắt lỗi.",
};
