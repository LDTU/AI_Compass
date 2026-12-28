import type { Metadata } from "next";
import { Suspense } from "react";
import { site } from "@/copy/site";
import { Queries } from "@/components/Queries";
import { Door } from "@/components/parent/Door";

export const metadata: Metadata = { title: site.pages.register };

export default function Page() {
  return (
    <Queries>
      <Suspense>
        <Door mode="register" />
      </Suspense>
    </Queries>
  );
}
