import type { Metadata } from "next";
import { Suspense } from "react";
import { site } from "@/copy/site";
import { Queries } from "@/components/Queries";
import { LessonsPage } from "@/components/teacher/LessonsPage";

export const metadata: Metadata = { title: site.pages.lessons };

export default function Page() {
  return (
    <Queries>
      <Suspense>
        <LessonsPage />
      </Suspense>
    </Queries>
  );
}
