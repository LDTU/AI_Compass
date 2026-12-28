"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import * as z from "zod/mini";
import { adult } from "@/copy/parent";
import { get, request } from "@/lib/api";
import { changeSince } from "@/lib/report";
import { report as reportSchema } from "@/lib/schemas";
import { useRole } from "@/lib/use-auth";
import { Button } from "../ui/ui";
import { ReportView } from "./ReportView";
import { Empty, Field, Page, Problem, shortDay, toFamily } from "./ui";

const t = adult.report;

const when = (iso: string) => t.when(shortDay(iso), new Date(iso).toLocaleTimeString("vi-VN", { timeStyle: "short" }));

export function ReportPage() {
  const me = useRole("parent");
  const student = useSearchParams().get("student") ?? "";
  const [chosen, setChosen] = useState("");
  const { data, error } = useQuery({
    queryKey: ["reports", student],
    queryFn: () => get(z.object({ reports: z.array(reportSchema) }), `/students/${student}/reports`),
    enabled: !!me && !!student,
    staleTime: 0,
    // Báo cáo viết xong sau buổi học vài giây: tự hỏi lại trong khoảng một phút
    refetchInterval: ({ state }) => (state.dataUpdateCount < 20 && !state.data?.reports[0]?.content ? 3000 : false),
  });
  if (!me) return null;
  const list = data?.reports ?? [];
  const shown = list.find((r) => r.report_id === chosen) ?? list[0];
  return (
    <Page title={t.title} back={toFamily}>
      <Problem error={error} />
      {data && !shown && <Empty mood="idle">{t.empty}</Empty>}
      {list.length > 1 && (
        <Field id="which" label={t.which} value={shown?.report_id} onChange={(e) => setChosen((e.target as unknown as HTMLSelectElement).value)}>
          {list.map((r) => <option key={r.report_id} value={r.report_id}>{r.content && `${r.content.concept.name}, `}{when(r.studied_at)}</option>)}
        </Field>
      )}
      {shown && !shown.content && <Empty mood="thinking" status>{t.writing}</Empty>}
      {shown?.voice_note_available && <VoiceNote key={shown.report_id} id={shown.report_id} />}
      {shown?.content && <ReportView content={shown.content} disclaimer={shown.disclaimer} when={when(shown.studied_at)} change={changeSince(list, shown)} />}
    </Page>
  );
}

/** Bơ kể lại buổi học trong khoảng một phút (§11.9). Tiếng dựng lại mỗi lần bấm, không lưu ở đâu. */
function VoiceNote({ id }: { id: string }) {
  const { mutate, data: src, error, isPending } = useMutation({
    mutationFn: async () => URL.createObjectURL(await (await request(`/reports/${id}/voice-note`, { method: "POST", body: "{}" })).blob()),
  });
  useEffect(() => () => { if (src) URL.revokeObjectURL(src); }, [src]);
  return (
    <div className="flex flex-col gap-2">
      {src ? (
        <audio controls autoPlay src={src} aria-label={t.listen} className="w-full" />
      ) : (
        <Button tone="paper" icon="sound" isDisabled={isPending} onPress={() => mutate()}>{isPending ? t.listenSoon : t.listen}</Button>
      )}
      <Problem error={error} />
    </div>
  );
}
