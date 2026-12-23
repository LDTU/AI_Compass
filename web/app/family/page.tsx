import type { Metadata } from "next";
import { Queries } from "@/components/Queries";
import { Family } from "@/components/parent/Family";

export const metadata: Metadata = { title: "Gia đình" };

export default function Page() {
  return (
    <Queries>
      <Family />
    </Queries>
  );
}
