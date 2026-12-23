import type { Metadata } from "next";
import { Suspense } from "react";
import { Consent } from "@/components/parent/Consent";

export const metadata: Metadata = { title: "Đồng ý sử dụng" };

export default function Page() {
  return (
    <Suspense>
      <Consent />
    </Suspense>
  );
}
