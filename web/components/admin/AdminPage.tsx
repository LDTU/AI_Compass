"use client";

import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { admin as t, count, money, percent, usd } from "@/copy/admin";
import { byWork, costs, savedLimits, type Costs, type Limits } from "@/lib/admin";
import { get, patch } from "@/lib/api";
import { useRole } from "@/lib/use-auth";
import { Card, Field, Page, Problem } from "../parent/ui";
import { Button, cx, Notice } from "../ui/ui";
import { DayChart, Table } from "./DayChart";
import { Tabs } from "./Tabs";

const RANGES = [7, 30, 90] as const;

export function AdminPage() {
  const me = useRole("admin");
  const [days, setDays] = useState<number>(30);
  const { data, error, isPlaceholderData } = useQuery({ queryKey: ["costs", days], queryFn: () => get(costs, `/admin/costs?days=${days}`), enabled: !!me, placeholderData: keepPreviousData, staleTime: 0, refetchInterval: 60_000 });
  if (!me) return null;
  return (
    <Page title={t.title} signOut wide>
      <Tabs at="costs" />
      <Problem error={error} />
      {!data && !error && <p role="status">{t.loading}</p>}
      {data && (
        <>
          <Now data={data} />
          <fieldset className="flex flex-wrap items-center gap-2">
            <legend className="sr-only">{t.range}</legend>
            {RANGES.map((n) => (
              <label key={n} className={cx("flex min-h-touch cursor-pointer items-center rounded-full border-2 px-5 font-bold has-focus-visible:outline-3 has-focus-visible:outline-offset-2", days === n ? "border-bo-600 bg-bo-100" : "border-line-strong bg-white")}>
                <input type="radio" name="days" className="sr-only" checked={days === n} onChange={() => setDays(n)} />
                {t.days(n)}
              </label>
            ))}
          </fieldset>
          <div className={cx("flex flex-col gap-5 transition-opacity md:gap-6", isPlaceholderData && "opacity-50")}>
            <Totals data={data} />
            <Work data={data} />
            <Section title={t.byDay}><DayChart days={data.by_day} /></Section>
            <Section title={t.byModel}>
              <Table
                words={2}
                head={[t.model, t.work, t.cost, t.callsShort, t.tokensIn, t.tokensOut, t.latency, t.errors]}
                rows={data.by_model.map((m) => [m.model_or_provider, t.works[m.component] ?? m.component, money(m.cost_vnd), count(m.calls), count(m.tokens_in), count(m.tokens_out), m.latency_ms === null ? "" : t.seconds(m.latency_ms), count(m.errors)])}
              />
              {data.by_model.some((m) => ["stt", "tts"].includes(m.component) && !m.cost_vnd) && <p className="text-ink-soft">{t.localNote}</p>}
            </Section>
          </div>
          {data.families.length > 0 && (
            <Section title={t.families}>
              <Table head={[t.family, t.callsShort, t.cost]} rows={data.families.map((f) => [f.code, count(f.calls), money(f.cost_vnd)])} />
              <p className="text-ink-soft">{t.familiesNote}</p>
            </Section>
          )}
          <LimitsForm key={JSON.stringify(data.limits)} now={data.limits} />
        </>
      )}
    </Page>
  );
}

const Section = ({ title, children }: { title: string; children: ReactNode }) => (
  <Card className="flex min-w-0 flex-col gap-4"><h2 className="text-2xl">{title}</h2>{children}</Card>
);

/** Điều cần biết trước tiên: tháng này còn cách trần bao xa. */
function Now({ data: { month_vnd, today_vnd, last_month_vnd, forecast_vnd, total_vnd, usd_vnd, limits, activity, has_key, lesson_mock } }: { data: Costs }) {
  const cap = limits.system_monthly_cap_vnd;
  const share = cap ? Math.min(100, (month_vnd / cap) * 100) : 100;
  return (
    <Card className="flex flex-col gap-4">
      <div>
        <h2 className="text-lg">{t.month}</h2>
        <p><strong className="font-display text-4xl">{money(month_vnd)}</strong> {t.ofCap(money(cap))}</p>
      </div>
      <div role="meter" aria-label={t.month} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(share)} className={cx("h-3 overflow-hidden rounded-full", share < 80 ? "bg-bo-100" : "bg-fuzzy-bg")}>
        <div className={cx("h-full rounded-full", share < 80 ? "bg-bo-600" : share < 100 ? "bg-fuzzy" : "bg-fix-700")} style={{ width: `${share}%` }} />
      </div>
      {share >= 80 && <Notice tone="warn">{share >= 100 ? t.capReached : t.capNear}</Notice>}
      {lesson_mock && <Notice tone="warn">{t.mockLesson}</Notice>}
      {!has_key && <Notice tone="warn">{t.mockChat}</Notice>}
      <dl className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Fact name={t.today}>{money(today_vnd)}</Fact>
        <Fact name={t.forecast}>{forecast_vnd === null ? t.forecastNone : money(forecast_vnd)}</Fact>
        <Fact name={t.lastMonth}>{money(last_month_vnd)}</Fact>
        <Fact name={t.allTime}>{money(total_vnd)} <span className="block text-base font-normal text-ink-soft">{usd(total_vnd / usd_vnd)}</span></Fact>
      </dl>
      <p className="text-ink-soft">{t.activity(activity.children_today, activity.messages_today, activity.voice_today)}. {t.notes(count(activity.notes))}. {t.rate(money(usd_vnd))}</p>
    </Card>
  );
}

function Work({ data }: { data: Costs }) {
  const works = byWork(data);
  if (!works.length) return null;
  return (
    <Section title={t.byWork}>
      <Table
        head={[t.work, t.cost, t.average, t.timesHead, t.share]}
        rows={works.map((w) => [t.groups[w.id], money(w.vnd), w.each === null ? "" : t.each[w.id](money(w.each)), w.times ? t.times[w.id](count(w.times)) : "", percent(w.share)])}
      />
    </Section>
  );
}

function Totals({ data: { range } }: { data: Costs }) {
  return (
    <dl className="grid grid-cols-2 gap-4 rounded-panel border-2 border-line bg-white p-5 lg:grid-cols-3">
      <Fact name={t.total}>{money(range.cost_vnd)}</Fact>
      <Fact name={t.calls}>{count(range.calls)}</Fact>
      <Fact name={t.tokens}>{t.tokensOf(count(range.tokens_in), count(range.tokens_out))}</Fact>
    </dl>
  );
}

const Fact = ({ name, children }: { name: string; children: ReactNode }) => (
  <div><dt className="text-ink-soft">{name}</dt><dd className="text-xl font-bold">{children}</dd></div>
);

const NUMBERS = [["chat_daily_turns", t.dailyTurns, undefined], ["family_monthly_cap_vnd", t.familyCap, t.familyCapHint], ["system_monthly_cap_vnd", t.systemCap, t.systemCapHint]] as const;

function LimitsForm({ now }: { now: Limits }) {
  const client = useQueryClient();
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [failure, setFailure] = useState<unknown>(null);
  const [bad, setBad] = useState<string[]>([]);

  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const numbers = NUMBERS.map(([key]) => [key, String(form.get(key)).trim()] as const);
    const wrong = numbers.filter(([key, v]) => !/^\d{1,9}$/.test(v) || (key === "chat_daily_turns" && (+v < 1 || +v > 500))).map(([key]) => key);
    setBad(wrong);
    setFailure(null);
    setSaved(false);
    if (wrong.length) return;
    setBusy(true);
    try {
      await patch(savedLimits, "/admin/limits", { chat_enabled: form.has("chat_enabled"), ...Object.fromEntries(numbers.map(([k, v]) => [k, +v])) });
      setSaved(true);
      await client.invalidateQueries({ queryKey: ["costs"] });
    } catch (error) {
      setFailure(error);
    }
    setBusy(false);
  }

  return (
    <Section title={t.limits}>
      <p>{t.limitsLead}</p>
      <form noValidate onSubmit={(e) => void save(e)} className="flex flex-col gap-5">
        <label className="flex min-h-touch cursor-pointer items-start gap-3">
          <input type="checkbox" name="chat_enabled" defaultChecked={now.chat_enabled} className="mt-0.5 size-6 shrink-0 accent-bo-600" />
          <span><span className="block font-bold">{t.chatEnabled}</span><span className="block text-ink-soft">{t.chatEnabledHint}</span></span>
        </label>
        <div className="grid items-end gap-5 md:grid-cols-3">
          {NUMBERS.map(([key, label, hint]) => <Field key={key} id={key} name={key} label={label} hint={hint} inputMode="numeric" defaultValue={now[key]} error={bad.includes(key) ? t.needNumber : undefined} />)}
        </div>
        <Problem error={failure} />
        <div className="flex items-center gap-4"><Button type="submit" isBusy={busy}>{t.save}</Button>{saved && <p role="status" className="font-bold text-done">{t.saved}</p>}</div>
      </form>
    </Section>
  );
}
