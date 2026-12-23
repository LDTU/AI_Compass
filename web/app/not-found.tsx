import { lost } from "@/copy/crash";

export default function NotFound() {
  return (
    <main className="paper-grid grid min-h-dvh place-items-center p-5">
      <div className="flex max-w-md flex-col items-center gap-5 text-center">
        <h1 className="text-3xl">{lost.title}</h1>
        <p>{lost.body}</p>
        {/* Thẻ <a> thường: <Link> sẽ kéo thêm JS vào mọi trang */}
        {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
        <a href="/" className="inline-flex min-h-14 items-center rounded-full bg-bo-600 px-6 font-display text-xl font-bold text-white shadow-press">{lost.home}</a>
      </div>
    </main>
  );
}
