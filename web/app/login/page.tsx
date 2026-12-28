import type { Metadata } from "next";
import { Suspense } from "react";
import { site } from "@/copy/site";
import { Queries } from "@/components/Queries";
import { Door } from "@/components/parent/Door";

export const metadata: Metadata = { title: site.pages.login };

export default function Page() {
  return (
    <Queries>
      <Suspense>
        <Door mode="login" />
      </Suspense>
    </Queries>
  );
}
