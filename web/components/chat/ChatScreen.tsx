"use client";

import dynamic from "next/dynamic";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { chat } from "@/copy/chat";
import { vi } from "@/copy/vi";
import { setMuted, stopSpeaking, unlockAudio, useTalk } from "@/lib/audio";
import { dayOf, forget, leaveChat, openChat, sayToBo, useChat, type MemoryNote, type Message } from "@/lib/chat";
import { setAuth } from "@/lib/auth";
import { checkMic, micDenied, useMic } from "@/lib/mic";
import type { TruthCardData } from "@/lib/schemas";
import { useRole } from "@/lib/use-auth";
import { MicSheet } from "../learn/MicSheet";
import { SafetyScreen } from "../learn/SafetyScreen";
import { CardPage, TruthCard } from "../learn/TruthCard";
import { Button, IconButton, MathText, Notice, Sheet } from "../ui/ui";
import { ChatBo } from "./ChatBo";
import { MemoryBook } from "./MemoryBook";
import { VoiceNote } from "./VoiceNote";

const CallScreen = dynamic(() => import("./CallScreen").then((m) => m.CallScreen), { ssr: false });
const QUIZZES = 3;
type Voice = "note" | "call"; // nói một câu, hay gọi rảnh tay

export function ChatScreen() {
  const auth = useRole("student");
  const router = useRouter();
  const s = useChat();
  const mic = useMic();
  const [talking, setTalking] = useState<Voice | null>(null);
  const [asking, setAsking] = useState<Voice | null>(null); // vừa bấm nói hay gọi, máy còn phải hỏi quyền micro
  const [locked, setLocked] = useState(false); // chưa đồng ý dùng giọng nói
  const [parting, setParting] = useState<{ card: TruthCardData; go: () => void } | null>(null);
  const me = auth?.profile.user_id;
  useEffect(() => {
    if (!me) return;
    void openChat();
    return stopSpeaking;
  }, [me]);
  if (!auth) return null;

  const home = () => router.push("/pick/");
  async function leave(go = home) {
    const card = await leaveChat();
    if (card) setParting({ card, go });
    else go();
  }
  const toParent = () => void leave(() => setAuth(null)); // về màn chọn người dùng, như nút đưa máy ở màn chọn bài
  async function speak(how: Voice) {
    unlockAudio(); // đang ở trong cú chạm của bé
    stopSpeaking();
    if (!s.voice) return setLocked(true);
    if (useMic.getState().status === "off") useMic.setState({ status: "unknown", denied: false }); // bé bấm là muốn nói: lần trước từ chối thì hỏi lại
    await checkMic();
    const { status } = useMic.getState();
    if (status === "ok") setTalking(how);
    else if (status === "ask") setAsking(how);
  }
  const denied = () => { micDenied(); setAsking(null); setTalking(null); };

  if (parting) return <CardPage card={parting.card} onAck={parting.go} />;
  if (s.owed) return <CardPage card={s.owed} onAck={() => useChat.setState({ owed: null })} />;
  if (s.closed === "safety") return <SafetyScreen said={s.messages.slice(-1).flatMap((m) => (m.speaker === "bo" && m.text ? [m.text] : []))} onDone={home} />;
  if (talking === "call") return <CallScreen onHangUp={() => { stopSpeaking(); setTalking(null); }} onDenied={denied} />;
  return (
    <>
      <Talk name={auth.profile.nickname} onSpeak={(how) => void speak(how)} onLeave={() => void leave()} onParent={toParent}>
        {talking === "note" && <VoiceNote onCancel={() => setTalking(null)} onDenied={denied} onClip={(clip) => { setTalking(null); void sayToBo({ clip }); }} />}
      </Talk>
      <MicSheet
        open={!!asking && mic.status === "ask"}
        onClose={(ok) => { useMic.setState({ status: ok ? "ok" : "off" }); setTalking(ok ? asking : null); setAsking(null); }}
        onDenied={denied}
      />
      <Sheet title={chat.voice.locked} open={locked} onClose={() => setLocked(false)}>
        <p className="text-kid">{chat.voice.lockedBody}</p>
        <Button icon="lock" onPress={toParent}>{chat.voice.toParent}</Button>
        <Button tone="quiet" onPress={() => setLocked(false)}>{chat.voice.type}</Button>
      </Sheet>
    </>
  );
}

/** `children`: thanh thu âm, thay cho ô gõ khi bé đang nói. */
function Talk({ name, onSpeak, onLeave, onParent, children }: { name: string; onSpeak: (how: Voice) => void; onLeave: () => void; onParent: () => void; children: ReactNode }) {
  const s = useChat();
  const muted = useTalk((x) => x.muted);
  const denied = useMic((x) => x.denied);
  const [text, setText] = useState("");
  const [book, setBook] = useState(false);
  const input = useRef<HTMLTextAreaElement>(null);
  const end = useRef<HTMLDivElement>(null);
  // Thẻ dài gần hết màn: dừng ở câu Bơ dẫn vào thẻ, không trôi tuột xuống cuối thẻ
  useEffect(() => {
    const log = end.current?.parentElement;
    if (s.messages.at(-1)?.card) log?.querySelector("[data-lead]:nth-last-child(3)")?.scrollIntoView({ block: "start" });
    else end.current?.scrollIntoView({ block: "end" });
  }, [s.messages, s.busy, s.learned]);

  function send(value: string, note_id?: string) {
    unlockAudio();
    setText("");
    setBook(false);
    void sayToBo({ text: value, note_id });
  }
  const submit = () => { if (text.trim() && !s.busy) send(text.trim()); };
  const quiz = (n: MemoryNote) => send(chat.quiz(n.topic), n.id);
  function explain() {
    setText(chat.wrong);
    requestAnimationFrame(() => { const box = input.current; box?.focus(); box?.setSelectionRange(box.value.length, box.value.length); });
  }

  const claimed = !s.busy && (s.stance === "tra_loi" || s.stance === "giu_y"); // Bơ vừa khẳng định: mời bé kiểm
  const shut = s.closed === "limit";
  const score = s.memory.total ? chat.scoreShort(s.memory.sure, s.memory.total) : chat.memory.empty;
  return (
    <main aria-busy={s.busy} className="flex h-dvh flex-col bg-bg text-kid lg:grid lg:grid-cols-[3fr_2fr] lg:grid-rows-1">
      <div className="flex min-h-0 flex-1 flex-col">
        <header className="flex items-center gap-1 px-2 pt-[max(.25rem,env(safe-area-inset-top))] pb-1">
          <IconButton name="back" label={chat.leave} onPress={onLeave} />
          <ChatBo className="h-16 shrink-0" />
          <div className="min-w-0 flex-1 pl-1">
            <h1 className="truncate text-xl leading-tight">{chat.short}</h1>
            <p className="truncate text-ink-soft">{s.ready ? score : " "}</p>
          </div>
          <IconButton name={muted ? "mute" : "sound"} label={muted ? vi.learn.unmute : vi.learn.mute} onPress={() => setMuted(!muted)} />
          <IconButton name="notebook" label={chat.memory.title} onPress={() => setBook(true)} className="lg:hidden" />
        </header>

        <div role="log" aria-label={chat.title} tabIndex={0} className="paper-grid min-h-0 flex-1 overflow-y-auto border-t-2 border-line px-4 py-4 -outline-offset-4">
          <div className="mx-auto flex min-h-full w-full max-w-2xl flex-col justify-end gap-3">
            {!s.ready && !s.problem && <p role="status" className="text-ink-soft">{chat.loading}</p>}
            {s.ready && !s.messages.length && <Bubble>{s.memory.total ? chat.hello(name) : chat.helloEmpty(name)}</Bubble>}
            {s.messages.map((m) => <Line key={m.id} message={m} />)}
            {s.busy && <Bubble><span role="status" className="text-ink-soft">{chat.waiting}</span></Bubble>}
            {s.learned && (
              <div role="status" className="animate-rise self-start rounded-field border-l-4 border-done bg-done-bg px-4 py-2">
                <p><strong>{chat.learned}</strong> <MathText inline>{s.learned.content}</MathText></p>
                {s.learned.source === "chat" && <Button tone="quiet" size="flush" onPress={() => void forget(s.learned!.id)}>{chat.forget}</Button>}
              </div>
            )}
            <div ref={end} />
          </div>
        </div>

        <footer className="border-t-2 border-line">
          <div className="mx-auto flex w-full max-w-2xl flex-col gap-3 px-4 pt-3 pb-[max(1rem,env(safe-area-inset-bottom))]">
            {s.problem && (
              <Notice tone="warn">
                {s.problem.text ?? vi.problem.offline} {s.problem.retry && <Button tone="quiet" size="flush" onPress={s.problem.retry}>{vi.problem.retry}</Button>}
                {s.problem.parent && <Button tone="quiet" size="flush" onPress={onParent}>{chat.voice.toParent}</Button>}
              </Notice>
            )}
            {denied && <Notice>{chat.voice.denied}</Notice>}
            {shut ? <Notice>{chat.limit}</Notice> : s.ready && (
              <>
                {children ? null : claimed ? (
                  <div className="flex justify-center gap-3 typing:hidden">
                    <Button tone="paper" size="sm" onPress={() => send(chat.right)}>{chat.sayRight}</Button>
                    <Button tone="paper" size="sm" onPress={explain}>{chat.sayWrong}</Button>
                  </div>
                ) : s.memory.total > 0 && (
                  <div role="group" aria-label={chat.quizLead} className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 typing:hidden">
                    {s.memory.notes.slice(0, QUIZZES).map((n) => (
                      <Button key={n.id} tone="paper" size="sm" isDisabled={s.busy} className="max-w-72 shrink-0" onPress={() => quiz(n)}>
                        <span className="truncate">{chat.quizShort(n.topic)}</span>
                      </Button>
                    ))}
                  </div>
                )}
                {children || <form className="flex items-end gap-2" onSubmit={(e) => { e.preventDefault(); submit(); }}>
                  <Button tone="paper" size="icon" icon="phone" aria-label={chat.call.start} isDisabled={s.busy} onPress={() => onSpeak("call")} />
                  <textarea
                    ref={input}
                    value={text}
                    rows={text.length > 28 ? 2 : 1}
                    maxLength={300}
                    enterKeyHint="send"
                    aria-label={chat.type}
                    placeholder={chat.type}
                    onChange={(e) => setText(e.target.value)}
                    onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit(); } }}
                    className="min-h-14 min-w-0 flex-1 resize-none rounded-card border-2 border-line-strong bg-white px-4 py-3 text-kid placeholder:text-ink-soft"
                  />
                  {text.trim()
                    ? <Button key="send" type="submit" size="icon" icon="send" aria-label={chat.send} isDisabled={s.busy} />
                    : <Button key="mic" size="icon" icon="mic" aria-label={chat.voice.start} isDisabled={s.busy} onPress={() => onSpeak("note")} />}
                </form>}
              </>
            )}
          </div>
        </footer>
      </div>

      <aside aria-label={chat.memory.title} className="hidden flex-col gap-3 overflow-y-auto border-l-[3px] border-ink bg-paper p-6 lg:flex">
        <h2 className="text-3xl">{chat.memory.title}</h2>
        {s.ready && <MemoryBook memory={s.memory} busy={s.busy || shut || !!children} onQuiz={quiz} />}
      </aside>
      <Sheet title={chat.memory.title} open={book} onClose={() => setBook(false)}>
        <MemoryBook memory={s.memory} busy={s.busy || shut || !!children} onQuiz={quiz} />
        <Button tone="paper" onPress={() => setBook(false)}>{chat.memory.close}</Button>
      </Sheet>
    </main>
  );
}

const Bubble = ({ children }: { children: ReactNode }) => (
  <div className="max-w-[85%] self-start rounded-bubble rounded-bl-tail bg-bo-100 px-4 py-2.5 text-bubble font-semibold break-words">{children}</div>
);

function Line({ message: m }: { message: Message }) {
  if (m.card) return <TruthCard card={m.card} past />;
  if (m.speaker === "kid") {
    return (
      <div className="max-w-[85%] self-end rounded-bubble rounded-br-tail border-2 border-line bg-white px-4 py-2 break-words">
        <span className="sr-only">{chat.you}: </span><MathText inline>{m.text ?? ""}</MathText>
      </div>
    );
  }
  return (
    <div data-lead className="flex scroll-mt-4 flex-col gap-1">
      <Bubble><span className="sr-only">{chat.bo}: </span><MathText inline>{m.text ?? ""}</MathText></Bubble>
      {/* Học từ hôm nào, bao lâu chưa ôn: lâu quá thì bé biết mà ngờ */}
      {m.note && (m.stance === "tra_loi" || m.stance === "giu_y" || m.stance === "quen") && <p className="pl-2 text-ink-soft">{chat.from[m.note.source](dayOf(m.note.learned_on), m.note.days)}</p>}
    </div>
  );
}
