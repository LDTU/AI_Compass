import type { Metadata } from "next";
import { site } from "@/copy/site";
import { Queries } from "@/components/Queries";
import { TeachersPage } from "@/components/admin/PeoplePage";

export const metadata: Metadata = { title: site.pages.adminTeachers };

export default function Page() {
  return (
    <Queries>
      <TeachersPage />
    </Queries>
  );
}
