import type { Metadata } from "next";
import { site } from "@/copy/site";
import { Queries } from "@/components/Queries";
import { TeacherHome } from "@/components/teacher/TeacherHome";

export const metadata: Metadata = { title: site.pages.teacher };

export default function Page() {
  return (
    <Queries>
      <TeacherHome />
    </Queries>
  );
}
