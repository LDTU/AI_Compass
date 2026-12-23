import type { Metadata } from "next";
import { site } from "@/copy/site";
import { Queries } from "@/components/Queries";
import { PickScreen } from "@/components/learn/PickScreen";

export const metadata: Metadata = { title: site.pages.pick };

export default function Page() {
  return (
    <Queries>
      <PickScreen />
    </Queries>
  );
}
