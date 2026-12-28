/** Chữ của trang đầu, trang giải thích dữ liệu và tên các trang. */
export const site = {
  description: "Bé lớp 4 dạy phân số cho Bơ, bắt lỗi khi Bơ nói sai và tự kiểm chứng câu trả lời.",
  pages: {
    pick: "Chọn bài",
    learn: "Dạy Bơ",
    chat: "Trò chuyện với Bơ",
    corner: "Góc của Bơ",
    admin: "Chi phí AI", adminTeachers: "Quản lý giáo viên", adminFamilies: "Quản lý gia đình",
    done: "Tổng kết",
    register: "Tạo tài khoản", login: "Đăng nhập", family: "Gia đình", consent: "Đồng ý sử dụng", data: "Dữ liệu và đồng ý",
    report: "Báo cáo", teacher: "Lớp học", schoolClass: "Lớp", lessons: "Bài từ tài liệu", privacy: "Dữ liệu của con",
  },
};

export const landing = {
  login: "Đăng nhập",
  back: "Vào học tiếp",
  /** Mỗi câu một dòng */
  headline: ["Bơ nói rất chắc chắn.", "Bơ có đúng không?"],
  lead: "Bơ là học trò của con. Con lớp 4 dạy Bơ phân số, bắt lỗi khi Bơ nói sai và chấm bài cho Bơ. Mỗi buổi 5 đến 8 phút.",
  signUp: "Tạo tài khoản cho gia đình",
  signUpTeacher: "Tôi là giáo viên",
  invited: (code: string) => `Máy đã nhớ lời mời vào lớp ${code}. Tạo tài khoản phụ huynh hoặc đăng nhập là cho con vào lớp được.`,
  stepsTitle: "Một buổi học có năm phần",
  // Một buổi học thật sự đi theo đúng thứ tự này
  steps: [
    ["Khởi động", "Bơ kể một tình huống, ví dụ chia bánh, và nhờ con giúp."],
    ["Dạy Bơ", "Con xem Bí kíp rồi giảng bằng lời của mình, lắp thẻ hoặc tô hình. Bơ nhớ đúng điều con dạy và làm thử ngay."],
    ["Bắt lỗi", "Bơ báo trước rồi làm một bài sai. Con khoanh bước sai và nói vì sao, sau đó xem Thẻ Sự Thật soạn theo sách giáo khoa."],
    ["Bơ đi thi", "Bơ trả lời đúng theo những gì con đã dạy. Con chấm, dạy lại chỗ hỏng rồi cho Bơ thi lại."],
    ["Tổng kết", "Con xem Bơ đã hiểu gì, phần nào lần sau dạy tiếp."],
  ],
  facts: [
    { title: "Bố mẹ biết con hiểu tới đâu", body: "Sau mỗi buổi có một báo cáo đọc trong một phút: phần con đã giảng rõ, phần nên ôn thêm, và con kiểm tra lời Bơ thế nào. Không điểm số, không xếp hạng.", sample: true },
    { title: "Kiến thức đúng không do AI viết ra", body: "Phép tính phân số do chương trình kiểm tra. Lời giải thích đúng nằm trong Thẻ Sự Thật soạn theo sách giáo khoa. AI giúp Bơ hiểu lời con và nói chuyện tự nhiên, nên đôi khi có thể hiểu nhầm con." },
    { title: "Giọng nói của con không bị lưu", body: "Tiếng nói được đổi thành chữ ngay trên máy chủ Học Trò AI rồi bỏ. Số điện thoại, địa chỉ và tên thật được tự động che trước khi gửi tới dịch vụ AI.", more: "Xem chi tiết" },
    { title: "Đang trong giai đoạn thử nghiệm", body: "Hiện có sáu bài phân số của Toán lớp 4. Nội dung bài đang chờ giáo viên duyệt trước khi mở cho học sinh." },
  ] as { title: string; body: string; more?: string; sample?: boolean }[],
  forTeachers: {
    title: "Thầy cô mở lớp trong vài phút",
    body: "Tạo lớp, gửi link mời vào nhóm phụ huynh rồi giao bài. Có giáo trình PDF thì tải lên: AI soạn nháp, thầy cô sửa và duyệt, chỉ lớp của thầy cô học được. Tiến độ của em nào chỉ hiện khi gia đình em đó đồng ý.",
    go: "Tạo tài khoản giáo viên",
  },
  last: { title: "Bơ chỉ biết điều con dạy.", body: "Thử một buổi xem con dạy Bơ được tới đâu." },
  /** Màn thử bắt lỗi Bơ */
  try: {
    claim: "Bơ biết nè! 1/3 lớn hơn 1/2, vì 3 lớn hơn 2.",
    caught: "À, chia 3 phần thì mỗi phần nhỏ hơn. Bơ nhớ rồi!",
    missed: "Ơ, mình nhìn lại hai cái bánh nha. Phần của Bơ bé hơn kìa!",
    right: "Bơ nói đúng",
    wrong: "Bơ nói sai",
    again: "Xem lại từ đầu",
    /** Đúng nguyên văn thẻ `card_ss_cung_tu` trong `content/` */
    card: {
      rule: "Hai phân số có cùng tử số: phân số có mẫu số lớn hơn thì bé hơn.",
      example: "1/3 < 1/2 vì cùng một cái bánh, chia 3 phần thì mỗi phần nhỏ hơn khi chia 2 phần.",
      source: "SGK Toán 4 Kết nối tri thức tập 2, Bài 58 So sánh phân số",
    },
  },
  sample: {
    open: "Xem báo cáo mẫu",
    title: "Báo cáo mẫu cho bố mẹ",
    lead: "Buổi học minh họa, không phải của bé nào. Sau mỗi buổi, bố mẹ nhận một báo cáo như thế này.",
    loading: "Đang mở báo cáo mẫu…",
    close: "Đóng",
  },
};

export const privacy = {
  title: "Dữ liệu của con",
  lead: "Bản mô tả ngắn cho giai đoạn thử nghiệm. Văn bản chính thức cần được luật sư rà soát trước khi mở rộng.",
  columns: ["Dữ liệu", "Dùng để", "Lưu bao lâu"],
  rows: [
    ["Email hoặc số điện thoại của bố mẹ", "Đăng nhập", "Tới khi xóa tài khoản, được mã hóa"],
    ["Biệt danh, năm sinh của con", "Bơ gọi tên, xác định cần hỏi ý kiến con", "Tới khi yêu cầu xóa"],
    ["Tên thật của con (nếu bố mẹ nhập)", "Che đi khi con lỡ gõ tên mình", "Tới khi yêu cầu xóa, được mã hóa"],
    ["Lời con dạy Bơ, đã che thông tin riêng", "Bơ trả lời, báo cáo", "Tối đa 12 tháng"],
    ["Trí nhớ của Bơ: phần bài con đã dạy, điều con kể thêm", "Con đố lại bài cũ của Bơ", "Tới khi con gạch đi hoặc bố mẹ yêu cầu xóa"],
    ["Sao và đồ của Bơ", "Con thấy Bơ lớn lên nhờ mình dạy", "Tới khi bố mẹ yêu cầu xóa"],
    ["Tiếng nói của con", "Đổi thành chữ", "Không lưu"],
    ["Mã cảnh báo an toàn, không kèm lời con", "Người phụ trách an toàn trẻ em xem xét", "Theo quy trình bảo vệ trẻ em"],
  ],
  sections: [
    { title: "Ai nhận dữ liệu", body: "Dịch vụ AI nhận biệt danh và lời con sau khi đã che thông tin riêng. Đó là model DeepSeek qua OpenRouter, máy chủ đặt ở nước ngoài, dùng cả trong buổi học và khi con trò chuyện với Bơ; Học Trò AI chỉ chọn nơi cam kết không giữ lại lời con. Tiếng của con được đổi thành chữ ngay trên máy chủ Học Trò AI, không gửi cho bên nào khác; giọng Bơ cũng do máy chủ này đọc. Con vào lớp thì giáo viên của lớp thấy biệt danh của con và ngày vào lớp. Giáo viên chỉ xem được tiến độ khi gia đình đồng ý chia sẻ với đúng giáo viên đó, rời lớp là hết. Ai cũng tự tạo được tài khoản giáo viên, nên bố mẹ chỉ nhập mã lớp do chính giáo viên của con gửi. Người quản lý ứng dụng thấy tên hiển thị của bố mẹ, email hoặc số điện thoại đã che bớt, con học mấy buổi và ở lớp nào; trang quản lý không có biệt danh, năm sinh hay lời của con. Không bán dữ liệu, không quảng cáo." },
    { title: "Khi con gặp chuyện khó", body: "Nếu con nói điều cho thấy con đang buồn hoặc không an toàn, Bơ dừng bài, khuyên con nói với người lớn con tin và đưa số 111. Một số tín hiệu được chuyển cho người phụ trách an toàn trẻ em của đội xem xét. Bơ không theo dõi trực tiếp và không thay thế người lớn." },
    { title: "Quyền của bố mẹ và con", body: "Vào Dữ liệu và đồng ý ở cuối hồ sơ của con để rút từng mục hoặc yêu cầu xóa toàn bộ. Con cũng có thể nói không với từng mục." },
    { title: "Khi máy nhớ gia đình", body: "Nếu bố mẹ chọn nhớ đăng nhập, trình duyệt giữ tên hiển thị và mã đăng nhập của bố mẹ trong 30 ngày. Từ lúc đưa máy cho con, máy chỉ còn mở được hồ sơ của con; báo cáo và dữ liệu cần mật khẩu. Bấm Đăng xuất là máy quên ngay." },
    { title: "Giọng của Bơ", body: "Bơ nói bằng giọng máy VieNeu-TTS của Phạm Nguyễn Ngọc Bảo (giấy phép Apache 2.0). Thẻ Sự Thật dùng giọng máy Piper, học từ bộ tiếng nói VAIS-1000 và Hi-Fi TTS (cùng giấy phép CC BY 4.0). Các giọng đều đã đổi cao độ và tốc độ. Không có người nào đang nghe con nói chuyện với Bơ." },
  ],
};
