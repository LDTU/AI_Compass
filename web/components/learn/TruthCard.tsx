"use client";

import { vi } from "@/copy/vi";
import { speak, stopSpeaking } from "@/lib/audio";
import type { TruthCardData } from "@/lib/schemas";
import { Button, focusHere, Frac, fractionsIn, MathText } from "../ui/ui";
import { StaticBar } from "./FractionBar";

const t = vi.card;

/** Giọng của sách, không phải của Bơ: giấy trắng viền chàm, phân số chồng, có nguồn. */
export function TruthCard({ card }: { card: TruthCardData }) {
  const shown = fractionsIn(card.example_text);
  return (
    <section aria-labelledby="truth-title" className="animate-rise overflow-hidden rounded-card border-[3px] border-truth-600 bg-white text-kid">
      <header className="flex flex-wrap items-baseline justify-between gap-x-3 bg-truth-600 px-5 py-2.5 text-white">
        <h2 id="truth-title" ref={focusHere} tabIndex={-1} className="text-2xl outline-none">{t.title}</h2>
        <p className="text-balance font-semibold">{t.from}</p>
      </header>
      <div className="flex flex-col gap-4 p-5">
        <p className="text-2xl font-bold leading-snug text-truth-700">
          <MathText>{card.rule_text}</MathText>
        </p>
        {shown.length > 0 && (
          <div className="flex flex-col gap-2">
            {shown.map(([n, d]) => (
              <div key={`${n}/${d}`} className="grid grid-cols-[2.5rem_1fr] items-center gap-3 text-xl">
                <Frac n={n} d={d} />
                <StaticBar n={n} d={d} />
              </div>
            ))}
          </div>
        )}
        <p>
          <MathText>{card.example_text}</MathText>
        </p>
        {card.common_trap && (
          <p className="text-ink-soft">
            {t.trap} <MathText>{card.common_trap}</MathText>
          </p>
        )}
        <p className="text-ink-soft">{card.source_ref}</p>
      </div>
    </section>
  );
}

/** Hai nút của thẻ, đặt ở chân màn: thẻ dài tới đâu bé cũng thấy lối đi tiếp. */
export function CardActions({ card, onAck, busy }: { card: TruthCardData; onAck: () => void; busy?: boolean }) {
  return (
    <div className="flex flex-col gap-1">
      <Button tone="truth" icon="check" wide isDisabled={busy} onPress={() => { stopSpeaking(); onAck(); }}>{t.ack}</Button>
      <Button tone="quiet" icon="sound" onPress={() => { stopSpeaking(); speak(card.rule_text, card.audio_ref); }}>{t.listen}</Button>
    </div>
  );
}

/** Thẻ chiếm cả màn: khi bé nghỉ hoặc bỏ bài lúc câu sai của Bơ chưa được đính chính. */
export function CardPage({ card, onAck }: { card: TruthCardData; onAck: () => void }) {
  return (
    <main className="flex h-dvh flex-col">
      <div className="paper-grid flex min-h-0 flex-1 overflow-y-auto p-4">
        <div className="m-auto w-full max-w-xl"><TruthCard card={card} /></div>
      </div>
      <footer className="border-t-2 border-line px-4 pt-3 pb-[max(1rem,env(safe-area-inset-bottom))]">
        <div className="mx-auto max-w-xl"><CardActions card={card} onAck={onAck} /></div>
      </footer>
    </main>
  );
}
