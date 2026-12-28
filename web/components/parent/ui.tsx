"use client";

import Link from "next/link";
import type { ComponentProps, ReactNode } from "react";
import { adult } from "@/copy/parent";
import { shared } from "@/copy/shared";
import { ApiError } from "@/lib/api";
import { setAuth } from "@/lib/auth";
import { Bo, type Mood } from "../bo/Bo";
import { Icon, type IconName } from "../ui/Icon";
import { cx, HOVER, Notice } from "../ui/ui";

/** Khung chung phía người lớn: chữ 17 px. `bo`: Bơ đứng ở đầu trang và nói `says`; không đặt Bơ giữa phần cần đọc.
 * Điện thoại: thanh trên dính lại khi cuộn, lối về luôn trong tầm tay. */
export function Page({ title, back, signOut, bo, says, children }: { title: string; back?: { href: string; label: string }; signOut?: boolean; bo?: Mood; says?: string; children: ReactNode }) {
  return (
    <main className="mx-auto flex min-h-dvh max-w-2xl flex-col gap-5 px-4 pb-6 md:gap-6 md:pt-6">
      <nav className="sticky top-0 z-10 -mx-4 flex min-h-touch items-center justify-between border-b-2 border-line bg-bg px-4 pt-[env(safe-area-inset-top)] font-semibold md:static md:mx-0 md:border-0 md:px-0">
        <Link href={back?.href ?? "/"} className={cx("flex items-center gap-1 py-3", back ? "-ml-1.5" : "font-display text-xl font-bold")}>{back && <Icon name="back" />}{back?.label ?? shared.brand}</Link>
        {signOut && (
          <button type="button" className="min-h-touch underline underline-offset-4" onClick={() => setAuth(null)}>
            {adult.signOut}
          </button>
        )}
      </nav>
      {bo ? (
        <header className="paper-grid -mx-4 -mt-5 flex items-end gap-1 overflow-hidden border-b-[3px] border-ink px-4 pt-5 md:mx-0 md:mt-0 md:rounded-card md:border-[3px]">
          <Bo mood={bo} className="-mb-3 h-32 shrink-0" />
          <div className="mb-7 rounded-bubble rounded-bl-tail bg-bo-100 px-5 py-3">
            <h1 className="text-2xl sm:text-3xl">{title}</h1>
            {says && <p>{says}</p>}
          </div>
        </header>
      ) : <h1 className="text-3xl">{title}</h1>}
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

/** Ô lớn có hình, đứng cặp trong lưới hai cột. */
export function TileLink({ href, icon, children }: { href: string; icon: IconName; children: ReactNode }) {
  return (
    <Link href={href} className={cx("flex min-h-24 flex-col items-center justify-center gap-1.5 rounded-panel border-2 border-line-strong bg-paper px-2 py-3 text-center font-display text-lg font-bold leading-tight text-balance shadow-press active:translate-y-1 active:shadow-none", HOVER)}>
      <Icon name={icon} className="size-7 text-bo-600" />
      {children}
    </Link>
  );
}

/** Nút chính của trang dài: trên điện thoại dính ở đáy, vừa tầm ngón cái. */
export const Dock = ({ children }: { children: ReactNode }) => (
  <div className="sticky bottom-0 z-10 -mx-4 mt-auto -mb-6 flex flex-col gap-3 border-t-2 border-line bg-bg px-4 pt-3 pb-[max(1rem,env(safe-area-inset-bottom))] md:static md:m-0 md:border-0 md:p-0">{children}</div>
);

/** Chưa có gì để xem: Bơ nói rõ khi nào sẽ có. */
export const Empty = ({ mood, status, children }: { mood: Mood; status?: boolean; children: ReactNode }) => (
  <div role={status ? "status" : undefined} className="flex flex-col items-center gap-4 py-6 text-center">
    <Bo mood={mood} className="h-44" />
    <p className="max-w-sm text-lg text-balance">{children}</p>
  </div>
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
