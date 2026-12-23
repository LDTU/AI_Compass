import type { Metadata } from "next";
import { Suspense } from "react";
import { ReportPage } from "@/components/parent/ReportPage";

export const metadata: Metadata = { title: "Báo cáo" };

export default function Page() {
  return (
    <Suspense>
      <ReportPage />
    </Suspense>
  );
}
