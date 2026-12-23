import { ButtonLink } from "@/components/ui/ui";

export default function NotFound() {
  return (
    <main className="paper-grid grid min-h-dvh place-items-center p-5">
      <div className="flex max-w-md flex-col items-center gap-5 text-center">
        <h1 className="text-3xl">Không có trang này</h1>
        <p>Địa chỉ có thể đã gõ nhầm hoặc trang đã đổi chỗ.</p>
        <ButtonLink href="/">Về trang đầu</ButtonLink>
      </div>
    </main>
  );
}
