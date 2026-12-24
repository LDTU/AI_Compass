"use client";

import dynamic from "next/dynamic";
import { useState } from "react";
import { landing } from "@/copy/site";
import { Button, Sheet } from "../ui/ui";

const t = landing.sample;

/** Chỉ tải khi mở: trang đầu phải nhẹ. */
const Content = dynamic(() => Promise.all([import("../parent/ReportView"), import("@/copy/sample-report")]).then(([{ ReportView }, s]) => function Sample() {
  return <ReportView content={s.sampleReport} disclaimer={s.sampleDisclaimer} />;
}), { ssr: false, loading: () => <p role="status">{t.loading}</p> });

export function SampleReport() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button tone="quiet" size="flush" onPress={() => setOpen(true)}>{t.open}</Button>
      <Sheet title={t.title} open={open} onClose={() => setOpen(false)}>
        <p>{t.lead}</p>
        <Content />
        <Button tone="paper" onPress={() => setOpen(false)}>{t.close}</Button>
      </Sheet>
    </>
  );
}
