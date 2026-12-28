"use client";

import { vi } from "@/copy/vi";
import { Bo } from "../bo/Bo";
import { Button, focusHere } from "../ui/ui";

/** Bé vừa kể một điều đáng lo: màn yên tĩnh, chỉ có lời của Bơ và số 111. */
export function SafetyScreen({ said, onDone }: { said: string[]; onDone: () => void }) {
  const note = vi.safety.callNote; // câu của Bơ có thể đã nói đúng ý này
  return (
    <main className="grid min-h-dvh place-items-center bg-bg p-5">
      <div className="flex w-full max-w-md flex-col items-center gap-5 text-center text-kid">
        <Bo mood="idle" still className="h-44" />
        <h1 ref={focusHere} tabIndex={-1} className="sr-only">{vi.safety.title}</h1>
        {(said.length ? said : [vi.safety.listened]).map((text) => <p key={text} className="text-bubble font-semibold">{text}</p>)}
        <a href="tel:111" className="flex min-h-14 w-full flex-col items-center justify-center rounded-full bg-truth-600 px-6 py-2 font-display text-2xl font-bold leading-tight text-white">
          {vi.safety.call}
        </a>
        {!said.some((text) => text.toLowerCase().includes(note.toLowerCase())) && <p className="text-ink-soft">{note}</p>}
        <Button tone="paper" onPress={onDone}>{vi.safety.done}</Button>
      </div>
    </main>
  );
}
