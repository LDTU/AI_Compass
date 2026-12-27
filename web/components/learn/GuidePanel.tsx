"use client";

import { useEffect, useState } from "react";
import { tools } from "@/copy/tools";
import { vi } from "@/copy/vi";
import { speak, stopSpeaking } from "@/lib/audio";
import { inked, loadGuide, type Guide } from "@/lib/guide";
import type { Note } from "@/lib/schemas";
import { Button, fractionsIn, MathText, Notice } from "../ui/ui";
import { Bars } from "./FractionBar";
import { Choose } from "./Choose";

const t = tools.guide;

/** Bí kíp viết bằng mực tàng hình: bé chạm mới hiện chữ khóa, nên phải đọc tới chỗ quan trọng chứ không lướt qua. */
export function GuidePanel({ session, notes, start, onDone }: { session: string; notes: Note[]; start: boolean; onDone: () => void }) {
  const pages = notes.filter((n) => n.has_guide);
  const [ku, setKu] = useState((pages.find((n) => n.display !== "bo_da_hieu") ?? pages[0])?.ku_code ?? "");
  const [guide, setGuide] = useState<Guide | null>(null);
  const [broken, setBroken] = useState(false);
  useEffect(() => {
    let live = true;
    loadGuide(session, ku).then((g) => { if (live) { setGuide(g); setBroken(false); } }, () => { if (live) setBroken(true); });
    return () => { live = false; stopSpeaking(); };
  }, [session, ku]);
  return (
    <>
      <p className="text-kid">{t.lead}</p>
      <Choose label={t.which} options={pages.map((n) => ({ id: n.ku_code, text: n.title }))} value={ku} onChange={setKu} />
      {broken && <Notice tone="warn">{vi.problem.cantOpen}</Notice>}
      {guide?.ku_code === ku ? <Page key={ku} guide={guide} /> : !broken && <p role="status" className="text-kid text-ink-soft">{t.loading}</p>}
      <p className="text-kid font-semibold">{t.own}</p>
      <Button onPress={onDone}>{start ? t.start : t.back}</Button>
    </>
  );
}

function Page({ guide: g }: { guide: Guide }) {
  const [shown, setShown] = useState<ReadonlySet<number>>(new Set());
  const parts = inked(g.rule_text, g.secret_words);
  const left = Math.floor(parts.length / 2) - shown.size;
  return (
    <section aria-label={g.title} className="flex flex-col gap-4 rounded-card border-[3px] border-dashed border-truth-600 bg-white p-5 text-kid">
      <p className="text-2xl font-bold leading-[2.3]">
        {parts.map((text, i) =>
          i % 2 === 0 ? <MathText key={i}>{text}</MathText> : shown.has(i) ? (
            <mark key={i} className="animate-rise rounded-tail bg-truth-50 px-1 text-truth-700"><MathText>{text}</MathText></mark>
          ) : (
            <button key={i} type="button" aria-label={t.ink((i + 1) / 2)} onClick={() => setShown(new Set([...shown, i]))} className="invisible-ink mx-1 inline-block min-h-touch rounded-field px-3 align-middle select-none">
              <span aria-hidden className="invisible">{text}</span>
            </button>
          ),
        )}
      </p>
      <div aria-live="polite">
        {left > 0 ? <p className="text-ink-soft">{t.left(left)}</p> : (
          <div className="flex animate-rise flex-col gap-3">
            {fractionsIn(g.example_text).length > 0 && <Bars list={fractionsIn(g.example_text)} />}
            <p><MathText>{g.example_text}</MathText></p>
            <p className="text-ink-soft">{g.source_ref}</p>
          </div>
        )}
      </div>
      {left === 0 && <Button tone="quiet" icon="sound" className="self-start" onPress={() => { stopSpeaking(); speak(g.rule_text, g.audio_ref); }}>{t.listen}</Button>}
    </section>
  );
}
