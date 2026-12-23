import type { Metadata } from "next";
import { Queries } from "@/components/Queries";
import { ReportPage } from "@/components/parent/ReportPage";

export const metadata: Metadata = { title: "Báo cáo" };

export default function Page() {
  return (
    <Queries>
      <ReportPage />
    </Queries>
  );
}
