/** Chữ của trang giáo viên: danh sách lớp và trang của một lớp. */
const lessonsDone = (n: number) => `Đã học ${n} bài`;

export const teacher = {
  hello: (name: string) => `Chào ${name}`,
  classes: "Lớp của bạn",
  students: (n: number) => (n ? `${n} học sinh` : "Chưa có học sinh"),
  assigned: (lesson: string) => `Đang giao: ${lesson}`,
  noneAssigned: "Chưa giao bài",
  add: "Thêm lớp",
  uploads: "Bài của bạn",
  upload: "Tải tài liệu",
  noUploads: "Tải một file PDF giáo trình. AI soạn nháp, bạn đọc và duyệt, rồi chỉ lớp của bạn học được bài đó.",
  allUploads: "Xem tất cả bài và tài liệu",
  untitled: "Bài đang soạn",
  start: {
    title: "Ba việc để bắt đầu",
    steps: [
      ["Tạo lớp", "Mỗi lớp có một mã riêng."],
      ["Gửi link mời cho phụ huynh", "Có sẵn tin nhắn để dán vào nhóm lớp. Con vào lớp thì tên hiện ở trang của lớp."],
      ["Giao bài", "Chọn bài có sẵn, hoặc tải giáo trình PDF để AI soạn bài riêng cho lớp bạn."],
    ],
    go: "Tạo lớp đầu tiên",
  },
  form: {
    name: "Tên lớp",
    nameHint: "Phụ huynh thấy tên này. Ví dụ “4A3”.",
    grade: "Khối",
    grades: [1, 2, 3, 4, 5].map((n) => ({ value: n, name: `Lớp ${n}` })),
    create: "Tạo lớp",
    save: "Lưu",
    needName: "Nhập tên lớp.",
  },

  one: {
    title: (name: string) => `Lớp ${name}`,
    about: (grade: number, students: string) => `Khối ${grade}, ${students.toLowerCase()}`,
    edit: "Sửa lớp",
    missing: "Không tìm thấy lớp này. Có thể lớp đã bị xóa.",
    loading: "Đang tải…",

    invite: "Mời học sinh",
    code: "Mã lớp",
    copyMessage: "Chép lời mời",
    copyLink: "Chép link",
    copied: "Đã chép. Mở nhóm Zalo của lớp rồi dán vào ô tin nhắn.",
    notCopied: "Máy không cho chép tự động. Bấm vào khung bên dưới để chọn hết, rồi chép bằng tay.",
    message: "Nội dung mời",
    /** Không có tên hay dữ liệu của học sinh nào: tin này được dán vào nhóm chung. */
    text: (o: { className: string; teacher: string; code: string; link: string; lesson?: string }) => `Kính gửi bố mẹ lớp ${o.className},

${o.lesson ? `Mời các con học bài “${o.lesson}” bằng cách dạy lại cho Bơ,` : "Mời các con dạy toán cho Bơ,"} một học trò AI hay nói nhầm. Con giảng bài cho Bơ, tìm chỗ Bơ nói sai rồi chấm bài cho Bơ. Mỗi buổi 5 đến 8 phút.

1. Bố mẹ mở ${o.link} trên máy con sẽ học. Nếu trang hiện ra trong Zalo: bấm ⋯ rồi chọn “Mở bằng trình duyệt” để con nói được với Bơ.
2. Tạo tài khoản phụ huynh và thêm hồ sơ cho con bằng một biệt danh, không cần tên thật. Đã có rồi thì chỉ cần đăng nhập.
3. Bấm cho con vào lớp ${o.className}, giáo viên hiện ra phải là ${o.teacher}. Trang không hỏi thì bấm “Vào lớp bằng mã” và gõ ${o.code}.
4. Bố mẹ và con cùng xem phần đồng ý, rồi đưa máy cho con.

Vào lớp thì giáo viên chỉ thấy biệt danh của con. Muốn cho giáo viên xem tiến độ, chọn thêm mục “Chia sẻ tiến độ với giáo viên”. Không chia sẻ thì con vẫn học bình thường.

Ứng dụng đang trong giai đoạn thử nghiệm. Giọng nói của con không bị lưu lại, báo cáo sau buổi học không chấm điểm.`,

    assign: "Bài đang giao",
    assignHint: "Bài này nằm đầu màn chọn bài của các em trong lớp. Các bài khác vẫn học được.",
    none: "Không giao bài nào",
    mine: "Bài của bạn",
    library: "Bài có sẵn",
    saved: "Đã lưu. Em nào mở màn chọn bài cũng thấy ngay.",

    roster: "Học sinh",
    empty: "Chưa có em nào vào lớp. Gửi tin nhắn mời ở trên cho phụ huynh.",
    notShared: "Gia đình chưa cho xem tiến độ",
    notStarted: "Chưa học xong bài nào",
    summary: (lessons: number, practice: number) => (practice ? `${lessonsDone(lessons)}, ${practice} phần cần ôn` : lessonsDone(lessons)),
    joined: (day: string) => `Vào lớp ngày ${day}`,
    notSharedWhy: "Tiến độ chỉ hiện khi cả phụ huynh và em đồng ý. Phụ huynh bấm “Cho xem tiến độ” ở trang gia đình.",
    understood: (n: number, all: number) => `Bơ đã hiểu ${n} trong ${all} phần chính nhờ em dạy`,
    practice: (parts: string[]) => `Nên ôn: ${parts.join(", ")}`,
    last: (n: number, day: string) => `${n} buổi, gần nhất ngày ${day}`,
    noScore: "Đây là phần em đã giảng được cho Bơ, không phải điểm số.",
    remove: "Đưa ra khỏi lớp",
    removeSure: "Bấm lần nữa để đưa ra khỏi lớp",

    newCode: "Đổi mã lớp",
    newCodeSure: "Bấm lần nữa để đổi mã",
    newCodeWhy: "Mã và link cũ hết dùng được. Các em đã vào lớp vẫn ở trong lớp.",
    delete: "Xóa lớp",
    deleteSure: "Bấm lần nữa để xóa lớp",
    deleteWhy: "Các em rời lớp và bạn không xem được tiến độ nữa. Buổi học và báo cáo của các em vẫn còn ở phía gia đình.",
  },

  give: {
    lead: "Giao bài này cho lớp nào?",
    to: (name: string) => `Giao cho lớp ${name}`,
    done: (name: string) => `Lớp ${name} đang được giao bài này.`,
    noClass: "Tạo lớp để giao bài này",
  },
};
