"use client";

import { useRef, useState, type PointerEvent } from "react";
import { tools } from "@/copy/tools";
import type { KidTurn } from "@/lib/learn-store";
import type { Builder, Note } from "@/lib/schemas";
import { Button, cx } from "../ui/ui";
import { Choose } from "./Choose";

const t = tools.tiles;

/** Lắp thẻ thành một quy tắc (§11.6.6). Chạm là chính, kéo là thêm. Khuôn câu và thẻ đến từ nội dung bài, không có gì
 * riêng của phân số ở đây; đúng sai do server kết luận sau khi gửi. */
export function RuleBuilder({ builders, notes, busy, onSend }: { builders: Builder[]; notes: Note[]; busy: boolean; onSend: (turn: Extract<KidTurn, { kind: "tiles" }>) => void }) {
  const known = (b: Builder) => notes.find((n) => n.ku_code === b.ku_code)?.display === "bo_da_hieu";
  const [ku, setKu] = useState((builders.find((b) => !known(b)) ?? builders[0]!).ku_code);
  return (
    <>
      <p className="text-kid">{t.lead}</p>
      <Choose label={t.which} options={builders.map((b) => ({ id: b.ku_code, text: b.title }))} value={ku} onChange={setKu} />
      <Board key={ku} builder={builders.find((b) => b.ku_code === ku)!} busy={busy} onSend={onSend} />
    </>
  );
}

function Board({ builder, busy, onSend }: { builder: Builder; busy: boolean; onSend: (turn: Extract<KidTurn, { kind: "tiles" }>) => void }) {
  const { slots, frame } = builder;
  const [pick, setPick] = useState<Record<string, string>>({});
  const [active, setActive] = useState(slots[0]!.id);
  const textOf = (slot: string) => slots.find((s) => s.id === slot)?.options.find((o) => o.id === pick[slot])?.text;
  const full = slots.every((s) => pick[s.id]);
  function place(slot: string, option: string) {
    const next = { ...pick, [slot]: option };
    setPick(next);
    setActive(slots.find((s) => !next[s.id])?.id ?? slot);
  }
  const says = frame.replace(/\{(\w+)\}/g, (_, id: string) => textOf(id) ?? "");
  return (
    <div className="flex flex-col gap-4">
      <p className="rounded-card border-2 border-line bg-white p-4 text-2xl font-bold leading-[2.4]">
        {frame.split(/\{(\w+)\}/).map((part, i) => {
          if (i % 2 === 0) return <span key={i}>{part}</span>;
          const text = textOf(part);
          return (
            <button
              key={i}
              type="button"
              data-slot={part}
              aria-label={t.slot((i + 1) / 2, text)}
              aria-pressed={active === part}
              onClick={() => setActive(part)}
              className={cx("mx-1 inline-block min-h-touch min-w-24 rounded-field border-[3px] px-3 align-middle leading-tight", text ? "border-solid bg-bo-100" : "border-dashed bg-paper", active === part ? "border-bo-600" : "border-line-strong")}
            >
              {text ? <span key={text} className="pop inline-block">{text}</span> : <span aria-hidden>?</span>}
            </button>
          );
        })}
      </p>
      <div role="group" aria-label={t.tray} className="flex flex-wrap justify-center gap-3">
        {slots.find((s) => s.id === active)!.options.map((o) => (
          <Tile key={`${active}-${o.id}`} text={o.text} slot={active} used={pick[active] === o.id} onPlace={() => place(active, o.id)} />
        ))}
      </div>
      <Button icon="send" isDisabled={!full || busy} onPress={() => onSend({ kind: "tiles", tiles: { ku_code: builder.ku_code, pick }, says })}>{t.send}</Button>
    </div>
  );
}

function Tile({ text, slot, used, onPlace }: { text: string; slot: string; used: boolean; onPlace: () => void }) {
  const from = useRef<{ x: number; y: number } | null>(null);
  const dragged = useRef(false);
  const [by, setBy] = useState<[number, number] | null>(null);
  function move(e: PointerEvent) {
    if (!from.current) return;
    const [x, y] = [e.clientX - from.current.x, e.clientY - from.current.y];
    if (Math.hypot(x, y) > 8) dragged.current = true;
    if (dragged.current) setBy([x, y]);
  }
  function drop(e: PointerEvent) {
    if (dragged.current && document.elementsFromPoint(e.clientX, e.clientY).some((el) => el.closest(`[data-slot="${slot}"]`))) onPlace();
    from.current = null;
    setBy(null);
  }
  return (
    <button
      type="button"
      aria-pressed={used}
      onPointerDown={(e) => { from.current = { x: e.clientX, y: e.clientY }; dragged.current = false; e.currentTarget.setPointerCapture(e.pointerId); }}
      onPointerMove={move}
      onPointerUp={drop}
      onPointerCancel={() => { from.current = null; setBy(null); }}
      onClick={() => { if (!dragged.current) onPlace(); dragged.current = false; }}
      style={by ? { transform: `translate(${by[0]}px, ${by[1]}px)` } : undefined}
      className={cx("min-h-14 touch-none rounded-panel border-[3px] border-ink px-5 py-2 font-display text-xl font-bold leading-tight shadow-press select-none", used ? "bg-bo-100" : "bg-white", by && "relative z-10")}
    >
      {text}
    </button>
  );
}
