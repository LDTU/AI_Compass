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
    body: "Máy chủ Học Trò AI chuyển tiếng của con thành chữ rồi bỏ ngay: không lưu bản ghi âm, không gửi cho công ty nào khác. Không đồng ý thì con vẫn học được bằng cách gõ chữ và tô hình.",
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

const named = (parts: string[]) => parts.map((p) => `“${p}”`).join(", ");

export const adult = {
  signOut: "Đăng xuất",
  toFamily: "Về hồ sơ gia đình",
  deletionDue: (day: string) => `Đã nhận yêu cầu xóa. Toàn bộ dữ liệu của con sẽ được xóa trước ngày ${day}.`,

  auth: {
    register: "Tạo tài khoản",
    login: "Đăng nhập",
    role: "Bạn là",
    parent: "Bố, mẹ hoặc người giám hộ",
    teacher: "Giáo viên",
    nickname: "Tên hiển thị",
    nicknameParent: "Ví dụ “Mẹ Mun”.",
    nicknameTeacher: "Phụ huynh sẽ thấy tên này khi được hỏi chia sẻ dữ liệu, ví dụ “Cô Hoa”.",
    loginId: "Email hoặc số điện thoại",
    password: "Mật khẩu",
    passwordHint: "Ít nhất 8 ký tự.",
    inviteCode: "Mã mời giáo viên",
    inviteCodeHint: "Mã do đội Học Trò AI gửi.",
    loginLead: "Bơ đang chờ con dạy tiếp.",
    registerLead: "Tạo xong là thêm được hồ sơ cho con.",
    remember: "Nhớ gia đình trên máy này",
    rememberHint: "Trong 30 ngày, con mở web là chọn tên để vào học. Bỏ chọn nếu đây là máy dùng chung với người ngoài.",
    hasAccount: "Đã có tài khoản?",
    noAccount: "Chưa có tài khoản?",
    needNickname: "Nhập tên muốn hiển thị.",
    needLoginId: "Nhập email hoặc số điện thoại.",
    needPassword: "Mật khẩu cần ít nhất 8 ký tự.",
  },

  family: {
    hello: (name: string) => `Chào ${name}`,
    ready: "Đưa máy cho con là con dạy Bơ được ngay.",
    empty: "Thêm hồ sơ cho con để bắt đầu. Sau đó bố mẹ và con cùng xem phần đồng ý sử dụng.",
    add: "Thêm hồ sơ con",
    inClass: (names: string) => `Lớp ${names}`,
    handOver: (name: string) => `Đưa máy cho ${name}`,
    needConsent: "Để con vào học, bố mẹ và con cần đồng ý.",
    seeConsent: "Xem và đồng ý",
    report: "Báo cáo",
    data: "Dữ liệu và đồng ý",
  },
  profiles: {
    title: "Ai đang dùng máy?",
    lead: "Chạm vào tên để dạy Bơ tiếp nha.",
    enter: "Vào học",
    notReady: "Nhờ bố mẹ xem phần đồng ý trước nha",
    pinOf: (name: string) => `Mã PIN của ${name}`,
    pinLabel: "4 chữ số",
    parent: "Phần của bố mẹ",
    parentHint: "Báo cáo, đồng ý sử dụng và dữ liệu của con cần mật khẩu để mở.",
    needPassword: "Nhập mật khẩu của bố mẹ.",
    other: "Dùng tài khoản khác",
    retry: "Thử lại",
  },
  child: {
    nickname: "Biệt danh của con",
    nicknameHint: "Bơ gọi con bằng tên này. Chọn tên vui, không phải tên thật.",
    year: "Năm sinh",
    relation: "Bạn là",
    relations: { mother: "Mẹ", father: "Bố", guardian: "Người giám hộ", other: "Người thân khác" },
    realName: "Tên thật của con (không bắt buộc)",
    realNameHint: "Được mã hóa, chỉ dùng để che đi nếu con lỡ gõ tên mình. Không gửi cho dịch vụ AI.",
    pin: "Mã PIN 4 số (không bắt buộc)",
    pinHint: "Nên đặt nếu nhiều bé dùng chung máy.",
    save: "Lưu hồ sơ",
    needNickname: "Nhập biệt danh của con.",
    longNickname: "Tối đa 20 ký tự.",
    badYear: "Kiểm tra lại năm sinh.",
    badPin: "Mã PIN gồm đúng 4 chữ số.",
  },

  consent: {
    title: "Đồng ý sử dụng",
    lead: "Mỗi mục là một lựa chọn riêng và rút lại được bất cứ lúc nào. Sau khi bố mẹ chọn, đưa máy để con tự trả lời.",
    more: "Đọc chi tiết về dữ liệu của con",
    required: "(cần để bắt đầu)",
    allDone: "Đã đồng ý đủ các mục.",
    noMore: "Vì vậy không thể đồng ý thêm.",
    code: "Mã lớp giáo viên gửi",
    find: "Tìm lớp",
    recipient: (name: string) => `Người nhận dữ liệu: ${name}`,
    submit: "Đồng ý, đưa máy cho con",
    needUse: "Chọn mục “Dùng Học Trò AI” trước. Con cần mục này để vào học.",
    needAny: "Chọn ít nhất một mục.",
    needCode: "Nhập mã lớp gồm 6 ký tự, hoặc bỏ chọn mục này.",
    badCode: "Không có lớp nào dùng mã này. Hỏi lại giáo viên để lấy đúng mã.",
    checkRecipient: (name: string) => `Tiến độ của con sẽ được gửi cho ${name}. Nếu đúng người, bấm nút bên dưới lần nữa.`,
    askKid: "Bơ hỏi con nè",
    kidFree: "Con nói “không” cũng được, và dừng lúc nào cũng được.",
    kidNo: "Con không muốn",
  },

  data: {
    title: "Dữ liệu và đồng ý",
    recipient: (name: string) => `Người nhận: ${name}`,
    agreed: (parent: string, kid?: string) => `Bố mẹ đồng ý ngày ${parent}${kid ? `, con đồng ý ngày ${kid}` : ""}`,
    revoke: "Rút đồng ý",
    empty: "Hiện chưa có mục nào được đồng ý.",
    add: "Thêm mục đồng ý",
    deleteTitle: "Xóa toàn bộ dữ liệu của con",
    deleteBody: "Xóa hồ sơ, các buổi học, trí nhớ của Bơ và báo cáo. Không khôi phục được.",
    delete: "Yêu cầu xóa",
    askDelete: "Xóa toàn bộ dữ liệu?",
    askRevoke: "Rút đồng ý?",
    afterDelete: "Con sẽ không vào học được nữa. Dữ liệu bị xóa hẳn trong thời hạn hiển thị ở trang này.",
    afterRevokeAll: "Con sẽ không vào học được cho tới khi bố mẹ và con đồng ý lại. Các mục khác cũng được rút theo.",
    afterRevoke: "Mục này ngừng hiệu lực ngay.",
    keep: "Giữ nguyên",
  },

  report: {
    title: "Báo cáo buổi học",
    empty: "Chưa có báo cáo. Báo cáo xuất hiện ở đây vài giây sau khi con học xong một buổi.",
    which: "Buổi học",
    writing: "Đang viết báo cáo của buổi này…",
    listen: "Nghe Bơ kể lại buổi học",
    listenSoon: "Bơ đang chuẩn bị, chờ vài giây…",
    alert: "Bố mẹ dành thời gian cho con hôm nay nhé",
    heading: (name: string, lesson: string) => `${name} dạy Bơ bài ${lesson}`,
    duration: (minutes: number, completed: boolean, when?: string) => `${when ? `${when}, khoảng` : "Khoảng"} ${minutes} phút${completed ? "" : ", con nghỉ giữa chừng"}`,
    when: (day: string, time: string) => `${day} lúc ${time}`,
    change: ({ day, clearer, slipped }: { day: string; clearer: string[]; slipped: string[] }) =>
      `So với lần trước con dạy bài này (${day}): ${[clearer.length && `con giảng rõ thêm phần ${named(clearer)}`, slipped.length && `nên cùng con ôn lại phần ${named(slipped)}`].filter(Boolean).join("; ")}.`,
    fixed: (parts: string[]) => `Lúc đầu con dạy chưa đúng phần ${named(parts)}, sau đó con đã giảng lại được.`,
    mixUps: "Chỗ nên hỏi lại con",
    heard: (text: string) => `Bơ hiểu lời con dạy là: ${text}`,
    heardUnclear: "Bơ nghe con dạy phần này chưa đúng.",
    truth: (rule: string) => `Điều đúng là: ${rule}`,
    maybe: "Có thể Bơ nghe nhầm, bố mẹ hỏi lại con nhé.",
    aiCheck: "Con kiểm tra lời AI thế nào",
    judged: (right: number, total: number) => `Khi chấm bài của Bơ, con nhận xét đúng ${right} trong ${total} câu.`,
    lesson: (text: string) => `Điều con mang về: ${text}`,
    quotes: "Lời con giảng cho Bơ",
  },

  radar: {
    title: "Radar chỗ hay nhầm",
    said: "Con nói:",
    built: "Con lắp thẻ thành:",
    heard: "Kiểu nhầm hay gặp:",
    truth: "Điều đúng là:",
    fixed: "Con đã tự sửa",
    still: "Cuối buổi vẫn còn nhầm",
    together: "Nên học cùng con phần này",
    togetherWhy: "Con đã qua đủ ba bước gợi ý mới tới được điều đúng. Bố mẹ hỏi con vài phút bằng đồ vật thật nhé.",
    none: "Buổi này không có chỗ nào con dạy nhầm.",
  },

  classRadar: {
    title: "Cả lớp hay nhầm ở đâu",
    open: "Xem radar của lớp",
    close: "Ẩn radar",
    loading: "Đang gom số liệu của lớp…",
    lead: (days: number, students: number, members: number) => `${students} trong ${members} em có gia đình đồng ý chia sẻ và đã học trong ${days} ngày qua.`,
    few: (n: number) => `Cần ít nhất ${n} em có gia đình đồng ý chia sẻ và đã học thì radar mới hiện. Ít hơn thì dễ đoán ra là em nào.`,
    lesson: (name: string, n: number) => `${name}: ${n} em đã học`,
    lessonFew: (name: string) => `${name}: chưa đủ em học để hiện số`,
    part: (n: number, all: number) => `${n} trong ${all} em từng dạy nhầm phần này`,
    still: (n: number | null, small: number) => (n === null ? `dưới ${small} em cuối buổi vẫn còn nhầm` : n ? `${n} em cuối buổi vẫn còn nhầm` : "các em đều đã sửa được trong buổi"),
    clear: "Chưa có phần nào từ 3 em trở lên cùng nhầm.",
    small: "Có phần dưới 3 em nhầm, không hiện để tránh đoán ra là em nào.",
  },

  teacher: {
    title: "Lớp của bạn",
    empty: "Bạn chưa có lớp nào. Tạo lớp để lấy mã gửi phụ huynh.",
    students: (n: number) => `${n} học sinh`,
    code: "Mã lớp",
    add: "Thêm lớp",
    addHint: "Ví dụ “4A3”.",
    create: "Tạo lớp",
    needName: "Nhập tên lớp.",
    lesson: "Bài lớp vừa học",
    lessonHint: "Bài này được nêu trong tin nhắn và nằm đầu màn chọn bài của con.",
    anyLesson: "Không nêu bài cụ thể",
    copy: "Chép tin nhắn mời phụ huynh",
    copied: "Đã chép. Mở nhóm Zalo của lớp rồi dán vào ô tin nhắn.",
    notCopied: "Máy không cho chép tự động. Bấm vào tin nhắn bên dưới để chọn hết, rồi chép bằng tay.",
    message: "Tin nhắn mời",
    /** Không có tên hay dữ liệu của học sinh nào: tin này được dán vào nhóm chung. */
    invite: (o: { className: string; teacher: string; code: string; link: string; lesson?: string }) => `Kính gửi bố mẹ lớp ${o.className},

${o.lesson ? `Mời các con học bài “${o.lesson}”, bài lớp vừa học, bằng cách dạy lại cho Bơ,` : "Mời các con dạy phân số cho Bơ,"} một học trò AI hay nói nhầm. Con giảng bài cho Bơ, tìm chỗ Bơ nói sai rồi chấm bài cho Bơ. Mỗi buổi 5 đến 8 phút.

1. Bố mẹ mở ${o.link} trên máy con sẽ học. Nếu trang hiện ra trong Zalo: bấm ⋯ rồi chọn “Mở bằng trình duyệt” để con nói được với Bơ.
2. Tạo tài khoản và thêm hồ sơ cho con bằng một biệt danh, không cần tên thật. Đã có rồi thì chỉ cần đăng nhập.
3. Bố mẹ và con cùng xem phần đồng ý, rồi đưa máy cho con.

Nếu muốn cho giáo viên xem tiến độ của con, chọn mục “Chia sẻ tiến độ với giáo viên” và nhập mã lớp ${o.code}. Tên người nhận hiện ra phải là ${o.teacher}. Không chia sẻ thì con vẫn học bình thường.

Ứng dụng đang trong giai đoạn thử nghiệm. Giọng nói của con không bị lưu lại, báo cáo sau buổi học không chấm điểm.`,
    note: "Gửi mã lớp cho phụ huynh. Radar và bảng tiến độ chỉ gồm học sinh có phụ huynh và chính em đồng ý chia sẻ với bạn; radar không có tên và không có lời của em nào. Trong giai đoạn thử nghiệm, đội Học Trò AI xuất bảng và gửi cho bạn dưới dạng tệp có mật khẩu.",
  },
};
