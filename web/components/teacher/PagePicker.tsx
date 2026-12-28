"use client";

import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { lessons as copy } from "@/copy/lessons";
import { get, post } from "@/lib/api";
import { documentInfo, draftInfo, MAX_PAGES, pageProblem } from "@/lib/lessons";
import { Button, cx, HOVER, Notice } from "../ui/ui";
import { Card, Dock, Field, Page, Problem } from "../parent/ui";
import { SourcePages } from "./SourcePages";

const t = copy.pages;

export function PagePicker({ id }: { id: string }) {
  const router = useRouter();
  const { data, error } = useQuery({ queryKey: ["document", id], queryFn: () => get(documentInfo, `/documents/${id}`) });
  const [pages, setPages] = useState<{ from: string; to: string; title?: string }>({ from: "", to: "" });
  const [failure, setFailure] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [from, to] = [Number(pages.from), Number(pages.to)];
  const filled = !!pages.from && !!pages.to;
  const wrong = data && filled ? pageProblem(from, to, data.page_count) : null;
  const ready = data && filled && !wrong;

  function start() {
    setFailure(null);
    setBusy(true);
    post(draftInfo, `/documents/${id}/drafts`, { page_from: from, page_to: to, title: pages.title })
      .then((d) => router.push(`/teacher/lessons/?draft=${d.draft_id}`))
      .catch((e) => { setFailure(e); setBusy(false); });
  }
  return (
    <Page title={t.title} back={{ href: "/teacher/lessons/", label: copy.toList }}>
      <Problem error={error} />
      {!data && !error && <p role="status">{copy.loading}</p>}
      {data && (
        <>
          <p className="break-words">{data.file_name}</p>
          {data.ai_mock && <Notice tone="warn">{copy.mock.ahead}</Notice>}
          {data.lessons.length ? (
            <section className="flex flex-col gap-3">
              <h2 className="text-2xl">{t.found}</h2>
              <ul className="flex flex-col gap-2">
                {data.lessons.map((l) => {
                  const last = Math.min(l.to, l.from + MAX_PAGES - 1);
                  const chosen = from === l.from && to === last;
                  return (
                    <li key={`${l.from}-${l.title}`}>
                      <button type="button" aria-pressed={chosen} onClick={() => setPages({ from: String(l.from), to: String(last), title: l.title.slice(0, 160) })} className={cx("flex min-h-touch w-full flex-wrap items-baseline justify-between gap-x-4 rounded-field border-2 px-4 py-3 text-left", HOVER, chosen ? "border-bo-600 bg-bo-100" : "border-line-strong bg-white")}>
                        <span className="font-bold">{l.title}</span>
                        <span className="text-ink-soft">{t.lesson(l.from, last)}</span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </section>
          ) : <Notice>{t.none}</Notice>}
          <Card className="flex flex-col gap-3">
            <h2 className="text-xl">{t.manual}</h2>
            <div className="grid grid-cols-2 gap-4">
              <Field id="page-from" label={t.from} type="number" inputMode="numeric" min={1} max={data.page_count} value={pages.from} onChange={(e) => setPages({ from: e.target.value, to: pages.to })} />
              <Field id="page-to" label={t.to} type="number" inputMode="numeric" min={1} max={data.page_count} value={pages.to} onChange={(e) => setPages({ from: pages.from, to: e.target.value })} />
            </div>
            <p className="text-ink-soft">{t.pageHint}</p>
            {wrong && <p role="alert" className="font-semibold text-fix-700">{wrong === "limit" ? t.limit(MAX_PAGES) : t.outside(data.page_count)}</p>}
          </Card>
          {ready && data.scanned_pages.some((n) => n >= from && n <= to) && <Notice>{t.scanned}</Notice>}
          {ready && <SourcePages document={id} from={from} to={to} />}
          <Problem error={failure} />
          {ready && <Dock><Button isBusy={busy} onPress={start}>{t.start(to - from + 1)}</Button></Dock>}
        </>
      )}
    </Page>
  );
}
