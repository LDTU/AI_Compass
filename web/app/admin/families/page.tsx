import type { Metadata } from "next";
import { site } from "@/copy/site";
import { Queries } from "@/components/Queries";
import { FamiliesPage } from "@/components/admin/PeoplePage";

export const metadata: Metadata = { title: site.pages.adminFamilies };

export default function Page() {
  return (
    <Queries>
      <FamiliesPage />
    </Queries>
  );
}
