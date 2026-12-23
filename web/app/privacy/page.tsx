import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Dữ liệu của con" };

const ROWS = [
  ["Email hoặc số điện thoại của bố mẹ", "Đăng nhập", "Tới khi xóa tài khoản, được mã hóa"],
  ["Biệt danh, năm sinh của con", "Bơ gọi tên, xác định cần hỏi ý kiến con", "Tới khi yêu cầu xóa"],
  ["Tên thật của con (nếu bố mẹ nhập)", "Che đi khi con lỡ gõ tên mình", "Tới khi yêu cầu xóa, được mã hóa"],
  ["Lời con dạy Bơ, đã che thông tin riêng", "Bơ trả lời, Sổ tay, báo cáo", "Tối đa 12 tháng"],
  ["Tiếng nói của con", "Đổi thành chữ", "Không lưu"],
  ["Mã cảnh báo an toàn, không kèm lời con", "Người phụ trách an toàn trẻ em xem xét", "Theo quy trình bảo vệ trẻ em"],
] as const;

export default function Privacy() {
  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-6 px-4 py-8">
      <Link href="/" className="self-start py-3 font-semibold underline underline-offset-4">Học Trò AI</Link>
      <h1 className="text-4xl">Dữ liệu của con</h1>
      <p>Bản mô tả ngắn cho giai đoạn thử nghiệm. Văn bản chính thức cần được luật sư rà soát trước khi mở rộng.</p>
      <div className="overflow-x-auto rounded-2xl border-2 border-line bg-white">
        <table className="w-full min-w-xl text-left">
          <thead className="bg-paper font-display text-lg">
            <tr><th className="p-4">Dữ liệu</th><th className="p-4">Dùng để</th><th className="p-4">Lưu bao lâu</th></tr>
          </thead>
          <tbody>
            {ROWS.map((r) => <tr key={r[0]} className="border-t-2 border-line align-top">{r.map((c) => <td key={c} className="p-4">{c}</td>)}</tr>)}
          </tbody>
        </table>
      </div>
      <section>
        <h2 className="text-2xl">Ai nhận dữ liệu</h2>
        <p className="mt-2">Dịch vụ AI nhận lời con sau khi đã che thông tin riêng. Dịch vụ giọng nói nhận tiếng con nếu bố mẹ và con đồng ý nói chuyện bằng giọng. Giáo viên chỉ nhận bảng tiến độ khi gia đình đồng ý chia sẻ với đúng giáo viên đó. Không bán dữ liệu, không quảng cáo.</p>
      </section>
      <section>
        <h2 className="text-2xl">Khi con gặp chuyện khó</h2>
        <p className="mt-2">Nếu con nói điều cho thấy con đang buồn hoặc không an toàn, Bơ dừng bài, khuyên con nói với người lớn con tin và đưa số 111. Một số tín hiệu được chuyển cho người phụ trách an toàn trẻ em của đội xem xét. Bơ không theo dõi trực tiếp và không thay thế người lớn.</p>
      </section>
      <section>
        <h2 className="text-2xl">Quyền của bố mẹ và con</h2>
        <p className="mt-2">Vào Dữ liệu và đồng ý trong hồ sơ gia đình để rút từng mục hoặc yêu cầu xóa toàn bộ. Con cũng có thể nói không với từng mục.</p>
      </section>
    </main>
  );
}
