import type { Metadata } from "next";
import { site } from "@/copy/site";
import { Queries } from "@/components/Queries";
import { AdminPage } from "@/components/admin/AdminPage";

export const metadata: Metadata = { title: site.pages.admin };

export default function Page() {
  return (
    <Queries>
      <AdminPage />
    </Queries>
  );
}
