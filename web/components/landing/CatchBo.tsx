"use client";

import { useState } from "react";
import { landing } from "@/copy/site";
import { Bo } from "../bo/Bo";
import { StaticBar } from "../learn/FractionBar";
import { Button, Frac, MathText } from "../ui/ui";

const t = landing.try;

/** Khoảnh khắc trung tâm của sản phẩm, thử được ngay: Bơ nói sai rất tự tin, người xem kiểm tra bằng hình. */
export function CatchBo() {
  const [answer, setAnswer] = useState<"right" | "wrong" | null>(null);
  return (
    <div className="paper-grid flex flex-col gap-4 rounded-card border-[3px] border-ink p-4 sm:p-6">
      <div className="flex items-end gap-3">
        <Bo mood={answer ? "happy" : "proud"} className="h-44 shrink-0 sm:h-56" />
        <p aria-live="polite" className="mb-8 rounded-bubble rounded-bl-sm bg-bo-100 px-5 py-3 text-bubble font-semibold leading-normal">
          <MathText inline>{answer === "wrong" ? t.caught : answer === "right" ? t.missed : t.claim}</MathText>
        </p>
      </div>
      <div className="grid grid-cols-[2.5rem_1fr] items-center gap-x-3 gap-y-2 text-xl">
        <Frac n={1} d={3} /><StaticBar n={answer ? 1 : 0} d={3} tone="bg-bo-600" />
        <Frac n={1} d={2} /><StaticBar n={answer ? 1 : 0} d={2} tone="bg-bo-600" />
      </div>
      {answer ? (
        <Button tone="quiet" icon="redo" onPress={() => setAnswer(null)}>{t.again}</Button>
      ) : (
        <div className="grid grid-cols-2 gap-4">
          <Button tone="paper" size="pair" onPress={() => setAnswer("right")}>{t.right}</Button>
          <Button tone="detective" size="pair" onPress={() => setAnswer("wrong")}>{t.wrong}</Button>
        </div>
      )}
    </div>
  );
}
