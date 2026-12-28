"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState, type ReactNode } from "react";
import { corner as t } from "@/copy/corner";
import { vi } from "@/copy/vi";
import { ApiError } from "@/lib/api";
import { buy, look, wear, wornIn, type Corner, type Item } from "@/lib/corner";
import { useRole } from "@/lib/use-auth";
import { Bo, Wear, type Mood } from "../bo/Bo";
import { LevelBadge } from "../learn/Extras";
import { StaticBar } from "../learn/FractionBar";
import { Icon } from "../ui/Icon";
import { Button, cx, IconButton, Notice, Sheet } from "../ui/ui";

const oops = (error: unknown) => (error instanceof ApiError && error.code !== "OFFLINE" ? error.message : t.offline);

export function CornerScreen() {
  const auth = useRole("student");
  const router = useRouter();
  const client = useQueryClient();
  const key = ["corner", auth?.profile.user_id];
  const { data, error, refetch } = useQuery({ queryKey: key, queryFn: look, enabled: !!auth, staleTime: 0 });
  const [trying, setTrying] = useState<Item | null>(null);
  const [mood, setMood] = useState<Mood>("idle");
  const change = useMutation({
    mutationFn: (item: Item) => (item.owned ? wear(item.code, !item.worn) : buy(item.code)),
    onSuccess: (fresh, item) => {
      client.setQueryData(key, fresh);
      setTrying(null);
      setMood(item.worn ? "idle" : "happy");
    },
  });
  if (!auth) return null;

  function pick(item: Item) {
    change.reset();
    if (item.owned) change.mutate(item);
    else setTrying(item);
  }
  return (
    <main className="paper-grid min-h-dvh text-kid">
      <div className="mx-auto flex max-w-5xl flex-col gap-6 px-4 pt-3 pb-10">
        <header className="flex items-center gap-2">
          <IconButton name="back" label={t.back} onPress={() => router.push("/pick/")} />
          <h1 className="flex-1 text-3xl">{t.title}</h1>
          {data && <Stars n={data.stars} />}
        </header>
        {error && (
          <Notice tone="warn">
            {error instanceof ApiError && error.code !== "OFFLINE" ? t.signedOut : t.offline} <Button tone="quiet" onPress={() => void refetch()}>{t.retry}</Button>
          </Notice>
        )}
        {!data && !error && <p role="status" className="text-ink-soft">{t.loading}</p>}
        {data && (
          <>
            {/* Bơ đứng yên một chỗ trong lúc bé kéo tủ đồ, để thấy ngay Bơ mặc vào trông thế nào */}
            <div className="grid gap-5 md:grid-cols-[18rem_1fr] md:items-start md:gap-8">
              <div className="sticky top-0 z-10 -mx-4 flex flex-col items-center gap-3 border-b-2 border-line bg-bg px-4 pt-5 pb-3 md:top-4 md:mx-0 md:rounded-card md:border-2 md:bg-white md:pt-8 md:pb-5">
                <Bo mood={mood} wears={wornIn(data)} className="h-40 md:h-64" />
                <LevelBadge level={data.level} />
                <p className="hidden text-center text-balance md:block">{data.level < vi.exam.levels.length ? t.nextLevel : t.topLevel}</p>
              </div>
              <Part title={t.items.title}>
                <p className="-mt-2 text-ink-soft">{t.items.lead}</p>
                {change.isError && !trying && <Notice tone="warn">{oops(change.error)}</Notice>}
                <ul className="grid grid-cols-2 gap-3 min-[24rem]:grid-cols-3 lg:grid-cols-4">
                  {data.items.map((item) => <li key={item.code}><Tile item={item} busy={change.isPending} onPick={() => pick(item)} /></li>)}
                </ul>
              </Part>
            </div>
            <Knowledge corner={data} />
            <Counts counts={data.counts} />
            <Earning earning={data.earning} />
          </>
        )}
      </div>
      {data && (
        <Sheet open={!!trying} title={trying ? t.items.tryOn(t.items.names[trying.code]!) : ""} onClose={() => setTrying(null)}>
          {trying && (
            <>
              <Bo mood="happy" wears={[...data.items.filter((i) => i.worn && i.slot !== trying.slot).map((i) => i.code), trying.code]} className="mt-4 h-52 self-center" />
              <p className="text-center text-kid">{data.stars >= trying.price ? t.items.left(data.stars - trying.price) : t.items.missing(trying.price - data.stars)}</p>
              {change.isError && <Notice tone="warn">{oops(change.error)}</Notice>}
              {data.stars >= trying.price && <Button icon="star" isBusy={change.isPending} onPress={() => change.mutate(trying)}>{t.items.buy(trying.price)}</Button>}
              <Button tone="paper" onPress={() => setTrying(null)}>{t.items.later}</Button>
            </>
          )}
        </Sheet>
      )}
    </main>
  );
}

const Stars = ({ n }: { n: number }) => (
  <p className="flex shrink-0 items-center gap-1.5 rounded-full border-[3px] border-ink bg-white px-4 py-1 font-display text-2xl font-bold" aria-label={t.stars(n)} role="status">
    <Icon name="star" className="size-6 text-seed-600" /> {n}
  </p>
);

const Part = ({ title, children }: { title: string; children: ReactNode }) => (
  <section className="flex flex-col gap-4">
    <h2 className="text-2xl">{title}</h2>
    {children}
  </section>
);

/** Khung nhìn vào đúng chỗ món đồ nằm trên người Bơ. */
const FRAME: Record<string, string> = {
  mu: "36 -14 168 104", kinh: "56 72 128 80", co: "40 128 160 100", "co-ao-choang": "-10 130 260 150",
  "choi-bong": "166 222 80 68", "choi-bong-bay": "-34 4 132 116", "choi-dieu": "-34 -2 132 118",
};

function Tile({ item, busy, onPick }: { item: Item; busy: boolean; onPick: () => void }) {
  return (
    <button
      type="button"
      aria-pressed={item.owned ? item.worn : undefined}
      disabled={busy}
      onClick={onPick}
      className={cx("flex h-full w-full flex-col items-center gap-1 rounded-card border-[3px] p-3 text-center active:translate-y-1 hover:not-disabled:brightness-95", item.worn ? "border-bo-600 bg-bo-100" : item.owned ? "border-ink bg-white" : "border-dashed border-line-strong bg-paper")}
    >
      <svg viewBox={FRAME[item.code] ?? FRAME[item.slot]} aria-hidden className="h-16 w-full"><Wear code={item.code} back /><Wear code={item.code} /></svg>
      <span className="font-bold leading-tight">{t.items.names[item.code]}</span>
      <span className={cx("mt-auto flex items-center gap-1 font-semibold", item.worn ? "text-bo-800" : "text-ink-soft")}>
        {item.owned ? item.worn && <Icon name="check" className="size-5" /> : <Icon name="star" className="size-5 text-seed-600" />}
        {item.worn ? t.items.worn : item.owned ? t.items.owned : t.items.price(item.price)}
      </span>
    </button>
  );
}

function Knowledge({ corner: { knowledge: k, lessons } }: { corner: Corner }) {
  const c = t.knowledge;
  const parts = [
    { n: k.sure, label: c.sure, tone: "bg-bo-600" },
    { n: k.fuzzy, label: c.fuzzy, tone: "bg-chart-3" },
    { n: k.forgotten, label: c.forgotten, tone: "bg-todo" },
  ];
  if (!k.total) return <Part title={c.title}><Notice>{c.empty}</Notice></Part>;
  return (
    <Part title={c.title}>
      <div className="flex flex-col gap-3 rounded-card border-[3px] border-ink bg-white p-5">
        <p className="font-display text-3xl font-bold leading-tight">{c.total(k.total)}</p>
        <div aria-hidden className="flex h-6 gap-0.5 overflow-hidden rounded-bar">
          {parts.map((p) => p.n > 0 && <span key={p.label} className={p.tone} style={{ flex: p.n }} />)}
        </div>
        <ul aria-label={c.split} className="flex flex-wrap gap-x-6 gap-y-1">
          {parts.map((p) => (
            <li key={p.label} className="flex items-center gap-2"><span aria-hidden className={cx("size-4 rounded-tail", p.tone)} />{p.label} <strong>{p.n}</strong></li>
          ))}
        </ul>
        {k.told > 0 && <p>{c.told(k.told)}</p>}
        {k.fuzzy + k.forgotten > 0 && <p>{c.review}</p>}
      </div>
      <ul className="grid gap-3 md:grid-cols-2">
        {lessons.map((l) => (
          <li key={l.code} className="flex flex-col gap-2 rounded-card border-2 border-line bg-white p-4">
            <h3 className="text-xl leading-tight">{l.name}</h3>
            <StaticBar n={l.learned} d={l.total} tone="bg-bo-600" label={c.lesson(l.learned, l.total)} />
            <p className="flex flex-wrap justify-between gap-x-4">
              <span aria-hidden>{c.lesson(l.learned, l.total)}</span>
              {l.passed && <span className="flex items-center gap-1.5 font-bold text-seed-800"><Icon name="star" className="size-5" /> {c.passed}</span>}
            </p>
          </li>
        ))}
      </ul>
    </Part>
  );
}

const Counts = ({ counts }: { counts: Corner["counts"] }) => (
  <Part title={t.counts.title}>
    <ul className="grid grid-cols-2 gap-x-6 gap-y-3 md:grid-cols-4">
      {(["sessions", "passed", "caught", "reviews"] as const).map((key) => (
        <li key={key} className="flex items-baseline gap-2 border-t-[3px] border-ink pt-2 leading-snug"><strong className="font-display text-3xl">{counts[key]}</strong> {t.counts[key]}</li>
      ))}
    </ul>
  </Part>
);

const Earning = ({ earning }: { earning: Corner["earning"] }) => (
  <Part title={t.earning.title}>
    <ul className="flex flex-col divide-y-2 divide-dashed divide-line">
      {(["passed", "caught", "learned", "kept"] as const).map((key) => (
        <li key={key} className="flex items-center justify-between gap-4 py-2">
          {t.earning[key]}
          <span className="flex shrink-0 items-center gap-1.5 font-display text-xl font-bold"><Icon name="star" className="size-5 text-seed-600" /> {t.items.price(earning[key])}</span>
        </li>
      ))}
    </ul>
    <p className="text-ink-soft">{t.earning.note}</p>
  </Part>
);
