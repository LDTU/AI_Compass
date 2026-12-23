import type { Metadata } from "next";
import { Suspense } from "react";
import { Family } from "@/components/parent/Family";

export const metadata: Metadata = { title: "Gia đình" };

export default function Page() {
  return (
    <Suspense>
      <Family />
    </Suspense>
  );
}
