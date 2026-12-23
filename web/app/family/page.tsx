import type { Metadata } from "next";
import { site } from "@/copy/site";
import { Queries } from "@/components/Queries";
import { Family } from "@/components/parent/Family";

export const metadata: Metadata = { title: site.pages.family };

export default function Page() {
  return (
    <Queries>
      <Family />
    </Queries>
  );
}
