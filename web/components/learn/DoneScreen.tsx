"use client";

import { useRouter } from "next/navigation";
import { useEffect, useSyncExternalStore } from "react";
import { vi } from "@/copy/vi";
import { speak, stopSpeaking, useTalk } from "@/lib/audio";
import { readFinished, resetLearn, type Finished } from "@/lib/learn-store";
import { Bo } from "../bo/Bo";
import { Button, Frac, MathText } from "../ui/ui";
import { Notebook } from "./Notebook";

let cached: Finished | null | undefined;
const snapshot = () => (cached === undefined ? (cached = readFinished()) : cached);

export function DoneScreen() {
  const router = useRouter();
  const level = useTalk((s) => s.level);
  const done = useSyncExternalStore(() => () => { cached = undefined; }, snapshot, () => null);
  useEffect(() => {
    const finished = readFinished();
    if (!finished) return router.replace("/pick/");
    speak(finished.summary.text);
    if (finished.summary.ai_lesson) speak(finished.summary.ai_lesson.text, finished.summary.ai_lesson.audio_ref);
    speak(finished.summary.closing.text, finished.summary.closing.audio_ref);
    return stopSpeaking;
  }, [router]);
  if (!done) return null;
  const { summary } = done;
  const t = vi.done;
  return (
    <main className="paper-grid min-h-dvh px-4 py-6">
      <div className="mx-auto flex max-w-2xl flex-col gap-6 text-kid">
        <header className="flex flex-col items-center gap-3 text-center">
          <Bo mood="happy" talk={level} className="h-56" />
          <h1 className="text-3xl">{t.title}</h1>
          <p className="max-w-prose"><MathText>{summary.text}</MathText></p>
        </header>
        {summary.quiz.total > 0 && (
          <p className="flex items-center justify-center gap-4">
            <span className="text-5xl text-bo-600"><Frac n={summary.quiz.bo_correct} d={summary.quiz.total} /></span>
            <span className="max-w-72">{t.quiz(summary.quiz.bo_correct, summary.quiz.total)}</span>
          </p>
        )}
        {summary.ai_lesson && (
          <section className="rounded-card border-[3px] border-detective-600 bg-detective-50 p-5">
            <h2 className="text-2xl text-detective-600">{t.ai}</h2>
            <p className="mt-1 text-xl font-semibold leading-normal">{summary.ai_lesson.text}</p>
          </section>
        )}
        <section className="rounded-card border-2 border-line bg-paper p-5">
          <h2 className="mb-2 text-2xl">{vi.learn.notebook}</h2>
          <Notebook notes={summary.notebook} />
        </section>
        <Button wide onPress={() => { resetLearn(); router.push("/pick/"); }}>{t.finish}</Button>
      </div>
    </main>
  );
}
