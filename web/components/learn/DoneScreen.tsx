"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useSyncExternalStore } from "react";
import { done as copy } from "@/copy/pick";
import { vi } from "@/copy/vi";
import { voiceOf } from "@/lib/api";
import { speak, speakBlob, stopSpeaking, useTalk } from "@/lib/audio";
import { getAuth } from "@/lib/auth";
import { readFinished, resetLearn, type Finished } from "@/lib/learn-store";
import { Bo } from "../bo/Bo";
import { Icon } from "../ui/Icon";
import { Button, focusHere } from "../ui/ui";
import { LevelBadge, Party } from "./Extras";
import { Notebook } from "./Notebook";

const Radar = dynamic(() => import("../parent/Radar").then((m) => m.Radar), { ssr: false });

let cached: Finished | null | undefined;
const snapshot = () => (cached === undefined ? (cached = readFinished()) : cached);

export function DoneScreen() {
  const router = useRouter();
  const level = useTalk((s) => s.level);
  const done = useSyncExternalStore(() => () => { cached = undefined; }, snapshot, () => null);
  useEffect(() => {
    const finished = readFinished();
    if (!finished) return router.replace("/pick/");
    speakBlob(finished.summary.text, voiceOf(finished.session, "summary"));
    if (finished.summary.ai_lesson) speak(finished.summary.ai_lesson.text, finished.summary.ai_lesson.audio_ref);
    speak(finished.summary.closing.text, finished.summary.closing.audio_ref);
    return stopSpeaking;
  }, [router]);
  if (!done) return null;
  const { summary } = done;
  const t = copy;
  return (
    <main className="paper-grid flex min-h-dvh flex-col text-kid">
      <div className="mx-auto flex w-full max-w-2xl flex-1 flex-col gap-5 px-4 py-6">
        <header className="flex flex-col items-center gap-3 text-center">
          <Bo mood="happy" wears={getAuth()?.profile.wears} talk={level} className="h-44" />
          <h1 ref={focusHere} tabIndex={-1} className="text-3xl outline-none">{t.title}</h1>
          <div className="flex flex-col gap-1 rounded-bubble bg-bo-100 px-5 py-3 text-balance text-bubble font-semibold leading-normal">
            <p>{summary.text}</p>
            {summary.quiz.total > 0 && <p>{vi.exam.score(summary.quiz.bo_correct, summary.quiz.total)}</p>}
          </div>
          {summary.exam.passed && <Party />}
          {summary.exam.passed && <LevelBadge level={summary.exam.bo_level} />}
          {!!summary.stars && (
            <Link href="/corner/" onClick={resetLearn} className="flex items-center gap-3 rounded-card border-[3px] border-ink bg-white px-5 py-3 text-left shadow-press active:translate-y-1 active:shadow-none">
              <Icon name="star" className="stamp size-9 text-seed-600" />
              <span><strong className="block font-display text-2xl leading-tight">{t.stars(summary.stars)}</strong><span className="underline underline-offset-4">{t.corner}</span></span>
            </Link>
          )}
        </header>
        {summary.ai_lesson && (
          <section className="rounded-card border-[3px] border-detective-600 bg-detective-50 p-5">
            <h2 className="text-2xl text-detective-600">{t.ai}</h2>
            <p className="mt-1 text-xl font-semibold leading-normal">{summary.ai_lesson.text}</p>
          </section>
        )}
        <section className="rounded-card border-2 border-line bg-paper p-5">
          <h2 className="mb-2 text-2xl">{vi.learn.notebook}</h2>
          <Notebook notes={summary.notebook} />
          <p className="mt-2 rounded-bubble bg-bo-100 px-5 py-3 text-bubble font-semibold leading-normal">{summary.closing.text}</p>
        </section>
        {summary.demo_radar && summary.demo_radar.length > 0 && (
          <section className="rounded-card border-2 border-line bg-white p-5">
            <h2 className="mb-2 text-2xl">{t.radar}</h2>
            <Radar spots={summary.demo_radar} />
          </section>
        )}
      </div>
      {/* Lối ra luôn ở chân màn, bé không phải cuộn đi tìm */}
      <footer className="sticky bottom-0 border-t-2 border-line bg-bg px-4 pt-3 pb-[max(1rem,env(safe-area-inset-bottom))]">
        <div className="mx-auto max-w-2xl"><Button wide onPress={() => { resetLearn(); router.push("/pick/"); }}>{t.finish}</Button></div>
      </footer>
    </main>
  );
}
