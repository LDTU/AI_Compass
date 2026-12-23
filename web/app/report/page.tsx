import type { Metadata } from "next";
import { site } from "@/copy/site";
import { Queries } from "@/components/Queries";
import { ReportPage } from "@/components/parent/ReportPage";

export const metadata: Metadata = { title: site.pages.report };

export default function Page() {
  return (
    <Queries>
      <ReportPage />
    </Queries>
  );
}
