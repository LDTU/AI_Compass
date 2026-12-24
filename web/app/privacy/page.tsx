import type { Metadata } from "next";
import Link from "next/link";
import { shared } from "@/copy/shared";
import { privacy as t, site } from "@/copy/site";

export const metadata: Metadata = { title: site.pages.privacy };

// `display: block` làm mất nghĩa bảng với trình đọc màn hình, nên ghi rõ `role` từng phần
export default function Privacy() {
  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-6 px-4 py-8">
      <Link href="/" className="self-start py-3 font-semibold underline underline-offset-4">{shared.brand}</Link>
      <h1 className="text-4xl">{t.title}</h1>
      <p>{t.lead}</p>
      {/* Điện thoại: mỗi loại dữ liệu là một khối xếp dọc, không phải kéo ngang mới thấy cột cuối */}
      <table role="table" className="block rounded-panel border-2 border-line bg-white text-left md:table md:border-separate md:border-spacing-0">
        <thead role="rowgroup" className="font-display text-lg max-md:sr-only">
          <tr role="row">{t.columns.map((c) => <th key={c} role="columnheader" scope="col" className="p-4">{c}</th>)}</tr>
        </thead>
        <tbody role="rowgroup" className="max-md:block">
          {t.rows.map((row) => (
            <tr key={row[0]} role="row" className="align-top max-md:block max-md:border-line max-md:p-4 max-md:not-first:border-t-2">
              {row.map((cell, i) => (
                <td key={i} role="cell" className="border-line max-md:block md:border-t-2 md:p-4">
                  {i > 0 && <span aria-hidden className="text-ink-soft md:hidden">{t.columns[i]}: </span>}
                  <span className={i ? undefined : "max-md:font-bold"}>{cell}</span>
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {t.sections.map((s) => (
        <section key={s.title}>
          <h2 className="text-2xl">{s.title}</h2>
          <p className="mt-2">{s.body}</p>
        </section>
      ))}
    </main>
  );
}
