import type { Metadata } from "next";
import { site } from "@/copy/site";
import { Queries } from "@/components/Queries";
import { Teacher } from "@/components/parent/Teacher";

export const metadata: Metadata = { title: site.pages.teacher };

export default function Page() {
  return (
    <Queries>
      <Teacher />
    </Queries>
  );
}
