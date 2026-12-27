"use client";

import Link from "next/link";
import type { ComponentProps, ReactNode } from "react";
import { adult } from "@/copy/parent";
import { shared } from "@/copy/shared";
import { ApiError } from "@/lib/api";
import { setAuth } from "@/lib/auth";
import { cx, Notice } from "../ui/ui";

/** Khung chung phía người lớn: chữ 17 px, không nhân vật chen ngang việc đọc. */
export function Page({ title, back, signOut, children }: { title: string; back?: { href: string; label: string }; signOut?: boolean; children: ReactNode }) {
  return (
    <main className="mx-auto flex min-h-dvh max-w-2xl flex-col gap-6 px-4 py-6">
      <nav className="flex min-h-touch items-center justify-between font-semibold">
        <Link href={back?.href ?? "/"} className="py-3 underline underline-offset-4">{back?.label ?? shared.brand}</Link>
        {signOut && (
          <button type="button" className="min-h-touch underline underline-offset-4" onClick={() => setAuth(null)}>
            {adult.signOut}
          </button>
        )}
      </nav>
      <h1 className="text-3xl">{title}</h1>
      {children}
    </main>
  );
}

export function Field({ label, hint, error, id, children, ...input }: ComponentProps<"input"> & { label: string; hint?: string; error?: string; id: string; children?: ReactNode }) {
  const described = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(" ") || undefined;
  const look = cx("min-h-touch w-full rounded-field border-2 bg-white px-3", error ? "border-fix-700" : "border-line-strong");
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="font-bold">{label}</label>
      {hint && <p id={`${id}-hint`} className="text-ink-soft">{hint}</p>}
      {children ? (
        <select id={id} className={look} aria-describedby={described} {...(input as ComponentProps<"select">)}>{children}</select>
      ) : (
        <input id={id} className={look} aria-invalid={!!error} aria-describedby={described} {...input} />
      )}
      {error && <p id={`${id}-error`} className="font-semibold text-fix-700">{error}</p>}
    </div>
  );
}

export const Card = ({ children, className, chosen }: { children: ReactNode; className?: string; chosen?: boolean }) => (
  <section className={cx("rounded-panel border-2 bg-white p-5", chosen ? "border-bo-600" : "border-line", className)}>{children}</section>
);

export const toFamily = { href: "/family/", label: adult.toFamily };

/** Đưa con trỏ tới ô cần sửa. */
export const goTo = (id: string) => document.getElementById(id)?.focus();

export const day = (iso: string) => new Date(iso).toLocaleDateString("vi-VN");
export const shortDay = (iso: string) => new Date(iso).toLocaleDateString("vi-VN", { day: "numeric", month: "numeric" });

export function Problem({ error }: { error: unknown }) {
  if (!error) return null;
  return <Notice tone="warn">{error instanceof ApiError ? error.message : shared.oops}</Notice>;
}
