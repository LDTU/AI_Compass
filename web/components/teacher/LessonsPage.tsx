"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { lessons as t } from "@/copy/lessons";
import { get, request, watchdog } from "@/lib/api";
import { documentInfo, MAX_MB, shelf, type DraftStatus } from "@/lib/lessons";
import { useRole } from "@/lib/use-auth";
import { Button, ButtonLink, cx, HOVER } from "../ui/ui";
import { Card, day, Field, goTo, Page, Problem } from "../parent/ui";
import { DraftPage } from "./DraftPage";
import { PagePicker } from "./PagePicker";

const UPLOAD_MS = 10 * 60_000;

/** Một trang cho cả ba bước; web là file tĩnh nên bước nằm ở phần `?…` của địa chỉ. */
export function LessonsPage() {
  const me = useRole("teacher");
  const query = useSearchParams();
  const [draft, document] = [query.get("draft"), query.get("document")];
  if (!me) return null;
  if (draft) return <DraftPage key={draft} id={draft} />;
  if (document) return <PagePicker key={document} id={document} />;
  return <Shelf />;
}

function Shelf() {
  const client = useQueryClient();
  const { data, error } = useQuery({
    queryKey: ["shelf"], queryFn: () => get(shelf, "/documents"), staleTime: 0,
    refetchInterval: ({ state }) => (state.data?.drafts.some((d) => ["generating", "approved"].includes(d.status)) ? 4000 : false),
  });
  const [failure, setFailure] = useState<unknown>(null);
  const remove = (path: string) => {
    setFailure(null);
    request(path, { method: "DELETE" }).then(() => client.invalidateQueries({ queryKey: ["shelf"] })).catch(setFailure);
  };
  return (
    <Page title={t.title} back={{ href: "/teacher/", label: t.toClass }}>
      <Problem error={error ?? failure} />
      {!data && !error && <p role="status">{t.loading}</p>}
      {!!data?.drafts.length && (
        <section className="flex flex-col gap-3">
          <h2 className="text-2xl">{t.drafts}</h2>
          <ul className="flex flex-col gap-3">
            {data.drafts.map((d) => (
              <li key={d.draft_id}>
                <Link href={`/teacher/lessons/?draft=${d.draft_id}`} className={cx("flex flex-wrap items-center justify-between gap-x-4 gap-y-2 rounded-panel border-2 border-line-strong bg-white p-4 shadow-press active:translate-y-1 active:shadow-none", HOVER)}>
                  <span className="min-w-0 flex-1 basis-60">
                    <span className="block font-display text-xl font-bold break-words">{d.title ?? t.untitled}</span>
                    <span className="block break-words text-ink-soft">{d.source_label}</span>
                  </span>
                  <Status status={d.status} />
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
      {!!data?.documents.length && (
        <section className="flex flex-col gap-3">
          <h2 className="text-2xl">{t.documents}</h2>
          {data.documents.map((d) => (
            <Card key={d.document_id} className="flex flex-col gap-3">
              <div>
                <h3 className="text-xl break-words">{d.file_name}</h3>
                <p className="text-ink-soft">{t.about(d.page_count, d.grade, day(d.expires_at))}</p>
              </div>
              <ButtonLink tone="paper" href={`/teacher/lessons/?document=${d.document_id}`}>{t.choose}</ButtonLink>
              <Sure label={t.removeDocument} sure={t.removeSure} onPress={() => remove(`/documents/${d.document_id}`)} />
            </Card>
          ))}
        </section>
      )}
      <Upload />
    </Page>
  );
}

const LOOK: Partial<Record<DraftStatus, string>> = {
  published: "bg-done-bg text-done", pending_review: "bg-truth-50 text-truth-700", audit_failed: "bg-fuzzy-bg text-fuzzy", failed: "bg-fuzzy-bg text-fuzzy",
};
export const Status = ({ status }: { status: DraftStatus }) => (
  <span className={cx("rounded-full border-2 border-current px-3 py-1 font-semibold", LOOK[status] ?? "bg-paper text-ink-soft")}>{t.status[status]}</span>
);

/** Việc không lấy lại được thì hỏi lại ngay trên nút, bấm ra ngoài là thôi. */
export function Sure({ label, sure, onPress }: { label: string; sure: string; onPress: () => void }) {
  const [asked, setAsked] = useState(false);
  return (
    <span className="contents" onBlur={() => setAsked(false)}>
      <Button tone="quiet" size="flush" className="self-start" onPress={() => { if (asked) onPress(); setAsked(!asked); }}>{asked ? sure : label}</Button>
    </span>
  );
}

function Upload() {
  const router = useRouter();
  const u = t.upload;
  const [file, setFile] = useState<File | null>(null);
  const [grade, setGrade] = useState("4");
  const [series, setSeries] = useState("ket-noi-tri-thuc");
  const [rights, setRights] = useState(false);
  const [problem, setProblem] = useState<{ file?: string; rights?: string }>({});
  const [failure, setFailure] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function send() {
    const wrong = { file: !file ? u.needFile : file.size > MAX_MB * 1024 ** 2 ? u.tooBig : undefined, rights: rights ? undefined : u.needRights };
    setProblem(wrong);
    if (wrong.file || wrong.rights) return goTo(wrong.file ? "pdf" : "rights");
    const form = new FormData();
    form.set("grade", grade);
    form.set("textbook_series", series);
    form.set("rights_confirmed", "true");
    form.set("file", file!);
    setFailure(null);
    setBusy(true);
    const limit = watchdog(UPLOAD_MS); // file lớn trên mạng trường: lâu hơn hẳn các lời gọi khác
    try {
      const response = await request("/documents", { method: "POST", body: form, signal: limit.signal });
      router.push(`/teacher/lessons/?document=${documentInfo.parse(await response.json()).document_id}`);
    } catch (error) {
      setFailure(limit.signal.aborted ? limit.signal.reason : error);
      setBusy(false);
    } finally {
      limit.stop();
    }
  }
  return (
    <Card>
      <form noValidate className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (!busy) void send(); }}>
        <h2 className="text-2xl">{u.title}</h2>
        <Field id="pdf" type="file" accept="application/pdf,.pdf" label={u.file} hint={u.fileHint} error={problem.file} className="w-full rounded-field border-2 border-line-strong bg-white p-2 file:mr-3 file:min-h-touch file:rounded-full file:border-0 file:bg-bo-100 file:px-4 file:font-bold" onChange={(e) => { setFile(e.target.files?.[0] ?? null); setProblem((p) => ({ ...p, file: undefined })); }} />
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="grade" label={u.grade} value={grade} onChange={(e) => setGrade(e.target.value)}>
            {t.grades.map((g) => <option key={g.value} value={g.value}>{g.name}</option>)}
          </Field>
          <Field id="series" label={u.series} value={series} onChange={(e) => setSeries(e.target.value)}>
            {Object.entries(t.series).map(([value, name]) => <option key={value} value={value}>{name}</option>)}
          </Field>
        </div>
        <Tick id="rights" checked={rights} error={problem.rights} onChange={(on) => { setRights(on); setProblem((p) => ({ ...p, rights: undefined })); }}>{u.rights}</Tick>
        <Problem error={failure} />
        <Button type="submit" isBusy={busy}>{busy ? u.sending : u.send}</Button>
        <p className="text-ink-soft">{u.note}</p>
      </form>
    </Card>
  );
}

export function Tick({ id, checked, onChange, error, children }: { id: string; checked: boolean; onChange: (on: boolean) => void; error?: string; children: string }) {
  return (
    <div>
      <label className="flex min-h-touch cursor-pointer items-start gap-3 py-2">
        <input id={id} type="checkbox" checked={checked} aria-invalid={!!error} aria-describedby={error && `${id}-error`} onChange={(e) => onChange(e.target.checked)} className="mt-0.5 size-6 shrink-0 accent-bo-600" />
        <span>{children}</span>
      </label>
      {error && <p id={`${id}-error`} className="font-semibold text-fix-700">{error}</p>}
    </div>
  );
}

