"use client";

import { vi } from "@/copy/vi";
import { speak, stopSpeaking } from "@/lib/audio";
import type { TruthCardData } from "@/lib/schemas";
import { Button, Frac, fractionsIn, MathText } from "../ui/ui";
import { StaticBar } from "./FractionBar";

/** Thẻ vừa hiện thì trình đọc màn hình đọc từ đầu thẻ, bàn phím đi tiếp từ đó. */
const focus = (title: HTMLElement | null) => title?.focus({ preventScroll: true });

/** Giọng của sách, không phải của Bơ: giấy trắng viền chàm, phân số chồng, có nguồn. */
export function TruthCard({ card, onAck, busy, ackLabel = vi.card.ack }: { card: TruthCardData; onAck: () => void; busy?: boolean; ackLabel?: string }) {
  const t = vi.card;
  const shown = fractionsIn(card.example_text);
  return (
    <section aria-labelledby="truth-title" className="animate-rise overflow-hidden rounded-card border-[3px] border-truth-600 bg-white text-kid">
      <header className="flex flex-wrap items-baseline justify-between gap-x-3 bg-truth-600 px-5 py-2.5 text-white">
        <h2 id="truth-title" ref={focus} tabIndex={-1} className="text-2xl outline-none">{t.title}</h2>
        <p className="text-base font-semibold">{t.from}</p>
      </header>
      <div className="flex flex-col gap-4 p-5">
        <p className="text-2xl font-bold leading-snug text-truth-700">
          <MathText>{card.rule_text}</MathText>
        </p>
        {shown.length > 0 && (
          <div className="flex flex-col gap-2">
            {shown.map(([n, d]) => (
              <div key={`${n}/${d}`} className="grid grid-cols-[2.5rem_1fr] items-center gap-3 text-2xl">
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
        <p className="text-base text-ink-soft">{card.source_ref}</p>
        <div className="flex flex-col gap-1">
          <Button tone="truth" icon="check" wide isDisabled={busy} onPress={() => { stopSpeaking(); onAck(); }}>
            {ackLabel}
          </Button>
          <Button tone="quiet" icon="sound" onPress={() => { stopSpeaking(); speak(card.rule_text, card.audio_ref); }}>
            {t.listen}
          </Button>
        </div>
      </div>
    </section>
  );
}
