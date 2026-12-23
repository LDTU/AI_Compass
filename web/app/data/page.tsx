import type { Metadata } from "next";
import { Suspense } from "react";
import { DataPage } from "@/components/parent/DataPage";

export const metadata: Metadata = { title: "Dữ liệu của con" };

export default function Page() {
  return (
    <Suspense>
      <DataPage />
    </Suspense>
  );
}
