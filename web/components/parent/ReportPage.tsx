"use client";

import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import * as z from "zod/mini";
import { adult } from "@/copy/parent";
import { get } from "@/lib/api";
import { changeSince } from "@/lib/report";
import { report as reportSchema } from "@/lib/schemas";
import { useRole } from "@/lib/use-auth";
import { ReportView } from "./ReportView";
import { Field, Page, Problem, shortDay, toFamily } from "./ui";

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
      {data && !shown && <p>{t.empty}</p>}
      {list.length > 1 && (
        <Field id="which" label={t.which} value={shown?.report_id} onChange={(e) => setChosen((e.target as unknown as HTMLSelectElement).value)}>
          {list.map((r) => <option key={r.report_id} value={r.report_id}>{r.content && `${r.content.concept.name}, `}{when(r.studied_at)}</option>)}
        </Field>
      )}
      {shown && !shown.content && <p role="status">{t.writing}</p>}
      {shown?.content && <ReportView content={shown.content} disclaimer={shown.disclaimer} when={when(shown.studied_at)} change={changeSince(list, shown)} />}
    </Page>
  );
}
