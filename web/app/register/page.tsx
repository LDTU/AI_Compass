import type { Metadata } from "next";
import { site } from "@/copy/site";
import { Suspense } from "react";
import { AuthForm } from "@/components/parent/AuthForm";

export const metadata: Metadata = { title: site.pages.register };

export default function Page() {
  return (
    <Suspense>
      <AuthForm mode="register" />
    </Suspense>
  );
}
