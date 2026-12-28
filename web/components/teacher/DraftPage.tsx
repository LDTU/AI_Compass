"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { lessons as copy } from "@/copy/lessons";
import { get, patch, post, request } from "@/lib/api";
import { draftInfo, type DraftInfo, type Lesson } from "@/lib/lessons";
import { Button, ButtonLink, Notice } from "../ui/ui";
import { Card, Dock, Empty, Field, goTo, Page, Problem, Sure } from "../parent/ui";
import { GiveToClass } from "./GiveToClass";
import { Status } from "./LessonsPage";
import { LessonHead, PartCard } from "./PartCard";
import { ReportProblem } from "./ReportProblem";
import { SourcePages } from "./SourcePages";

const t = copy.draft;
const WAITING = ["generating", "approved"];

export function DraftPage({ id }: { id: string }) {
  const client = useQueryClient();
  const router = useRouter();
  const key = ["draft", id];
  const { data, error } = useQuery({
    queryKey: key, queryFn: () => get(draftInfo, `/drafts/${id}`), staleTime: 0, refetchOnWindowFocus: false,
    refetchInterval: ({ state }) => (state.data && WAITING.includes(state.data.status) ? 2500 : false),
  });
  const [failure, setFailure] = useState<unknown>(null);
  const [busy, setBusy] = useState("");

  /** Chạy một việc rồi hiện bản server trả về: trạng thái và danh sách lỗi luôn là của server. */
  async function run(name: string, work: () => Promise<DraftInfo>): Promise<boolean> {
    setFailure(null);
    setBusy(name);
    try {
      client.setQueryData(key, await work());
      return true;
    } catch (e) {
      setFailure(e);
      void client.invalidateQueries({ queryKey: key });
      return false;
    } finally {
      setBusy("");
    }
  }
  const act = (name: string, body?: unknown) => run(name, () => post(draftInfo, `/drafts/${id}/${name}`, body));
  const save = (lesson: Lesson) => run("save", () => patch(draftInfo, `/drafts/${id}`, { draft: lesson, updated_at: data!.updated_at }));
  const remove = () => request(`/drafts/${id}`, { method: "DELETE" }).then(() => router.replace("/teacher/lessons/")).catch(setFailure);

  const back = { href: "/teacher/lessons/", label: copy.toList };
  if (!data) return <Page title={copy.title} back={back}><Problem error={error} />{!error && <p role="status">{copy.loading}</p>}</Page>;
  const { status, draft } = data;
  const review = status === "audit_failed" || status === "pending_review";
  return (
    <Page title={draft?.title ?? copy.untitled} back={back}>
      <div className="flex flex-wrap items-center gap-3"><Status status={status} /><p className="break-words text-ink-soft">{data.source_label}</p></div>
      <Problem error={error ?? failure} />
      {data.mock && status !== "generating" && <Notice tone="warn">{copy.mock.draft}</Notice>}
      {status === "generating" && <Empty mood="thinking" status>{t.generating}</Empty>}
      {status === "failed" && (
        <>
          <Notice tone="warn">{t.failed}</Notice>
          {data.document_id ? <Button isBusy={busy === "redraft"} onPress={() => void act("redraft", {})}>{t.again}</Button> : <p>{t.sourceGone}</p>}
        </>
      )}
      {status === "refused" && data.refusal && <Refused data={data} refusal={data.refusal} busy={busy} act={act} />}
      {status === "approved" && <Notice tone="done">{t.approved}</Notice>}
      {status === "published" && <Notice tone="done">{t.published}</Notice>}
      {status === "published" && data.concept_code && <GiveToClass lesson={data.concept_code} />}
      {status === "withdrawn" && draft && (
        <>
          <Notice>{t.withdrawn}</Notice>
          <Button isBusy={busy === "save"} onPress={() => void save(draft)}>{t.reopen}</Button>
        </>
      )}
      {draft && !["generating", "failed"].includes(status) && (
        <Review key={data.updated_at} data={data} lesson={draft} editable={review} busy={busy} save={save} act={act} />
      )}
      {draft && data.findings.every((f) => !f.blocking) && !["generating", "failed"].includes(status) && <Yaml id={id} title={draft.title} />}
      {["approved", "published"].includes(status) && <Sure label={t.withdraw} sure={t.withdrawSure} onPress={() => void act("withdraw")} />}
      {["failed", "refused", "audit_failed", "pending_review", "withdrawn"].includes(status) && <Sure label={copy.removeDraft} sure={copy.removeSure} onPress={() => void remove()} />}
    </Page>
  );
}

type ReviewProps = {
  data: DraftInfo; lesson: Lesson; editable: boolean; busy: string;
  save: (lesson: Lesson) => Promise<boolean>; act: (name: string, body?: unknown) => Promise<boolean>;
};
/** Đọc, sửa, quyết định trên cùng một màn. Bản đổi thì các dấu "đã đọc" tính lại từ đầu, trừ phần không đụng tới. */
function Review({ data, lesson, editable, busy, save, act }: ReviewProps) {
  const [read, setRead] = useState<number[]>([]);
  const [editing, setEditing] = useState<number | null>(null); // 0 là phần mở bài
  const [source, setSource] = useState(false);
  const errors = data.findings.filter((f) => f.blocking);
  const blocking = errors.length;
  const left = lesson.parts.length - read.length;
  const edit = (n: number) => (editable && editing === null ? () => setEditing(n) : undefined);

  return (
    <>
      {blocking > 0 && <Notice tone="warn">{t.blocked(blocking, [...new Set(errors.flatMap((f) => f.part ?? []))].sort())}</Notice>}
      <section className="flex flex-col gap-3">
        <h2 className="text-2xl">{t.source}</h2>
        {data.document_id ? <Button tone="paper" onPress={() => setSource(!source)}>{source ? t.hideSource : t.showSource}</Button> : <p>{t.sourceGone}</p>}
        {source && data.document_id && <SourcePages document={data.document_id} from={data.page_from} to={data.page_to} />}
      </section>
      <ReviewSummary notes={data.review} />
      <LessonHead draft={data.draft_id} lesson={lesson} findings={data.findings.filter((f) => !f.part)} editing={editing === 0} busy={busy === "save"} onEdit={edit(0)} onCancel={() => setEditing(null)} onSave={(head) => void save({ ...lesson, ...head })} />
      {lesson.parts.map((part, i) => (
        <PartCard
          key={i} draft={data.draft_id} n={i + 1} part={part}
          findings={data.findings.filter((f) => f.part === i + 1)} notes={(data.review ?? []).filter((n) => n.part === i + 1)}
          editing={editing === i + 1} busy={busy === "save"} onEdit={edit(i + 1)} onCancel={() => setEditing(null)}
          onSave={(next) => void save({ ...lesson, parts: lesson.parts.map((p, k) => (k === i ? next : p)) })}
          read={editable && editing === null ? read.includes(i + 1) : undefined}
          onRead={(on) => setRead(on ? [...read, i + 1] : read.filter((n) => n !== i + 1))}
        />
      ))}
      {editable && editing === null && (
        <>
          <Card className="flex flex-col gap-3">
            <h2 className="text-2xl">{t.decide}</h2>
            <p>{t.responsible}</p>
            {data.document_id && <SendBack open={t.sendBack} label={t.sendBackWhy} hint={t.sendBackHint} busy={busy} act={act} />}
          </Card>
          <Dock>
            {(blocking > 0 || left > 0) && <p id="not-yet">{blocking ? t.needFix : t.needParts(left)}</p>}
            <Button isDisabled={blocking > 0 || left > 0} isBusy={busy === "approve"} onPress={() => void act("approve", { updated_at: data.updated_at, parts_checked: read })}>{t.approve}</Button>
          </Dock>
        </>
      )}
    </>
  );
}

/** Nhờ AI soạn lại, bắt buộc nói vài chữ để AI biết cần đổi gì. */
function SendBack({ open, label, hint, busy, act }: { open: string; label: string; hint: string } & Pick<ReviewProps, "busy" | "act">) {
  const [why, setWhy] = useState<string | null>(null);
  const [problem, setProblem] = useState("");
  if (why === null) return <Button tone="paper" onPress={() => { setWhy(""); requestAnimationFrame(() => goTo("why")); }}>{open}</Button>;
  function send(note: string) {
    if (note.length >= 3) return void act("redraft", { note });
    setProblem(t.sendBackNeed);
    goTo("why");
  }
  return (
    <form noValidate className="flex flex-col gap-3" onSubmit={(e) => { e.preventDefault(); send(why.trim()); }}>
      <Field id="why" label={label} hint={hint} error={problem} maxLength={500} value={why} onChange={(e) => { setWhy(e.target.value); setProblem(""); }} />
      <Button tone="paper" type="submit" isBusy={busy === "redraft"}>{t.sendBackGo}</Button>
    </form>
  );
}

/** Trang không dạy Toán tiểu học: nói lý do, mời chọn trang khác. AI đọc nhầm thì giáo viên chỉ chỗ cho nó. */
function Refused({ data, refusal, busy, act }: { data: DraftInfo; refusal: NonNullable<DraftInfo["refusal"]> } & Pick<ReviewProps, "busy" | "act">) {
  const r = copy.refused;
  return (
    <>
      <Notice tone="warn">{r[refusal.code]}</Notice>
      {refusal.note && <p className="break-words">{r.saw} {refusal.note}</p>}
      {data.document_id ? (
        <>
          <ButtonLink href={`/teacher/lessons/?document=${data.document_id}`}>{r.other}</ButtonLink>
          <SourcePages document={data.document_id} from={data.page_from} to={data.page_to} />
          <SendBack open={r.insist} label={r.insistWhy} hint={r.insistHint} busy={busy} act={act} />
        </>
      ) : <p>{t.sourceGone}</p>}
      <ReportProblem draft={data.draft_id} part={0} />
    </>
  );
}

function ReviewSummary({ notes }: { notes: DraftInfo["review"] }) {
  const r = copy.review;
  if (!notes) return <Notice>{r.missing}</Notice>;
  return <Notice>{notes.length ? r.summary(notes.length, [...new Set(notes.map((n) => n.part))].sort()) : r.clean}</Notice>;
}

function Yaml({ id, title }: { id: string; title: string }) {
  const [failure, setFailure] = useState<unknown>(null);
  async function download() {
    setFailure(null);
    try {
      const url = URL.createObjectURL(await (await request(`/drafts/${id}/yaml`)).blob());
      Object.assign(document.createElement("a"), { href: url, download: `${title}.zip` }).click();
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
    } catch (e) {
      setFailure(e);
    }
  }
  return (
    <>
      <Button tone="quiet" size="flush" className="self-start" onPress={() => void download()}>{t.yaml}</Button>
      <Problem error={failure} />
    </>
  );
}
