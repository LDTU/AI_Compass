"use client";

import { useEffect } from "react";
import { crash } from "@/copy/crash";

/** Lỗi ngoài dự tính ở bất kỳ trang nào: buổi học vẫn còn trên server, tải lại là tiếp tục được. */
export default function Failure({ error }: { error: Error }) {
  useEffect(() => console.error(error), [error]);
  return (
    <main className="paper-grid grid min-h-dvh place-items-center p-5">
      <div className="flex max-w-md flex-col items-center gap-5 text-center text-kid">
        <h1 className="text-3xl">{crash.title}</h1>
        <p>{crash.body}</p>
        <button type="button" onClick={() => location.reload()} className="min-h-14 rounded-full bg-bo-600 px-6 font-display text-xl font-bold text-white shadow-press">
          {crash.again}
        </button>
      </div>
    </main>
  );
}
