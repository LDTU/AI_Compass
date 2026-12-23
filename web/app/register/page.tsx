import type { Metadata } from "next";
import { Suspense } from "react";
import { AuthForm } from "@/components/parent/AuthForm";

export const metadata: Metadata = { title: "Tạo tài khoản" };

export default function Page() {
  return (
    <Suspense>
      <AuthForm mode="register" />
    </Suspense>
  );
}
