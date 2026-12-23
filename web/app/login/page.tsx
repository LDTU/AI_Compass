import type { Metadata } from "next";
import { Suspense } from "react";
import { AuthForm } from "@/components/parent/AuthForm";

export const metadata: Metadata = { title: "Đăng nhập" };

export default function Page() {
  return (
    <Suspense>
      <AuthForm mode="login" />
    </Suspense>
  );
}
