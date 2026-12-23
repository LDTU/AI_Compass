import type { Metadata } from "next";
import { site } from "@/copy/site";
import { Queries } from "@/components/Queries";
import { Consent } from "@/components/parent/Consent";

export const metadata: Metadata = { title: site.pages.consent };

export default function Page() {
  return (
    <Queries>
      <Consent />
    </Queries>
  );
}
