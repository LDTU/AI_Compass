"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { Fragment, type ComponentProps, type ReactNode } from "react";
import { shared } from "@/copy/shared";
import { Icon, type IconName } from "./Icon";

type ButtonProps = Pick<ComponentProps<"button">, "type" | "aria-label"> & { onPress?: () => void; isDisabled?: boolean; className?: string };

/** Máy có chuột mới thấy: nền sẫm đi một chút. */
export const HOVER = "hover:not-disabled:brightness-95";

/** React Aria chỉ cần cho hộp thoại (bẫy focus, Esc, nền trơ) nên tải riêng, giữ JS của /learn trong ngân sách. */
export const Sheet = dynamic(() => import("./Sheet").then((m) => m.Sheet), { ssr: false });

export const cx = (...parts: (string | false | null | undefined)[]) => parts.filter(Boolean).join(" ");

const TONE = {
  bo: "bg-bo-600 text-white shadow-press",
  detective: "bg-detective-600 text-white shadow-press",
  truth: "bg-truth-600 text-white shadow-press",
  paper: "bg-paper text-ink border-2 border-line-strong shadow-press",
  quiet: "text-ink-soft underline decoration-2 underline-offset-4",
} as const;
type Tone = keyof typeof TONE;

const SIZE = {
  md: "min-h-14 px-6 py-2 text-xl",
  sm: "min-h-touch px-4 text-lg",
  pair: "min-h-14 px-2 py-2 text-lg sm:text-xl", // hai nút đứng cạnh nhau trên máy 360 px
  icon: "size-14",
  text: "min-h-touch px-3 text-kid", // nút chữ
  flush: "min-h-touch text-kid", // nút chữ thẳng mép với đoạn văn
} as const;
type Size = keyof typeof SIZE;
type Look = { tone?: Tone; size?: Size; wide?: boolean };

const shape = ({ tone = "bo", size = tone === "quiet" ? "text" : "md", wide }: Look) =>
  cx(
    "inline-flex items-center justify-center gap-2 rounded-full font-display leading-tight select-none text-center",
    "font-bold transition-transform disabled:opacity-60 aria-disabled:pointer-events-none",
    tone === "quiet" ? "hover:not-disabled:decoration-4" : cx(HOVER, "active:not-disabled:translate-y-1 active:not-disabled:shadow-none"),
    SIZE[size],
    wide && "w-full",
    TONE[tone],
  );

/** `isBusy`: đang gửi. Không dùng `disabled` để con trỏ và trình đọc màn hình không bị rơi khỏi nút. */
export function Button({ tone, size, icon, wide, children, className, onPress, isDisabled, isBusy, type = "button", ...props }: ButtonProps & Look & { icon?: IconName; isBusy?: boolean; children?: ReactNode }) {
  return (
    <button {...props} type={type} disabled={isDisabled} aria-disabled={isBusy || undefined} onClick={(e) => (isBusy ? e.preventDefault() : onPress?.())} className={cx(shape({ tone, size, wide }), className)}>
      {isBusy ? <span aria-hidden className="size-5 shrink-0 animate-spin-slow rounded-full border-[3px] border-current border-t-transparent" /> : icon && <Icon name={icon} />}
      {children}
    </button>
  );
}

export function ButtonLink({ href, tone, size, wide, children }: Look & { href: string; children: ReactNode }) {
  return (
    <Link href={href} className={shape({ tone, size, wide })}>
      {children}
    </Link>
  );
}

/** `news`: chấm ✓ ở góc, có điều mới để xem. Người gọi đổi `label` cho khớp. */
export function IconButton({ name, label, showLabel, news, className, onPress, isDisabled }: ButtonProps & { name: IconName; label: string; showLabel?: boolean; news?: boolean }) {
  return (
    <button type="button" disabled={isDisabled} onClick={onPress} aria-label={label} className={cx("relative inline-flex min-h-touch min-w-touch flex-col items-center justify-center gap-0.5 rounded-panel text-ink disabled:opacity-60 active:bg-line hover:not-disabled:not-active:bg-line/50", className)}>
      <Icon name={name} />
      {news && (
        <span className="absolute top-0.5 right-0.5 grid size-5 animate-rise place-items-center rounded-full bg-done text-white ring-2 ring-bg">
          <Icon name="check" className="size-3.5" />
        </span>
      )}
      {showLabel && <span className="text-kid font-semibold leading-tight">{label}</span>}
    </button>
  );
}

/** Phân số dạng chồng như SGK: tử và mẫu to bằng chữ quanh nó. */
export function Frac({ n, d }: { n: number | string; d: number | string }) {
  return (
    <span className="mx-[0.12em] inline-grid -translate-y-[0.05em] justify-items-center align-middle font-bold leading-none tabular-nums">
      <span className="sr-only">{shared.fraction(n, d)}</span>
      <span aria-hidden className="px-[0.28em] pb-[0.14em]">{n}</span>
      <span aria-hidden className="w-full border-t-[0.11em] border-current px-[0.28em] pt-[0.16em] text-center">{d}</span>
    </span>
  );
}

const FRACTION = /(\d+)\s?\/\s?(\d+)/g;
const CLOSING = /^[.,:;!?…)”]+/;

/**
 * Đổi mọi "a/b" trong câu thành phân số dạng chồng; trong bong bóng thoại giữ "a/b" một dòng (`inline`, §14.6.3).
 * Dấu câu ngay sau phân số đi liền với nó, không bao giờ đứng đầu dòng.
 */
export function MathText({ children, inline }: { children: string; inline?: boolean }) {
  const parts = children.split(FRACTION);
  const out: ReactNode[] = [parts[0]];
  for (let i = 1; i < parts.length; i += 3) {
    const [n, d, after] = [parts[i]!, parts[i + 1]!, parts[i + 2]!];
    const mark = CLOSING.exec(after)?.[0] ?? "";
    out.push(
      <span key={i} className="whitespace-nowrap">
        {inline ? <strong className="tabular-nums">{`${n}/${d}`}</strong> : <Frac n={n} d={d} />}
        {mark}
      </span>,
      after.slice(mark.length),
    );
  }
  return <>{out.map((x, i) => <Fragment key={i}>{x}</Fragment>)}</>;
}

/** Đặt vào `ref` của tiêu đề màn mới (cùng `tabIndex={-1}`): trình đọc màn hình đọc từ đó, bàn phím đi tiếp từ đó. */
export const focusHere = (el: HTMLElement | null) => el?.focus({ preventScroll: true });

/** Các phân số khác nhau xuất hiện trong câu, để vẽ hình minh họa. */
export function fractionsIn(text: string, max = 4): [number, number][] {
  const seen = new Map<string, [number, number]>();
  for (const [, n, d] of text.matchAll(FRACTION)) {
    const pair: [number, number] = [Number(n), Number(d)];
    if (pair[1] >= 1 && pair[1] <= 12 && pair[0] <= pair[1]) seen.set(pair.join("/"), pair);
  }
  return [...seen.values()].slice(0, max);
}

const NOTICE = {
  info: { role: undefined, look: "border-truth-600 bg-truth-50" },
  done: { role: "status", look: "border-done bg-done-bg" },
  warn: { role: "alert", look: "border-fix-700 bg-fuzzy-bg" },
} as const;

export function Notice({ tone = "info", children }: { tone?: keyof typeof NOTICE; children: ReactNode }) {
  const { role, look } = NOTICE[tone];
  return (
    <p role={role} className={cx("rounded-field border-l-4 px-4 py-3 text-ink", look)}>
      {children}
    </p>
  );
}
