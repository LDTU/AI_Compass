import type { Meta, StoryObj } from "@storybook/nextjs-vite";
import { useState } from "react";
import { ReportView } from "@/components/parent/ReportView";
import { Card, Field } from "@/components/parent/ui";
import { Button, Notice, Sheet } from "@/components/ui/ui";
import { sampleDisclaimer, sampleReport } from "@/copy/sample-report";

export default { title: "Phụ huynh" } satisfies Meta;
type Story = StoryObj;

export const BaoCao: Story = { name: "Báo cáo", render: () => <div className="max-w-2xl"><ReportView content={sampleReport} disclaimer={sampleDisclaimer} /></div> };
export const BaoCaoBuoiSau: Story = {
  name: "Báo cáo buổi sau của cùng bài",
  render: () => <div className="max-w-2xl"><ReportView content={sampleReport} disclaimer={sampleDisclaimer} change={{ since: "2026-12-22T12:30:00Z", clearer: ["So sánh hai phân số cùng tử số"], slipped: ["Nêu được ví dụ so sánh đúng"] }} /></div>,
};
export const BaoCaoCanhBao: Story = {
  name: "Báo cáo có lời nhắn an toàn",
  render: () => <div className="max-w-2xl"><ReportView disclaimer={sampleDisclaimer} content={{ ...sampleReport, completed: false, safety_notice: { text: "Trong buổi học, con có nói một điều khiến Bơ dừng bài để con nghỉ. Bố mẹ dành thời gian trò chuyện nhẹ nhàng với con nhé.", helpline: "Tổng đài quốc gia bảo vệ trẻ em 111 (miễn phí, 24/7)" } }} /></div>,
};

export const ONhap: Story = {
  name: "Ô nhập",
  render: () => (
    <div className="flex max-w-md flex-col gap-5">
      <Field id="a" label="Biệt danh của con" hint="Chọn tên vui, không phải tên thật." />
      <Field id="b" label="Năm sinh" defaultValue="1917" error="Kiểm tra lại năm sinh." />
      <Field id="c" label="Bạn là"><option>Mẹ</option><option>Bố</option></Field>
    </div>
  ),
};

export const TheVaThongBao: Story = {
  name: "Thẻ và thông báo",
  render: () => (
    <div className="flex max-w-md flex-col gap-4">
      <Card>Thẻ thường</Card>
      <Card chosen>Thẻ đang chọn</Card>
      <Notice>Thông tin thường</Notice>
      <Notice tone="done">Đã chép tin nhắn.</Notice>
      <Notice tone="warn">Chưa lưu được, thử lại sau.</Notice>
      <Button isBusy>Đang gửi</Button>
    </div>
  ),
};

function Dialog() {
  const [open, setOpen] = useState(false);
  return (
    <div>
      <Button tone="paper" onPress={() => setOpen(true)}>Mở hộp thoại</Button>
      <Sheet title="Rút đồng ý?" open={open} onClose={() => setOpen(false)}>
        <p>Mục này ngừng hiệu lực ngay.</p>
        <Button onPress={() => setOpen(false)}>Rút đồng ý</Button>
        <Button tone="paper" onPress={() => setOpen(false)}>Giữ nguyên</Button>
      </Sheet>
    </div>
  );
}
export const HopThoai: Story = { name: "Hộp thoại", render: () => <Dialog /> };
