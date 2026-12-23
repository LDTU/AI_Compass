import Link from "next/link";
import { CatchBo } from "@/components/landing/CatchBo";
import { ButtonLink, Frac } from "@/components/ui/ui";

// Một buổi học thật sự đi theo đúng thứ tự này
const STEPS = [
  ["Khởi động", "Bơ kể một tình huống, ví dụ chia bánh, và nhờ con giúp."],
  ["Dạy Bơ", "Con giảng bằng lời của mình hoặc tô hình. Bơ hỏi lại chỗ chưa rõ và ghi vào Sổ tay."],
  ["Bắt lỗi", "Bơ báo trước rồi nói một câu sai. Con tìm chỗ sai, sau đó xem Thẻ Sự Thật trích từ sách."],
  ["Bơ làm bài", "Bơ trả lời đúng theo những gì con đã dạy. Con chấm và sửa cho Bơ."],
  ["Tổng kết", "Con xem Bơ đã hiểu gì, phần nào lần sau dạy tiếp."],
] as const;

export default function Home() {
  return (
    <main className="text-[1.0625rem]">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
        <span className="font-display text-2xl font-bold">Học Trò AI</span>
        <Link href="/login/" className="py-3 font-bold underline underline-offset-4">Đăng nhập</Link>
      </header>

      <section className="mx-auto grid max-w-6xl items-center gap-8 px-4 pt-4 pb-14 lg:grid-cols-[5fr_6fr] lg:gap-14 lg:pt-10">
        <div className="flex flex-col items-start gap-5">
          <h1 className="text-4xl leading-[1.12] sm:text-5xl xl:text-6xl">Bơ nói rất chắc&nbsp;chắn. Bơ có đúng không?</h1>
          <p className="max-w-prose text-xl leading-relaxed">
            Bơ là học trò của con. Con lớp 4 dạy Bơ phân số, bắt lỗi khi Bơ nói sai và chấm bài cho Bơ. Mỗi buổi 5 đến 8 phút.
          </p>
          <ButtonLink href="/register/">Tạo tài khoản cho gia đình</ButtonLink>
        </div>
        <CatchBo />
      </section>

      <section className="border-y-[3px] border-ink bg-paper">
        <div className="mx-auto max-w-6xl px-4 py-14">
          <h2 className="text-3xl sm:text-4xl">Một buổi học có năm phần</h2>
          <ol className="mt-8 grid overflow-hidden rounded-card border-[3px] border-ink md:grid-cols-5">
            {STEPS.map(([name, body], i) => (
              <li key={name} className="flex gap-4 border-ink bg-white p-5 max-md:not-first:border-t-[3px] md:flex-col md:gap-3 md:not-first:border-l-[3px]">
                <span className="text-4xl text-bo-600"><Frac n={i + 1} d={5} /></span>
                <div>
                  <h3 className="text-2xl">{name}</h3>
                  <p className="mt-1">{body}</p>
                </div>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section className="mx-auto grid max-w-6xl gap-10 px-4 py-14 md:grid-cols-2">
        <div>
          <h2 className="text-3xl">Bố mẹ biết con hiểu tới đâu</h2>
          <p className="mt-3 max-w-prose">
            Sau mỗi buổi có một báo cáo đọc trong một phút: phần con đã giảng rõ, phần nên ôn thêm, và con kiểm tra lời Bơ thế nào. Không điểm số, không xếp hạng.
          </p>
        </div>
        <div>
          <h2 className="text-3xl">Kiến thức đúng không do AI viết ra</h2>
          <p className="mt-3 max-w-prose">
            Phép tính phân số do chương trình kiểm tra. Lời giải thích đúng nằm trong Thẻ Sự Thật soạn theo sách giáo khoa. AI giúp Bơ hiểu lời con và nói chuyện tự nhiên, nên đôi khi có thể hiểu nhầm con.
          </p>
        </div>
        <div>
          <h2 className="text-3xl">Giọng nói của con không bị lưu</h2>
          <p className="mt-3 max-w-prose">
            Tiếng nói được đổi thành chữ rồi bỏ ngay. Số điện thoại, địa chỉ và tên thật được tự động che trước khi gửi tới dịch vụ AI.{" "}
            <Link href="/privacy/" className="font-bold underline underline-offset-4">Xem chi tiết</Link>
          </p>
        </div>
        <div>
          <h2 className="text-3xl">Đang trong giai đoạn thử nghiệm</h2>
          <p className="mt-3 max-w-prose">Hiện có ba bài phân số của Toán lớp 4. Nội dung bài đang chờ giáo viên duyệt trước khi mở cho học sinh.</p>
        </div>
      </section>
    </main>
  );
}
