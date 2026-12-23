import type { Metadata } from "next";
import { site } from "@/copy/site";
import { Queries } from "@/components/Queries";
import { DataPage } from "@/components/parent/DataPage";

export const metadata: Metadata = { title: site.pages.data };

export default function Page() {
  return (
    <Queries>
      <DataPage />
    </Queries>
  );
}
