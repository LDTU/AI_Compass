"use client";

import { useState } from "react";
import { Bo } from "../bo/Bo";
import { StaticBar } from "../learn/FractionBar";
import { Button, Frac } from "../ui/ui";

/** Khoảnh khắc trung tâm của sản phẩm, thử được ngay: Bơ nói sai rất tự tin, người xem kiểm tra bằng hình. */
export function CatchBo() {
  const [answer, setAnswer] = useState<"right" | "wrong" | null>(null);
  return (
    <div className="paper-grid flex flex-col gap-4 rounded-card border-[3px] border-ink p-4 sm:p-6">
      <div className="flex items-end gap-3">
        <Bo mood={answer ? "happy" : "proud"} className="h-44 shrink-0 sm:h-56" />
        <p aria-live="polite" className="mb-8 rounded-bubble rounded-bl-sm bg-bo-100 px-5 py-3 text-bubble font-semibold leading-normal">
          {answer === "wrong" && "À, chia 3 phần thì mỗi phần nhỏ hơn. Bơ nhớ rồi!"}
          {answer === "right" && "Ơ, mình nhìn lại hai cái bánh nha. Phần của Bơ bé hơn kìa!"}
          {!answer && <>Bơ biết nè! <strong>1/3</strong> lớn hơn <strong>1/2</strong>, vì 3 lớn hơn 2.</>}
        </p>
      </div>
      <div className="grid grid-cols-[2.5rem_1fr] items-center gap-x-3 gap-y-2 text-2xl">
        <Frac n={1} d={3} /><StaticBar n={answer ? 1 : 0} d={3} tone="bg-bo-600" />
        <Frac n={1} d={2} /><StaticBar n={answer ? 1 : 0} d={2} tone="bg-bo-600" />
      </div>
      {answer ? (
        <Button tone="quiet" icon="redo" onPress={() => setAnswer(null)}>Xem lại từ đầu</Button>
      ) : (
        <div className="grid grid-cols-2 gap-4">
          <Button tone="paper" className="!px-2" onPress={() => setAnswer("right")}>Bơ nói đúng</Button>
          <Button tone="detective" className="!px-2" onPress={() => setAnswer("wrong")}>Bơ nói sai</Button>
        </div>
      )}
    </div>
  );
}
