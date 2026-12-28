"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { teacher } from "@/copy/teacher";
import { get, request } from "@/lib/api";
import { inviteLink } from "@/lib/invite";
import type { SchoolClass } from "@/lib/schemas";
import { useRole } from "@/lib/use-auth";
import { Button, cx, HOVER, MathText, Notice, Sheet } from "../ui/ui";
import { ClassRadar } from "../parent/ClassRadar";
import { Avatar } from "../parent/Profiles";
import { Card, day, Field, Page, Problem, Sure } from "../parent/ui";
import { ClassForm } from "./ClassForm";
import { roster, useClasses, useEditClass, useLessons, type Pupil } from "./classes";

const t = teacher.one;
const back = { href: "/teacher/", label: teacher.classes };

export function ClassPage() {
  const me = useRole("teacher");
  const id = useSearchParams().get("id");
  const { data: classes, error } = useClasses(!!me);
  if (!me) return null;
  const room = classes?.find((c) => c.class_id === id);
  if (!room) {
    return (
      <Page title={teacher.classes} back={back}>
        <Problem error={error} />
        {!error && <p role="status">{classes ? t.missing : t.loading}</p>}
      </Page>
    );
  }
  return <Room room={room} teacherName={me.profile.nickname} />;
}

function Room({ room, teacherName }: { room: SchoolClass; teacherName: string }) {
  const [editing, setEditing] = useState(false);
  return (
    <Page title={t.title(room.name)} back={back}>
      <div className="-mt-3 flex flex-wrap items-center justify-between gap-x-6">
        <p>{t.about(room.grade, teacher.students(room.student_count))}</p>
        <Button tone="quiet" size="flush" icon="edit" onPress={() => setEditing(true)}>{t.edit}</Button>
      </div>
      {/* Đổi mã hoặc đổi bài thì tin nhắn đang hiện không còn khớp: dựng lại từ đầu */}
      <Invite key={`${room.invite_code}${room.name}${room.assigned_concept_code}`} room={room} teacherName={teacherName} />
      <Assign room={room} />
      <Roster room={room} />
      {room.student_count > 0 && <ClassRadar classId={room.class_id} />}
      <Sheet title={t.edit} open={editing} onClose={() => setEditing(false)}>
        <Settings room={room} onDone={() => setEditing(false)} />
      </Sheet>
    </Page>
  );
}

/** Tin nhắn soạn sẵn để dán vào nhóm lớp. Luôn cho xem lại nguyên văn: giáo viên đứng tên gửi. */
function Invite({ room, teacherName }: { room: SchoolClass; teacherName: string }) {
  const { data: topics } = useLessons();
  const [text, setText] = useState("");
  const [copied, setCopied] = useState(false);
  async function copy(what: string) {
    setCopied(await (navigator.clipboard?.writeText(what) ?? Promise.reject()).then(() => true, () => false));
    setText(what);
  }
  const link = () => inviteLink(location.origin, room.invite_code);
  const message = () => t.text({
    className: room.name, teacher: teacherName, code: room.invite_code, link: link(),
    lesson: topics?.flatMap((x) => x.concepts).find((c) => c.code === room.assigned_concept_code)?.name,
  });
  return (
    <Card className="flex flex-col gap-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <h2 className="text-2xl">{t.invite}</h2>
        <p>{t.code} <strong className="ml-1 font-display text-3xl tracking-wider select-all">{room.invite_code}</strong></p>
      </div>
      <div className="flex flex-wrap gap-3">
        <Button size="sm" onPress={() => void copy(message())}>{t.copyMessage}</Button>
        <Button tone="paper" size="sm" onPress={() => void copy(link())}>{t.copyLink}</Button>
      </div>
      {text && (
        <>
          <Notice tone={copied ? "done" : "info"}>{copied ? t.copied : t.notCopied}</Notice>
          <blockquote aria-label={t.message} className="max-h-72 overflow-y-auto rounded-field border-2 border-line bg-paper px-4 py-3 break-words whitespace-pre-line select-all" tabIndex={0}>{text}</blockquote>
        </>
      )}
    </Card>
  );
}

function Assign({ room }: { room: SchoolClass }) {
  const { data: topics } = useLessons();
  const edit = useEditClass();
  const [saved, setSaved] = useState(false);
  const [failure, setFailure] = useState<unknown>(null);
  if (!topics) return null;
  const all = topics.flatMap((x) => x.concepts);
  const groups = [[t.mine, true], [t.library, false]] as const;
  function choose(code: string) {
    setSaved(false);
    setFailure(null);
    edit(room.class_id, { assigned_concept_code: code || null }).then(() => setSaved(true)).catch(setFailure);
  }
  return (
    <Card className="flex flex-col gap-3">
      {/* Bài đã thu hồi thì không còn trong danh sách: coi như chưa giao */}
      <Field id="assign" label={t.assign} hint={t.assignHint} value={all.find((c) => c.code === room.assigned_concept_code)?.code ?? ""} onChange={(e) => choose(e.target.value)}>
        <option value="">{t.none}</option>
        {groups.map(([label, own]) => {
          const lessons = topics.filter((x) => x.from_teacher === own).flatMap((x) => x.concepts);
          return lessons.length > 0 && <optgroup key={label} label={label}>{lessons.map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}</optgroup>;
        })}
      </Field>
      {saved && <p role="status" className="font-semibold text-done">{t.saved}</p>}
      <Problem error={failure} />
    </Card>
  );
}

const line = (p: Pupil) =>
  !p.lessons ? t.notShared : !p.lessons.length ? t.notStarted : t.summary(p.lessons.length, p.lessons.reduce((n, l) => n + l.practice.length, 0));

function Roster({ room }: { room: SchoolClass }) {
  const client = useQueryClient();
  const [open, setOpen] = useState<string | null>(null);
  const [failure, setFailure] = useState<unknown>(null);
  const { data, error } = useQuery({ queryKey: ["roster", room.class_id], queryFn: () => get(roster, `/classes/${room.class_id}/students`), staleTime: 0 });
  const pupil = data?.students.find((s) => s.student_id === open);
  const remove = (id: string) => {
    setFailure(null);
    setOpen(null);
    request(`/classes/${room.class_id}/students/${id}`, { method: "DELETE" }).then(() => client.invalidateQueries()).catch(setFailure);
  };
  return (
    <section className="flex flex-col gap-3">
      <h2 className="text-2xl">{t.roster}</h2>
      <Problem error={error ?? failure} />
      {data?.students.length === 0 && <p>{t.empty}</p>}
      {!!data?.students.length && (
        <ul className="overflow-hidden rounded-panel border-2 border-line bg-white">
          {data.students.map((s) => (
            <li key={s.student_id} className="border-line not-first:border-t-2">
              <button type="button" onClick={() => setOpen(s.student_id)} className={cx("flex w-full flex-wrap items-baseline justify-between gap-x-4 bg-white px-4 py-3 text-left", HOVER)}>
                <span className="font-display text-lg font-bold break-words underline underline-offset-4">{s.nickname}</span>
                <span className={s.lessons?.length ? undefined : "text-ink-soft"}>{line(s)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <Sheet title={pupil?.nickname ?? ""} open={!!pupil} onClose={() => setOpen(null)}>
        {pupil && <PupilDetail pupil={pupil} onRemove={() => remove(pupil.student_id)} />}
      </Sheet>
    </section>
  );
}

function PupilDetail({ pupil, onRemove }: { pupil: Pupil; onRemove: () => void }) {
  return (
    <>
      <p className="-mt-2 flex items-center gap-3 text-ink-soft"><Avatar name={pupil.nickname} />{t.joined(day(pupil.joined_at))}</p>
      {!pupil.lessons && <p>{t.notSharedWhy}</p>}
      {pupil.lessons?.length === 0 && <p>{t.notStarted}.</p>}
      {pupil.lessons?.map((l) => (
        <div key={l.code} className="border-t-2 border-line pt-3">
          <h3 className="text-xl break-words">{l.name}</h3>
          <p>{t.understood(l.understood, l.parts)}.</p>
          {l.practice.length > 0 && <p><MathText>{t.practice(l.practice)}</MathText>.</p>}
          <p className="text-ink-soft">{t.last(l.sessions, day(l.last_at))}.</p>
        </div>
      ))}
      {!!pupil.lessons?.length && <p className="text-ink-soft">{t.noScore}</p>}
      <Sure label={t.remove} sure={t.removeSure} onPress={onRemove} />
    </>
  );
}

function Settings({ room, onDone }: { room: SchoolClass; onDone: () => void }) {
  const edit = useEditClass();
  const client = useQueryClient();
  const router = useRouter();
  const [failure, setFailure] = useState<unknown>(null);
  const remove = () => {
    setFailure(null);
    request(`/classes/${room.class_id}`, { method: "DELETE" }).then(() => {
      router.replace("/teacher/");
      return client.invalidateQueries({ queryKey: ["classes"] });
    }).catch(setFailure);
  };
  return (
    <>
      <ClassForm room={room} onSave={async (v) => { await edit(room.class_id, v); onDone(); }} />
      <div className="border-t-2 border-line pt-3">
        <Sure label={t.newCode} sure={t.newCodeSure} onPress={() => { setFailure(null); edit(room.class_id, { new_code: true }).then(onDone).catch(setFailure); }} />
        <p className="text-ink-soft">{t.newCodeWhy}</p>
      </div>
      <div className="border-t-2 border-line pt-3">
        <Sure label={t.delete} sure={t.deleteSure} onPress={remove} />
        <p className="text-ink-soft">{t.deleteWhy}</p>
      </div>
      <Problem error={failure} />
    </>
  );
}
