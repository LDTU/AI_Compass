import type { Metadata } from "next";
import { Suspense } from "react";
import { Teacher } from "@/components/parent/Teacher";

export const metadata: Metadata = { title: "Lớp học" };

export default function Page() {
  return (
    <Suspense>
      <Teacher />
    </Suspense>
  );
}
