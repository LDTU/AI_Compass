/** Chữ dùng ở cả phía bé lẫn phía người lớn. Để riêng cho nhẹ: trang đầu không phải tải toàn bộ `vi.ts`. */
export const shared = {
  brand: "Học Trò AI",
  fraction: (n: number | string, d: number | string) => `${n} phần ${d}`,
  shaded: (n: number, d: number) => `Đã tô ${n} trên ${d} phần`,
  offline: "Không kết nối được. Kiểm tra mạng rồi thử lại.",
  oops: "Có lỗi, thử lại sau.",
  /** Trình đọc màn hình đọc biểu cảm của Bơ */
  mood: {
    idle: "Bơ đang chờ bạn nhỏ",
    listening: "Bơ đang lắng nghe",
    thinking: "Bơ đang nghĩ",
    talking: "Bơ đang nói",
    confused: "Bơ hơi khó hiểu",
    happy: "Bơ vui vì đã hiểu",
    proud: "Bơ đang rất tự tin",
    detective: "Bơ cầm kính lúp",
    sleepy: "Bơ đang ngái ngủ vì mạng chậm",
  },
};
