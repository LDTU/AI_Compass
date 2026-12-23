"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { vi } from "@/copy/vi";
import { setMuted, stopSpeaking, unlockAudio, useTalk } from "@/lib/audio";
import {
  currentItem, finish, forgetNote, judge, nextItem, openQuiz, openSession, pauseOnLeave, resetLearn, sendEvent, takeBreak, useLearn, whyNot,
} from "@/lib/learn-store";
import { moodOf } from "@/lib/mood";
import { useRememberedOpen } from "@/lib/open-options";
import type { Note, Spoken } from "@/lib/schemas";
import { Bo, type Mood } from "../bo/Bo";
import { Button, cx, IconButton, MathText, Notice, Sheet } from "../ui/ui";
import { LessonBar } from "./LessonBar";
import { Notebook } from "./Notebook";
import { JudgeButtons, QuizSheet } from "./QuizPanel";
import { TalkControls } from "./TalkControls";
import { TruthCard } from "./TruthCard";

const t = vi.learn;
let leavingPage: ReturnType<typeof setTimeout> | undefined;

export function LearnScreen() {
  const session = useLearn((s) => s.session);
  useEffect(() => {
    clearTimeout(leavingPage); // StrictMode gỡ rồi gắn lại ngay: không phải bé rời trang
    addEventListener("pagehide", pauseOnLeave);
    return () => {
      removeEventListener("pagehide", pauseOnLeave);
      stopSpeaking();
      leavingPage = setTimeout(() => { pauseOnLeave(); resetLearn(); }); // nút Quay lại của máy cũng là nghỉ
    };
  }, []);
  if (!session) return <Welcome />;
  if (session.state === "SAFETY_PAUSED") return <Safety />;
  if (session.state === "PAUSED" || session.state === "ABORTED") return <Paused />;
  return <Lesson />;
}

/** Mở lại trang: cần một cú chạm để trình duyệt cho phát tiếng, tiện thể chào lại bé. */
function Welcome() {
  const router = useRouter();
  const [problem, setProblem] = useState("");
  const options = useRememberedOpen();
  useEffect(() => {
    if (!sessionStorage.getItem("hta.open")) router.replace("/pick/");
  }, [router]);
  return (
    <Center mood="happy">
      <h1 className="text-3xl">{t.resume}</h1>
      {problem && <Notice tone="warn">{problem}</Notice>}
      <Button
        isDisabled={!options}
        onPress={() => {
          unlockAudio();
          setProblem("");
          if (options) openSession(options).catch((error) => setProblem(whyNot(error)));
        }}
      >
        {t.start}
      </Button>
      {problem && <Button tone="paper" onPress={() => router.push("/pick/")}>{vi.pause.home}</Button>}
    </Center>
  );
}

function Center({ mood, still, children }: { mood: Mood; still?: boolean; children: ReactNode }) {
  return (
    <main className="paper-grid grid min-h-dvh place-items-center p-5">
      <div className="flex w-full max-w-md flex-col items-center gap-5 text-center text-kid">
        <Bo mood={mood} still={still} className="h-[34dvh] max-h-80" />
        {children}
      </div>
    </main>
  );
}

function Safety() {
  const lines = useLearn((s) => s.lines);
  const router = useRouter();
  return (
    <main className="grid min-h-dvh place-items-center bg-bg p-5">
      <div className="flex w-full max-w-md flex-col items-center gap-5 text-center text-kid">
        <Bo mood="idle" still className="h-44" />
        {(lines.length ? lines : [{ text: vi.safety.listened }]).map((l) => <p key={l.text} className="text-bubble font-semibold">{l.text}</p>)}
        <a href="tel:111" className="flex min-h-14 w-full flex-col items-center justify-center rounded-full bg-truth-600 px-6 py-2 font-display text-2xl font-bold leading-tight text-white">
          {vi.safety.call}
        </a>
        <p className="text-ink-soft">{vi.safety.callNote}</p>
        <Button tone="paper" onPress={() => { router.push("/pick/"); resetLearn(); }}>{vi.safety.done}</Button>
      </div>
    </main>
  );
}

function Paused() {
  const router = useRouter();
  const options = useRememberedOpen();
  const exitCard = useLearn((s) => s.exitCard);
  const p = vi.pause;
  // Bơ đang nói sai mà bé nghỉ: phải cho thấy điều đúng trước khi rời đi (S16)
  if (exitCard)
    return (
      <main className="paper-grid grid min-h-dvh place-items-center p-4">
        <div className="w-full max-w-xl"><TruthCard card={exitCard} onAck={() => useLearn.setState({ exitCard: null })} /></div>
      </main>
    );
  return (
    <Center mood="sleepy" still>
      <h1 className="text-3xl">{p.title}</h1>
      <p>{p.body}</p>
      {options && <Button wide onPress={() => { unlockAudio(); openSession(options).catch(() => router.push("/pick/")); }}>{p.again}</Button>}
      <Button tone="paper" wide onPress={() => { router.push("/pick/"); resetLearn(); }}>{p.home}</Button>
    </Center>
  );
}

function Lesson() {
  const router = useRouter();
  const s = useLearn();
  const session = s.session!;
  const { state, phase_step: step } = session;
  const talk = useTalk();
  const [attending, setAttending] = useState(false);
  const [book, setBook] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const celebrate = useCelebrate(s.notebook);
  const waiting = s.busy === "turn" && s.lines.length === 0;
  const slow = useSlow(waiting);
  // Đang nói lại cho Bơ thì mở lại thẻ được, xem xong quay về đúng chỗ
  const [reviewing, setReviewing] = useState("");
  const restating = step === "REINFORCE" || step === "QUIZ_REPAIR";
  const card = s.card ?? (restating && reviewing === step ? s.lastCard : null);

  const detective = step === "CHALLENGE_ACTIVE";
  const mood = moodOf({
    state, step, action: s.boAction, hint: s.hint, attending, waiting,
    talking: talk.talking, broken: !!s.problem?.retry, celebrate,
  });
  const item = s.settled ?? currentItem(s);
  const notebookOpen = state === "WARMUP" || state === "TEACHING" || step === "HINT_REVIEW";
  const inQuiz = !!item && (state === "QUIZ" ? step !== "QUIZ_ITEM" : !!s.settled);
  const wordy = Math.max(...s.lines.map((l) => l.text.length), 0) + (s.kidText?.length ?? 0) > 90;
  const small = !!card || inQuiz || restating || step === "HINT_REVIEW";

  let action: ReactNode = <TalkControls onAttend={setAttending} />;
  if (card) action = null;
  else if (state === "SUMMARY") action = <Button wide isDisabled={!!s.busy} onPress={() => void finish(() => router.push("/done/"))}>{t.seeSummary}</Button>;
  else if (s.settled) action = <Button wide isDisabled={!!s.busy} onPress={nextItem}>{vi.quiz.next}</Button>;
  else if (step === "QUIZ_ITEM") action = <Button wide isDisabled={!!s.busy} onPress={() => void openQuiz()}>{t.openQuiz}</Button>;
  else if (step === "QUIZ_VERIFY" && item) action = <JudgeButtons item={item} busy={!!s.busy} onJudge={(signal) => void judge(item, signal)} />;
  else if (step === "HINT_REVIEW") action = <Button wide isDisabled={!!s.busy} onPress={() => void sendEvent("close_hint")}>{t.hintDone}</Button>;
  const skip = card || s.settled ? null : step === "QUIZ_REPAIR" ? ("skip_repair" as const) : step === "REINFORCE" && session.can_skip_reinforce ? ("skip_reinforce" as const) : null;

  // Lời mới của Bơ hoặc thẻ mới phải nằm trong tầm nhìn
  const stage = useRef<HTMLDivElement>(null);
  const showLatest = () => {
    const el = stage.current;
    if (el) el.scrollTop = small ? 0 : el.scrollHeight;
  };
  useEffect(showLatest, [small, s.lines, card, step]);

  const claim = detective ? session.fake_fact : null;
  const said = visibleLines(s.lines, talk.current, !!card || detective);
  return (
    <main aria-busy={!!s.busy} className={cx("flex h-dvh flex-col transition-colors duration-500 lg:grid lg:grid-rows-1", notebookOpen && "lg:grid-cols-[3fr_2fr]", detective ? "bg-detective-50" : "bg-bg")}>
      <div className="flex min-h-0 flex-1 flex-col">
        <header className="flex items-center gap-1 px-2 pt-[max(.25rem,env(safe-area-inset-top))]">
          <IconButton name="back" label={t.leave} onPress={() => setLeaving(true)} />
          <h1 className="min-w-0 flex-1 truncate text-xl">{session.concept.name}</h1>
          <IconButton name={talk.muted ? "mute" : "sound"} label={talk.muted ? t.unmute : t.mute} onPress={() => setMuted(!talk.muted)} />
          <IconButton name={notebookOpen ? "notebook" : "lock"} label={t.notebook} onPress={() => setBook(true)} className={cx(notebookOpen && "lg:hidden")} />
        </header>
        <LessonBar state={state} />

        <div ref={stage} onTransitionEnd={(e) => { if (e.propertyName === "height") showLatest(); }} className={cx("flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto border-t-2 border-line px-4 py-4", detective ? "bg-detective-50" : "paper-grid")}>
          <div className={cx("mx-auto flex w-full max-w-2xl gap-x-3 gap-y-3", !small && "mt-auto", small ? "flex-row items-end" : "flex-col items-center")}>
            <Bo mood={mood} talk={talk.level} className={cx("shrink-0 transition-[height] duration-300", small ? "h-28" : wordy ? "h-[25dvh] min-h-36" : "h-[36dvh] min-h-40 max-h-96")} />
            <Bubble side={small ? "left" : "top"} detective={detective}>
              {waiting || said.length === 0 ? (
                <p className="text-ink-soft">{slow ? t.slow : t.waiting}</p>
              ) : (
                (claim && said.every((l) => l.text !== claim.text) ? [claim, ...said] : said).map((l, i) => <p key={i}><MathText inline>{l.text}</MathText></p>)
              )}
            </Bubble>
          </div>
          {s.kidText && (
            <p className="mx-auto w-full max-w-2xl text-right text-kid">
              <span className="inline-block rounded-bubble rounded-br-sm border-2 border-line bg-white px-4 py-2 text-left">
                <span className="sr-only">{t.you}: </span>
                <MathText inline>{s.kidText}</MathText>
              </span>
            </p>
          )}
          <div className={cx("mx-auto flex w-full max-w-2xl flex-col gap-3", !small && "mb-auto")}>
            {card && <TruthCard card={card} busy={!!s.busy} onAck={() => (s.card ? void sendEvent(state === "QUIZ" ? "ack_quiz_card" : "ack_truth_card") : setReviewing(""))} />}
            {inQuiz && !card && item && <QuizSheet item={item} total={s.items.length} />}
            {step === "HINT_REVIEW" && (
              <section className="rounded-card border-2 border-line bg-paper p-5">
                <h2 className="mb-2 text-2xl">{t.hintLead}</h2>
                <Notebook notes={s.notebook.filter((n) => n.display !== "bo_da_hieu")} hintsFirst />
              </section>
            )}
          </div>
        </div>

        <footer className={cx("border-t-2 border-line", !action && !s.problem && "hidden")}>
          <div className="mx-auto flex w-full max-w-2xl flex-col gap-3 px-4 pt-3 pb-[max(1rem,env(safe-area-inset-bottom))]">
          {s.problem && (
            <Notice tone="warn">
              {vi.problem[s.problem.message]}
              {s.problem.retry && <Button tone="paper" icon="redo" className="mt-2" onPress={() => void s.problem?.retry?.()}>{vi.problem.retry}</Button>}
              {s.problem.message === "signedOut" && <Button tone="paper" className="mt-2" onPress={() => router.push("/login/")}>{vi.problem.login}</Button>}
            </Notice>
          )}
          {detective && <p className="text-center font-display text-xl font-bold leading-tight text-detective-600">{t.detectiveOn}</p>}
          {action}
          <div className="flex justify-center gap-4 empty:hidden">
            {restating && !card && !s.settled && s.lastCard && <Button tone="quiet" onPress={() => { stopSpeaking(); setReviewing(step); }}>{vi.card.again}</Button>}
            {skip && (
              <Button tone="quiet" isDisabled={!!s.busy} onPress={() => void sendEvent(skip)}>
                {skip === "skip_repair" ? t.skipRepair : t.skipReinforce}
              </Button>
            )}
          </div>
          </div>
        </footer>
      </div>

      {notebookOpen && (
      <aside aria-label={t.notebook} className="paper-grid hidden overflow-y-auto border-l-[3px] border-ink p-6 lg:block">
        <h2 className="mb-3 text-3xl">{t.notebook}</h2>
        <BookPages open={notebookOpen} canForget={state === "TEACHING"} />
      </aside>
      )}
      <Sheet title={t.notebook} open={book} onClose={() => setBook(false)}>
        <BookPages open={notebookOpen} canForget={state === "TEACHING"} onDone={() => setBook(false)} />
        <Button tone="paper" onPress={() => setBook(false)}>{vi.notebook.close}</Button>
      </Sheet>
      <Sheet title={vi.leaveDialog.title} open={leaving} onClose={() => setLeaving(false)}>
        <p className="text-kid">{vi.leaveDialog.body}</p>
        <Button onPress={() => setLeaving(false)}>{vi.leaveDialog.no}</Button>
        <Button tone="paper" isDisabled={!!s.busy} onPress={() => { setLeaving(false); void takeBreak(); }}>{vi.leaveDialog.yes}</Button>
      </Sheet>
    </main>
  );
}

/** Bơ nói nhiều câu thì bong bóng chạy theo câu đang nói, để Bơ và ô trả lời không bị đẩy khỏi màn. */
function visibleLines(lines: Spoken[], current: string | null, focusLast: boolean): Spoken[] {
  const at = lines.findIndex((l) => l.text === current);
  if (at >= 0 && lines.length > 2) return lines.slice(Math.max(0, at - 1), at + 1);
  return lines.slice(focusLast && at < 0 ? -1 : -2);
}

function BookPages({ open, canForget, onDone }: { open: boolean; canForget: boolean; onDone?: () => void }) {
  const { notebook, busy } = useLearn();
  if (!open) return <p className="text-kid">{vi.notebook.locked}</p>;
  return (
    <>
      <p className="text-kid text-ink-soft">{vi.notebook.lead}</p>
      <Notebook notes={notebook} onForget={canForget && !busy ? (ku) => { onDone?.(); void forgetNote(ku); } : undefined} />
    </>
  );
}

function Bubble({ side, detective, children }: { side: "top" | "left"; detective: boolean; children: ReactNode }) {
  return (
    <div className={cx("relative min-w-0 rounded-bubble px-5 py-3 text-bubble font-semibold leading-normal md:text-2xl md:leading-normal", detective ? "bg-white" : "bg-bo-100", side === "left" ? "mb-6 flex-1" : "max-w-xl")}>
      <span aria-hidden className={cx("absolute size-5 rotate-45 rounded-[3px]", detective ? "bg-white" : "bg-bo-100", side === "left" ? "-left-2 bottom-6" : "-top-2 left-1/2 -translate-x-1/2")} />
      <div aria-live="polite" className="relative flex flex-col gap-1">{children}</div>
    </div>
  );
}

/** Đúng lúc một mục chuyển sang "Bơ đã hiểu", Bơ mừng 1,2 giây. */
function useCelebrate(notes: Note[]): boolean {
  const known = notes.filter((n) => n.display === "bo_da_hieu").length;
  const [last, setLast] = useState(known);
  const [on, setOn] = useState(false);
  if (known !== last) {
    setLast(known);
    setOn(known > last);
  }
  useEffect(() => {
    if (!on) return;
    const timer = setTimeout(() => setOn(false), 1200);
    return () => clearTimeout(timer);
  }, [on]);
  return on;
}

function useSlow(waiting: boolean): boolean {
  const [slow, setSlow] = useState(false);
  if (!waiting && slow) setSlow(false);
  useEffect(() => {
    if (!waiting) return;
    const timer = setTimeout(() => setSlow(true), 4500);
    return () => clearTimeout(timer);
  }, [waiting]);
  return slow;
}
