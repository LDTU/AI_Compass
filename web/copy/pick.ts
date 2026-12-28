/** Chữ của màn chọn bài và màn tổng kết. Tách khỏi `vi.ts` vì /learn không cần (trần JS). */
export const pick = {
  title: "Hôm nay mình dạy Bơ bài gì?",
  loading: "Bơ đang soạn vở…",
  empty: "Bài học đang được thầy cô duyệt. Bạn nhỏ quay lại sau nha!",
  hello: (name: string) => `Chào ${name}!`,
  paused: (name: string) => `Bơ đang học dở bài “${name}”`,
  pausedBody: "Học tiếp bài đó, hoặc bỏ để bắt đầu bài mới.",
  continue: "Học tiếp bài đó",
  replace: "Bắt đầu bài mới",
  draft: "Nội dung thử nghiệm, giáo viên chưa duyệt.",
  assigned: "Bài thầy cô giao",
  fromTeacher: "Bài giáo viên soạn cho lớp bạn",
  others: "Bài khác",
  demo: "Phiên trình diễn 3 phút",
  leave: "Thoát hồ sơ",
  chat: "Trò chuyện với Bơ",
  corner: "Góc của Bơ",
  chatBody: "Đố xem Bơ còn thuộc bài không",
};

export const done = {
  title: "Cảm ơn bạn nhỏ đã dạy Bơ!",
  ai: "Góc AI hôm nay",
  radar: "Bố mẹ sẽ thấy gì trong báo cáo",
  finish: "Xong rồi!",
  stars: (n: number) => `Bạn nhỏ được ${n} sao`,
  corner: "Vào Góc của Bơ đổi đồ",
};
