/** Góc của Bơ (kế hoạch §11.4.9). Tách khỏi `vi.ts` vì /learn và /pick không cần. */
export const corner = {
  title: "Góc của Bơ",
  back: "Về chọn bài",
  loading: "Bơ đang dọn góc…",
  offline: "Ơ, mạng chập chờn rồi. Bạn nhỏ thử lại nha!",
  signedOut: "Bơ chưa mở được góc này. Nhờ bố mẹ xem lại giúp nha!",
  retry: "Thử lại",
  stars: (n: number) => `Bạn nhỏ có ${n} sao`,
  nextLevel: "Bơ thi đỗ thêm một bài mới là lên cấp nữa!",
  topLevel: "Bơ lên tới cấp cao nhất rồi!",

  items: {
    title: "Đồ của Bơ",
    lead: "Chạm vào món đồ để Bơ mặc thử.",
    names: {
      "mu-len": "Mũ len", "mu-non-la": "Nón lá", "mu-hoa": "Vòng hoa", "mu-cu-nhan": "Mũ cử nhân",
      "kinh-tron": "Kính tròn", "kinh-ram": "Kính râm",
      "co-no": "Nơ", "co-khan": "Khăn quàng", "co-ao-choang": "Áo choàng",
      "choi-bong": "Quả bóng", "choi-bong-bay": "Bóng bay", "choi-dieu": "Con diều",
    } as Record<string, string>,
    worn: "Đang dùng",
    owned: "Đã có",
    price: (n: number) => `${n} sao`,
    tryOn: (name: string) => `Bơ thử: ${name}`,
    buy: (n: number) => `Đổi ${n} sao`,
    left: (n: number) => `Đổi xong bạn nhỏ còn ${n} sao.`,
    missing: (n: number) => `Còn thiếu ${n} sao. Dạy Bơ thêm là đủ thôi!`,
    later: "Để sau",
  },

  knowledge: {
    title: "Bơ đã học được gì",
    empty: "Bơ chưa biết gì hết. Bạn nhỏ dạy Bơ bài đầu tiên nha!",
    total: (n: number) => `Bơ biết ${n} điều`,
    split: "Bơ nhớ tới đâu",
    sure: "Nhớ rõ", fuzzy: "Mang máng", forgotten: "Gần quên",
    review: "Trò chuyện với Bơ để ôn lại mấy điều sắp quên nha!",
    told: (n: number) => `Có ${n} điều bạn nhỏ kể lúc trò chuyện.`,
    lesson: (n: number, d: number) => `Bơ hiểu ${n} trong ${d} phần`,
    passed: "Đã thi đỗ",
  },

  counts: {
    title: "Bơ và bạn nhỏ đã cùng nhau",
    sessions: "buổi dạy Bơ",
    passed: "bài Bơ thi đỗ",
    caught: "lỗi bạn nhỏ bắt được",
    reviews: "lần ôn bài cũ",
  },

  earning: {
    title: "Làm sao để có sao?",
    learned: "Bơ hiểu đúng một phần mới",
    caught: "Bắt được lỗi của Bơ và nói vì sao",
    passed: "Bơ thi đỗ một bài mới",
    kept: "Ôn lại hôm khác, Bơ nhớ lâu hơn",
    note: "Mỗi việc được sao một lần. Đồ đã đổi là của Bơ luôn, không mất.",
  },
};
