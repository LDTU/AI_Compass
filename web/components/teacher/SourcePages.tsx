"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { lessons as t } from "@/copy/lessons";
import { request } from "@/lib/api";
import { Problem } from "../parent/ui";

/** Ảnh các trang gốc, cuộn ngang. Ảnh cần đăng nhập mới xem được nên không đặt thẳng vào `src`. */
export function SourcePages({ document, from, to }: { document: string; from: number; to: number }) {
  const numbers = Array.from({ length: to - from + 1 }, (_, i) => from + i);
  return (
    <ul tabIndex={0} aria-label={t.pages.preview} className="-mx-4 flex snap-x scroll-px-4 gap-3 overflow-x-auto px-4 pb-3 md:mx-0 md:px-0">
      {numbers.map((n) => <li key={n} className="w-[min(82vw,26rem)] shrink-0 snap-start"><PageImage document={document} n={n} /></li>)}
    </ul>
  );
}

function PageImage({ document, n }: { document: string; n: number }) {
  const { data, error } = useQuery({
    queryKey: ["page", document, n],
    queryFn: () => request(`/documents/${document}/pages/${n}`).then((r) => r.blob()),
    staleTime: Infinity,
  });
  const [src, setSrc] = useState<string>();
  useEffect(() => {
    if (!data) return;
    const url = URL.createObjectURL(data);
    setSrc(url); // eslint-disable-line react-hooks/set-state-in-effect -- địa chỉ blob phải được thu hồi khi gỡ ảnh
    return () => URL.revokeObjectURL(url);
  }, [data]);
  return (
    <figure className="flex flex-col gap-1">
      <figcaption className="font-semibold">{t.pages.page(n)}</figcaption>
      <Problem error={error} />
      {/* eslint-disable-next-line @next/next/no-img-element -- ảnh lấy từ API, không qua bộ tối ưu của Next */}
      {src ? <img src={src} alt={t.pages.page(n)} className="w-full rounded-field border-2 border-line-strong bg-white" /> : !error && <div className="aspect-[3/4] w-full rounded-field border-2 border-line bg-paper" />}
    </figure>
  );
}
