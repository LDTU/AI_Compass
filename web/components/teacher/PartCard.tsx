"use client";

import { useState, type ReactNode } from "react";
import { lessons as copy } from "@/copy/lessons";
import { PART_FIELDS, partProblems, placed, readField, writeField, type Finding, type Lesson, type Part, type PartField } from "@/lib/lessons";
import { Button, cx, MathText } from "../ui/ui";
import { Card, Field, goTo } from "../parent/ui";
import { Tick } from "./LessonsPage";

const t = copy.draft;
type Editing = { editing: boolean; busy: boolean; onEdit?: () => void; onCancel: () => void };

/** Lỗi phải sửa đứng trước; mục chỉ cần đọc kỹ gom lại, câu trùng thì nói một lần. */
function Findings({ list }: { list: Finding[] }) {
  const [must, read] = [true, false].map((blocking) => [...new Set(list.filter((f) => f.blocking === blocking).map((f) => f.message))]);
  return (
    <>
      {must!.length > 0 && <ul className="flex list-disc flex-col gap-1 rounded-field border-l-4 border-fix-700 bg-fuzzy-bg py-3 pr-4 pl-8">{must!.map((m) => <li key={m}>{m}</li>)}</ul>}
      {read!.length > 0 && (
        <div className="rounded-field border-l-4 border-truth-600 bg-truth-50 px-4 py-3">
          <p>{t.toRead}</p>
          <ul className="list-disc pl-5">{read!.map((m) => <li key={m}>{m}</li>)}</ul>
        </div>
      )}
    </>
  );
}

const Row = ({ label, children, strong }: { label: string; children: ReactNode; strong?: boolean }) => (
  <div>
    <dt className="text-ink-soft">{label}</dt>
    <dd className={cx("break-words", strong && "text-lg font-bold text-truth-700")}>{children}</dd>
  </div>
);

export function LessonHead({ lesson, findings, editing, busy, onEdit, onCancel, onSave }: Editing & { lesson: Lesson; findings: Finding[]; onSave: (head: Pick<Lesson, "title" | "opening">) => void }) {
  const [head, setHead] = useState({ title: lesson.title, opening: lesson.opening });
  const [tried, setTried] = useState(false);
  const field = (key: "title" | "opening", label: string, max: number) => (
    <Field id={`head-${key}`} label={label} maxLength={max} value={head[key]} error={tried && !head[key].trim() ? t.empty : undefined} onChange={(e) => setHead({ ...head, [key]: e.target.value })} />
  );
  return (
    <Card className="flex flex-col gap-4">
      <h2 className="text-2xl">{t.lesson}</h2>
      <Findings list={findings} />
      {editing ? (
        <form noValidate className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); setTried(true); if (head.title.trim() && head.opening.trim()) onSave(head); }}>
          {field("title", t.name, 100)}
          {field("opening", t.opening, 200)}
          <SaveRow busy={busy} onCancel={() => { setHead(lesson); onCancel(); }} />
        </form>
      ) : (
        <>
          <dl><Row label={t.opening}><MathText>{lesson.opening}</MathText></Row></dl>
          {onEdit && <Button tone="quiet" size="flush" className="self-start" onPress={onEdit}>{t.editLesson}</Button>}
        </>
      )}
    </Card>
  );
}

const SaveRow = ({ busy, onCancel }: { busy: boolean; onCancel: () => void }) => (
  <div className="flex flex-wrap gap-3">
    <Button type="submit" isBusy={busy}>{t.save}</Button>
    <Button tone="quiet" onPress={onCancel}>{t.cancel}</Button>
  </div>
);

export function PartCard({ n, part, findings, editing, busy, onEdit, onCancel, onSave, read, onRead }: Editing & { n: number; part: Part; findings: Finding[]; onSave: (part: Part) => void; read?: boolean; onRead: (on: boolean) => void }) {
  return (
    <Card chosen={read} className="flex flex-col gap-4">
      <h2 className="text-2xl break-words">{t.part(n, part.title)}</h2>
      <Findings list={findings} />
      {editing ? <PartForm n={n} part={part} busy={busy} onCancel={onCancel} onSave={onSave} /> : <PartText part={part} />}
      {!editing && onEdit && <Button tone="paper" size="sm" className="self-start" onPress={onEdit}>{t.edit}</Button>}
      {read !== undefined && !findings.some((f) => f.blocking) && <Tick id={`read-${n}`} checked={read} onChange={onRead}>{t.checked}</Tick>}
    </Card>
  );
}

function PartText({ part }: { part: Part }) {
  const f = copy.fields;
  const { mistake, lie, builder } = part;
  const text = (label: string, value: string | null, strong?: boolean) => value && <Row label={label} strong={strong}><MathText>{value}</MathText></Row>;
  return (
    <>
      <h3 className="border-t-2 border-line pt-3 text-xl">{t.knowledge}</h3>
      <dl className="flex flex-col gap-3">
        {text(f.rule, part.rule, true)}
        {text(f.example, part.example)}
        {text(f.trap, part.trap)}
        {text(f.secret_words, part.secret_words.join(", "))}
        {text(f.goal, part.goal)}
        {text(f.question, part.question)}
        {text(f.hint, part.hint)}
        {text(f.at_home, part.at_home)}
      </dl>
      <h3 className="border-t-2 border-line pt-3 text-xl">{t.wrongs}</h3>
      <dl className="flex flex-col gap-3">
        {text(f["mistake.says"], mistake.says)}
        {text(f["mistake.try_it"], mistake.try_it)}
        {text(f["mistake.right"], mistake.right)}
        {text(f["mistake.wrong"], mistake.wrong)}
        {text(f["lie.says"], lie.says)}
        <Row label={lie.problem}>
          <ol className="list-decimal pl-6">{lie.steps.map((s, i) => <li key={i} className={cx(i + 1 === lie.wrong_step && "font-bold")}><MathText>{s}</MathText></li>)}</ol>
          {t.wrongStep(lie.wrong_step)}
        </Row>
      </dl>
      <h3 className="border-t-2 border-line pt-3 text-xl">{t.quiz}</h3>
      <ol className="flex list-decimal flex-col gap-3 pl-6">
        {part.quiz.map((q, i) => (
          <li key={i}>
            <MathText>{q.text}</MathText>
            <p><strong>{t.correct}</strong> <MathText>{q.correct}</MathText></p>
            <p><strong>{t.wrong}</strong> <MathText>{q.wrong}</MathText></p>
          </li>
        ))}
      </ol>
      {builder && (
        <>
          <h3 className="border-t-2 border-line pt-3 text-xl">{t.builder}</h3>
          <p><strong>{t.builderRight}</strong> {placed(builder, builder.right)}. {builder.right_sum && <MathText>{builder.right_sum}</MathText>}</p>
          <p><strong>{t.builderWrong}</strong> {placed(builder, builder.mistake)}. {builder.mistake_sum && <MathText>{builder.mistake_sum}</MathText>}</p>
        </>
      )}
    </>
  );
}

const LISTS: string[] = ["secret_words", "lie.steps"];

function PartForm({ n, part, busy, onCancel, onSave }: { n: number; part: Part; busy: boolean; onCancel: () => void; onSave: (part: Part) => void }) {
  const [next, setNext] = useState(part);
  const [lists, setLists] = useState<Record<string, string>>({}); // chữ đang gõ của ô nhiều dòng: giữ nguyên dòng trống tới khi lưu
  const [tried, setTried] = useState(false);
  const problems = partProblems(next);
  const id = (path: string) => `part-${n}-${path.replaceAll(".", "-")}`;
  const error = (path: string) => (tried && problems[path] ? t[problems[path]] : undefined);

  function submit() {
    setTried(true);
    const first = Object.keys(problems)[0];
    if (first) goTo(id(first));
    else onSave(next);
  }
  const field = ([path, max]: readonly [PartField, number]) => {
    const common = { id: id(path), label: copy.fields[path], error: error(path) };
    const set = (value: string) => {
      if (LISTS.includes(path)) setLists({ ...lists, [path]: value });
      setNext(writeField(next, path, value));
    };
    if (path === "lie.wrong_step") {
      return (
        <Field key={path} {...common} value={next.lie.wrong_step} onChange={(e) => set(e.target.value)}>
          {next.lie.steps.map((s, i) => <option key={i} value={i + 1}>{`${i + 1}. ${s}`}</option>)}
        </Field>
      );
    }
    return <Area key={path} {...common} hint={LISTS.includes(path) ? t.lines : undefined} max={max} rows={LISTS.includes(path) ? 4 : 2} value={lists[path] ?? readField(next, path)} onChange={set} />;
  };
  return (
    <form noValidate className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); submit(); }}>
      <h3 className="text-xl">{t.knowledge}</h3>
      {PART_FIELDS.knowledge.map(field)}
      <h3 className="text-xl">{t.wrongs}</h3>
      {PART_FIELDS.wrongs.map(field)}
      <h3 className="text-xl">{t.quiz}</h3>
      {next.quiz.map((q, i) => (["text", "correct", "wrong"] as const).map((k) => (
        <Area key={`${i}-${k}`} id={id(`quiz.${i}.${k}`)} label={copy.quizField(i + 1, copy.fields[k])} error={error(`quiz.${i}.${k}`)} max={k === "text" ? 200 : 120} rows={k === "text" ? 2 : 1} value={q[k]} onChange={(value) => setNext({ ...next, quiz: next.quiz.map((x, j) => (j === i ? { ...x, [k]: value } : x)) })} />
      )))}
      {next.builder && (
        <>
          <h3 className="text-xl">{t.builder}</h3>
          <p>{placed(next.builder, next.builder.right)}</p>
          <Button tone="paper" size="sm" className="self-start" onPress={() => setNext({ ...next, builder: null })}>{t.builderDrop}</Button>
        </>
      )}
      <SaveRow busy={busy} onCancel={onCancel} />
    </form>
  );
}

function Area({ id, label, hint, error, value, max, rows, onChange }: { id: string; label: string; hint?: string; error?: string; value: string; max: number; rows: number; onChange: (value: string) => void }) {
  const described = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(" ") || undefined;
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="font-bold">{label}</label>
      {hint && <p id={`${id}-hint`} className="text-ink-soft">{hint}</p>}
      <textarea id={id} rows={rows} maxLength={max} value={value} aria-invalid={!!error} aria-describedby={described} onChange={(e) => onChange(e.target.value)} className={cx("field-sizing-content w-full rounded-field border-2 bg-white px-3 py-2", error ? "border-fix-700" : "border-line-strong")} />
      {error && <p id={`${id}-error`} className="font-semibold text-fix-700">{error}</p>}
    </div>
  );
}
