"use client";

import dynamic from "next/dynamic";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ComponentProps, type ReactNode } from "react";
import { vi } from "@/copy/vi";
import { DEMO } from "@/lib/api";
import { setMuted, stopSpeaking, unlockAudio, useTalk } from "@/lib/audio";
import { OPEN } from "@/lib/auth";
import { bubble } from "@/lib/bubble";
import {
  currentItem, finish, forgetNote, judge, nextItem, openQuiz, openSession, pauseOnLeave, resetLearn, retake, sendEvent, sendTaught, sendTurn, takeBreak, useLearn, whyNot,
} from "@/lib/learn-store";
import { moodOf } from "@/lib/mood";
import { useRememberedOpen } from "@/lib/open-options";
import type { Note } from "@/lib/schemas";
import { useMedia } from "@/lib/use-media";
import { Bo, type Mood } from "../bo/Bo";
import { Button, cx, focusHere, IconButton, MathText, Notice, Sheet } from "../ui/ui";
import { StaticBar } from "./FractionBar";
import { LessonBar } from "./LessonBar";
import { Notebook } from "./Notebook";
import { TalkControls } from "./TalkControls";
import { CardActions, CardPage, TruthCard } from "./TruthCard";

const t = vi.learn;
const RestartKey = dynamic(() => import("./DemoKeys").then((m) => m.RestartKey), { ssr: false });
// Các mảnh chỉ hiện ở vài bước: tải sau để màn học mở nhanh
const QuizSheet = dynamic(() => import("./QuizPanel").then((m) => m.QuizSheet), { ssr: false });
const JudgeButtons = dynamic(() => import("./QuizPanel").then((m) => m.JudgeButtons), { ssr: false });
const BrainFlash = dynamic(() => import("./Extras").then((m) => m.BrainFlash), { ssr: false });
const WorkPanel = dynamic(() => import("./Extras").then((m) => m.WorkPanel), { ssr: false });
const ChoicePanel = dynamic(() => import("./Extras").then((m) => m.ChoicePanel), { ssr: false });
const ExamResult = dynamic(() => import("./Extras").then((m) => m.ExamResult), { ssr: false });
const GuidePanel = dynamic(() => import("./GuidePanel").then((m) => m.GuidePanel), { ssr: false });
const RuleBuilder = dynamic(() => import("./RuleBuilder").then((m) => m.RuleBuilder), { ssr: false });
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
  return (
    <>
      {session.state === "PAUSED" || session.state === "ABORTED" ? <Paused /> : <Lesson key={session.session_id} />}
      {DEMO && session.is_demo && <RestartKey />}
    </>
  );
}

/** Mở lại trang: cần một cú chạm để trình duyệt cho phát tiếng, tiện thể chào lại bé. */
function Welcome() {
  const router = useRouter();
  const [problem, setProblem] = useState("");
  const options = useRememberedOpen();
  useEffect(() => {
    if (!sessionStorage.getItem(OPEN)) router.replace("/pick/");
  }, [router]);
  return (
    <Center mood="happy">
      <h1 ref={focusHere} tabIndex={-1} className="text-3xl outline-none">{t.resume}</h1>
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
  const said = lines.length ? lines : [{ text: vi.safety.listened }];
  const note = vi.safety.callNote; // câu của Bơ có thể đã nói đúng ý này
  return (
    <main className="grid min-h-dvh place-items-center bg-bg p-5">
      <div className="flex w-full max-w-md flex-col items-center gap-5 text-center text-kid">
        <Bo mood="idle" still className="h-44" />
        <h1 ref={focusHere} tabIndex={-1} className="sr-only">{vi.safety.title}</h1>
        {said.map((l) => <p key={l.text} className="text-bubble font-semibold">{l.text}</p>)}
        <a href="tel:111" className="flex min-h-14 w-full flex-col items-center justify-center rounded-full bg-truth-600 px-6 py-2 font-display text-2xl font-bold leading-tight text-white">
          {vi.safety.call}
        </a>
        {!said.some((l) => l.text.toLowerCase().includes(note.toLowerCase())) && <p className="text-ink-soft">{note}</p>}
        <Button tone="paper" onPress={() => { router.push("/pick/"); resetLearn(); }}>{vi.safety.done}</Button>
      </div>
    </main>
  );
}

function Paused() {
  const router = useRouter();
  const options = useRememberedOpen();
  const [exitCard, ...more] = useLearn((s) => s.exitCards);
  const p = vi.pause;
  // Bơ đang nói sai mà bé nghỉ: phải cho thấy điều đúng trước khi rời đi (S16)
  if (exitCard) return <CardPage key={exitCard.card_code} card={exitCard} onAck={() => useLearn.setState({ exitCards: more })} />;
  return (
    <Center mood="sleepy" still>
      <h1 ref={focusHere} tabIndex={-1} className="text-3xl outline-none">{p.title}</h1>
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
  const [talking, current, muted] = [useTalk((x) => x.talking), useTalk((x) => x.current), useTalk((x) => x.muted)];
  const [attending, setAttending] = useState(false);
  const [book, setBook] = useState(false);
  const [panel, setPanel] = useState<"guide" | "tiles" | null>(null);
  const [leaving, setLeaving] = useState(false);
  const { celebrate, learned, markSeen } = useLearned(s.notebook);
  const waiting = s.busy === "turn" && s.lines.length === 0;
  const slow = useSlow(waiting);
  // Đang nói lại cho Bơ thì mở lại thẻ được, xem xong quay về đúng chỗ
  const [reviewing, setReviewing] = useState("");
  const restating = step === "REINFORCE" || step === "QUIZ_REPAIR";
  const card = s.card ?? (restating && reviewing === step ? s.lastCard : null);

  const detective = step === "CHALLENGE_ACTIVE";
  const mood = moodOf({
    state, step, action: s.boAction, hint: s.hint, attending, waiting,
    talking, broken: !!s.problem?.retry, celebrate: celebrate || !!session.summary?.exam.passed,
  });
  const item = s.settled ?? currentItem(s);
  const notebookOpen = state === "WARMUP" || state === "TEACHING" || step === "HINT_REVIEW";
  const news = notebookOpen ? learned : ""; // Sổ tay đang khóa thì không mời bé mở
  const teaching = (state === "WARMUP" || state === "TEACHING") && step === "NONE" && !card;
  const result = state === "SUMMARY" ? session.summary : null;
  const inQuiz = !!item && (state === "QUIZ" ? step !== "QUIZ_ITEM" : !!s.settled);
  const claim = detective ? session.fake_fact : null;
  const heard = bubble(s.lines, { talking, current }, claim, !!card);
  const claimed = !claim || heard.some((l) => l.text === claim.text); // Bơ đã nói tới câu sai chưa
  const work = claimed && !card ? claim?.work : null;
  const said = work && heard.length > 1 ? heard.slice(1) : heard; // câu Bơ nói sai đã nằm ở dòng cuối trong vở

  // Lời và hình cũ của bé nhường chỗ cho câu Bơ vừa nói sai và cho thẻ
  const low = useMedia("(max-height: 45rem)");
  const wide = useMedia("(min-width: 64rem)"); // Não của Bơ đứng ngay bên cạnh, không cần nhắc lại ở giữa màn
  const flash = notebookOpen && !card && !wide ? s.fresh : null;
  const { kidText, kidShape } = card || flash?.quote === s.kidText || s.lines.some((l) => l.text === claim?.text) ? { kidText: null, kidShape: null } : s;
  const wordy = Math.max(...s.lines.map((l) => l.text.length), 0) + (kidShape ? 30 : (kidText?.length ?? 0)) > 90; // hình cao bằng một dòng chữ
  const side = !!card || inQuiz || restating || step === "HINT_REVIEW" || !!work || !!result || !!flash;
  // Màn thấp thì Bơ cũng đứng cạnh bong bóng: đứng trên thì mặt Bơ bị đẩy khỏi màn
  const small = side || low || !!s.problem;

  const tool = (name: "guide" | "tiles", icon: "key" | "tiles") => <IconButton key={name} name={icon} label={t[name]} showLabel onPress={() => setPanel(name)} className="min-w-16 px-1" />;
  const tools = teaching && [s.notebook.some((n) => n.has_guide) && tool("guide", "key"), state === "TEACHING" && session.builders.length > 0 && tool("tiles", "tiles")];
  const exam = teaching && session.can_start_exam && <Button size="sm" icon="star" className="invite self-center typing:hidden" isDisabled={!!s.busy} onPress={() => void sendTaught("start_exam")}>{t.startExam}</Button>;
  let action: ReactNode = <TalkControls onAttend={setAttending} claimed={claimed} held={!!panel} tools={tools} exam={exam} />;
  if (card) action = <CardActions card={card} busy={!!s.busy} onAck={() => (!s.card ? setReviewing("") : step === "RULE_REVIEW" ? void sendTaught("close_rule") : void sendEvent(state === "QUIZ" ? "ack_quiz_card" : "ack_truth_card"))} />;
  else if (state === "SUMMARY") {
    const again = result?.exam.can_retake;
    action = (
      <div className="flex flex-col items-center gap-1">
        {again && <Button wide isDisabled={!!s.busy} onPress={() => void retake()}>{vi.exam.retake}</Button>}
        <Button tone={again ? "quiet" : "bo"} wide={!again} isDisabled={!!s.busy} onPress={() => void finish(() => router.push("/done/"))}>{t.seeSummary}</Button>
      </div>
    );
  } else if (session.choices) action = <ChoicePanel choices={session.choices} busy={!!s.busy} onChoose={(choice, says) => void sendTurn({ kind: "choice", choice, says })} />;
  else if (s.settled) action = <Button wide isDisabled={!!s.busy} onPress={nextItem}>{vi.quiz.next}</Button>;
  else if (step === "QUIZ_ITEM") action = <Button wide isDisabled={!!s.busy} onPress={() => void openQuiz()}>{t.openQuiz}</Button>;
  else if (step === "QUIZ_VERIFY" && item) action = <JudgeButtons item={item} busy={!!s.busy} onJudge={(signal) => void judge(item, signal)} />;
  else if (step === "HINT_REVIEW") action = <Button wide isDisabled={!!s.busy} onPress={() => void sendEvent("close_hint")}>{t.hintDone}</Button>;
  const skip = card || s.settled ? null : step === "QUIZ_REPAIR" ? ("skip_repair" as const) : step === "REINFORCE" && session.can_skip_reinforce ? ("skip_reinforce" as const) : null;

  // Có thẻ hoặc tờ bài thì xem từ đầu; đang nói chuyện thì phần cuối câu Bơ hỏi phải nằm trong tầm nhìn,
  // kể cả khi bé mở thanh phân số hay bàn phím làm sân khấu thấp đi. Bơ dính ở mép trên nên không trôi mất.
  const stage = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = stage.current!;
    const settle = () => { el.scrollTop = side ? 0 : el.scrollHeight; };
    settle();
    const resized = new ResizeObserver(settle);
    resized.observe(el);
    return () => resized.disconnect();
  }, [side, s.lines, card, step, s.fresh]);

  // Sang bước mới thì nút vừa bấm biến mất: đưa bàn phím và trình đọc màn hình tới đầu bước mới.
  // Focus còn ở một ô đang dùng được (ô gõ chữ, nút nói) thì để yên.
  const place = [state, step, item?.item_id, !!s.settled, !!card].join();
  useEffect(() => {
    if (s.busy) return;
    const at = document.activeElement;
    if (!at || at === document.body || (at instanceof HTMLButtonElement && at.disabled)) focusHere(stage.current);
  }, [place, s.busy]);

  return (
    <main aria-busy={!!s.busy} className={cx("flex h-dvh flex-col text-kid transition-colors duration-500 lg:grid lg:grid-rows-1", notebookOpen && "lg:grid-cols-[3fr_2fr]", detective ? "bg-detective-50" : "bg-bg")}>
      <div className={cx("flex min-h-0 flex-1 flex-col flat:grid flat:grid-rows-[auto_minmax(0,1fr)]", card ? "flat:grid-cols-[3fr_2fr]" : "flat:grid-cols-2")}>
        <div className="flat:col-span-2 flat:flex flat:items-center">
          <header className="flex items-center gap-1 px-2 pt-[max(.25rem,env(safe-area-inset-top))] flat:min-w-0 flat:flex-1">
            <IconButton name="back" label={t.leave} onPress={() => setLeaving(true)} />
            <h1 className="min-w-0 flex-1 truncate text-xl">{session.concept.name}</h1>
            <IconButton name={muted ? "mute" : "sound"} label={muted ? t.unmute : t.mute} onPress={() => setMuted(!muted)} />
            <IconButton name={notebookOpen ? "notebook" : "lock"} news={!!news} label={news ? t.notebookNews : t.notebook} onPress={() => { markSeen(); setBook(true); }} className={cx(notebookOpen && "lg:hidden")} />
          </header>
          <p aria-live="polite" className="sr-only">{news && t.learned(news)}</p>
          <LessonBar state={state} className="typing:hidden flat:w-1/2 flat:pb-0" />
        </div>

        <div ref={stage} role="region" aria-label={vi.phase[state as keyof typeof vi.phase]} tabIndex={0} className={cx("flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto border-t-2 border-line px-4 py-4 -outline-offset-4", detective ? "spotlight" : "paper-grid")}>
          <div className={cx("mx-auto flex w-full max-w-2xl gap-3", !side && "mt-auto", small ? "flex-row items-start" : "flex-col items-center")}>
            <LiveBo mood={mood} className={cx("shrink-0", small ? cx("sticky top-0 h-28", !side && "lg:h-40") : wordy ? "h-[25dvh] min-h-36" : "h-[36dvh] min-h-40 max-h-96")} />
            <Bubble side={small ? "left" : "top"} detective={detective}>
              {waiting || said.length === 0 ? (
                <p className="text-ink-soft">{slow ? t.slow : t.waiting}</p>
              ) : (
                said.map((l, i) => <p key={i + l.text} className="say"><MathText inline>{l.text}</MathText></p>)
              )}
            </Bubble>
          </div>
          {(kidText || kidShape) && (
            <div key={kidText} className="say-kid mx-auto w-full max-w-2xl text-right text-kid">
              <div className="inline-block rounded-bubble rounded-br-tail border-2 border-line bg-white px-4 py-2 text-left">
                {kidText && <><span className="sr-only">{t.you}: </span><MathText inline>{kidText}</MathText></>}
                {/* Không ghi phân số cạnh hình: đó là điều bé phải tự nói ra */}
                {kidShape && <div className="w-52"><StaticBar n={kidShape.shaded} d={kidShape.parts} tone="bg-bo-600" label={vi.widget.sent} /></div>}
              </div>
            </div>
          )}
          <div className={cx("mx-auto flex w-full max-w-2xl flex-col gap-3", !side && "mb-auto")}>
            {card && <TruthCard card={card} />}
            {flash && <BrainFlash key={`${flash.ku_code}-${flash.quote}`} note={flash} />}
            {work && claim && <WorkPanel fact={claim} busy={!!s.busy} onMark={(mark) => void sendTurn({ kind: "mark", mark })} />}
            {result && <ExamResult exam={result.exam} quiz={result.quiz} />}
            {inQuiz && !card && item && <QuizSheet item={item} total={s.items.length} />}
            {step === "HINT_REVIEW" && (
              <section className="rounded-card border-2 border-line bg-paper p-5">
                <h2 className="mb-2 text-2xl">{t.hintLead}</h2>
                <Notebook notes={s.notebook.filter((n) => n.display !== "bo_da_hieu")} hintsFirst />
              </section>
            )}
          </div>
        </div>

        <footer className="border-t-2 border-line flat:overflow-y-auto flat:border-l-2">
          <div className="mx-auto flex w-full max-w-2xl flex-col gap-3 px-4 pt-3 pb-[max(1rem,env(safe-area-inset-bottom))]">
          {s.problem && (
            <Notice tone="warn">
              {vi.problem[s.problem.message]}
              {s.problem.retry && <Button tone="paper" icon="redo" className="mt-2" onPress={() => void s.problem?.retry?.()}>{vi.problem.retry}</Button>}
              {s.problem.message === "signedOut" && <Button tone="paper" className="mt-2" onPress={() => router.push("/login/")}>{vi.problem.login}</Button>}
            </Notice>
          )}
          {detective && <p className="text-center font-display text-xl font-bold leading-tight text-balance text-detective-600">{!claimed ? t.detectiveSoon : !work ? t.detectiveOn : claim?.marked_step ? t.detectiveWhy : t.detectiveMark}</p>}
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
      <aside aria-label={t.notebook} className="hidden flex-col gap-3 overflow-y-auto border-l-[3px] border-ink bg-paper p-6 lg:flex">
        <h2 className="text-3xl">{t.notebook}</h2>
        <BookPages open={notebookOpen} canForget={state === "TEACHING"} />
      </aside>
      )}
      <Sheet title={t.notebook} open={book} onClose={() => setBook(false)}>
        <BookPages open={notebookOpen} canForget={state === "TEACHING"} onDone={() => setBook(false)} />
        <Button tone="paper" onPress={() => setBook(false)}>{vi.notebook.close}</Button>
      </Sheet>
      <Sheet title={t.guide} open={panel === "guide"} onClose={() => setPanel(null)}>
        <GuidePanel session={session.session_id} notes={s.notebook} start={state === "WARMUP"} onDone={() => { setPanel(null); if (state === "WARMUP") void sendTaught("start_teaching"); }} />
      </Sheet>
      <Sheet title={t.tiles} open={panel === "tiles"} onClose={() => setPanel(null)}>
        <RuleBuilder builders={session.builders} notes={s.notebook} busy={!!s.busy} onSend={(turn) => { setPanel(null); void sendTurn(turn); }} />
        <Button tone="paper" onPress={() => setPanel(null)}>{vi.notebook.close}</Button>
      </Sheet>
      <Sheet title={vi.leaveDialog.title} open={leaving} onClose={() => setLeaving(false)}>
        <p className="text-kid">{vi.leaveDialog.body}</p>
        <Button onPress={() => setLeaving(false)}>{vi.leaveDialog.no}</Button>
        <Button tone="paper" isDisabled={s.busy === "action"} onPress={() => { setLeaving(false); void takeBreak(); }}>{vi.leaveDialog.yes}</Button>
      </Sheet>
    </main>
  );
}

/** Miệng Bơ đổi khoảng 15 lần mỗi giây: chỉ vẽ lại riêng Bơ, không vẽ lại cả màn. */
function LiveBo(props: Omit<ComponentProps<typeof Bo>, "talk">) {
  return <Bo {...props} talk={useTalk((s) => s.level)} />;
}

function BookPages({ open, canForget, onDone }: { open: boolean; canForget: boolean; onDone?: () => void }) {
  const { notebook, busy, fresh } = useLearn();
  if (!open) return <p className="text-kid">{vi.notebook.locked}</p>;
  return (
    <>
      <p className="text-kid text-ink-soft">{vi.notebook.lead}</p>
      <Notebook notes={notebook} fresh={fresh?.ku_code} onForget={canForget && !busy ? (ku) => { onDone?.(); void forgetNote(ku); } : undefined} />
    </>
  );
}

function Bubble({ side, detective, children }: { side: "top" | "left"; detective: boolean; children: ReactNode }) {
  return (
    <div className={cx("relative min-w-0 text-pretty rounded-bubble px-5 py-3 text-bubble font-semibold leading-normal md:text-2xl md:leading-normal", detective ? "bg-white" : "bg-bo-100", side === "left" ? "flex-1" : "max-w-xl")}>
      <span aria-hidden className={cx("absolute size-5 rotate-45 rounded-tail", detective ? "bg-white" : "bg-bo-100", side === "left" ? "-left-2 top-4" : "-top-2 left-1/2 -translate-x-1/2")} />
      <div aria-live="polite" className="relative flex flex-col gap-1">{children}</div>
    </div>
  );
}

/** Đúng lúc một mục chuyển sang "Bơ đã hiểu": Bơ mừng 1,2 giây, icon Sổ tay có dấu ✓ tới khi bé mở ra xem. */
function useLearned(notes: Note[]) {
  const known = notes.filter((n) => n.display === "bo_da_hieu").map((n) => n.title);
  const [last, setLast] = useState(known);
  const [on, setOn] = useState(false);
  const [learned, setLearned] = useState("");
  if (known.join() !== last.join()) {
    const fresh = known.find((title) => !last.includes(title)) ?? "";
    setLast(known);
    setOn(!!fresh);
    setLearned(fresh);
  }
  useEffect(() => {
    if (!on) return;
    const timer = setTimeout(() => setOn(false), 1200);
    return () => clearTimeout(timer);
  }, [on]);
  return { celebrate: on, learned, markSeen: () => setLearned("") };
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
