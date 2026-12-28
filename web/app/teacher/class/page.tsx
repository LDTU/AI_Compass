import type { Metadata } from "next";
import { Suspense } from "react";
import { site } from "@/copy/site";
import { Queries } from "@/components/Queries";
import { ClassPage } from "@/components/teacher/ClassPage";

export const metadata: Metadata = { title: site.pages.schoolClass };

export default function Page() {
  return (
    <Queries>
      <Suspense>
        <ClassPage />
      </Suspense>
    </Queries>
  );
}
