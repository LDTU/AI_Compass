import type { Metadata } from "next";
import { site } from "@/copy/site";
import { CornerScreen } from "@/components/corner/CornerScreen";
import { Queries } from "@/components/Queries";

export const metadata: Metadata = { title: site.pages.corner };

export default function Page() {
  return (
    <Queries>
      <CornerScreen />
    </Queries>
  );
}
