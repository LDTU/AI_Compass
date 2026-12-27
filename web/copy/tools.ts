/** Chữ của Bí kíp, Lắp thẻ và vở bài tập. Tách khỏi `vi.ts` để màn học mở nhanh: các mảnh này tải sau. */
export const tools = {
  guide: {
    lead: "Chữ trong Bí kíp viết bằng mực tàng hình. Bạn nhỏ chạm vào để chữ hiện ra nha!",
    which: "Chọn trang Bí kíp",
    ink: (i: number) => `Chữ mực tàng hình số ${i}, chạm để hiện`,
    left: (n: number) => `Còn ${n} chỗ chưa hiện chữ`,
    own: "Bơ chưa đọc được Bí kíp đâu. Bạn nhỏ kể lại bằng lời của mình cho Bơ nha!",
    listen: "Nghe Bí kíp",
    start: "Đi dạy Bơ thôi!",
    back: "Quay lại dạy Bơ",
    loading: "Đang mở Bí kíp…",
  },
  tiles: {
    lead: "Chạm vào thẻ, hoặc kéo thẻ vào ô trống, để lắp thành điều bạn nhỏ muốn dạy.",
    which: "Chọn phần muốn dạy",
    slot: (i: number, text?: string) => (text ? `Ô ${i}: ${text}, chạm để đổi` : `Ô ${i}, còn trống`),
    tray: "Thẻ cho ô đang chọn",
    send: "Đưa vào não Bơ",
  },
  work: {
    title: "Vở bài tập của Bơ",
    step: (i: number, text: string) => `Khoanh bước ${i}: ${text}`,
    circled: "Đã khoanh",
  },
};
