import Link from "next/link";
import { admin } from "@/copy/admin";
import { cx } from "../ui/ui";

const TABS = [["costs", "/admin/"], ["teachers", "/admin/teachers/"], ["families", "/admin/families/"]] as const;

/** Ba trang của quản trị viên. Là đường dẫn thật để lưu lại, quay lui được. */
export const Tabs = ({ at }: { at: (typeof TABS)[number][0] }) => (
  <nav aria-label={admin.title} className="-mt-2 flex gap-1 border-b-2 border-line sm:gap-3">
    {TABS.map(([id, href]) => (
      <Link key={id} href={href} aria-current={at === id ? "page" : undefined} className={cx("-mb-0.5 flex min-h-touch items-center border-b-4 px-2 text-lg font-bold sm:px-3", at === id ? "border-bo-600 text-bo-800" : "border-transparent text-ink-soft hover:border-line-strong")}>{admin.tabs[id]}</Link>
    ))}
  </nav>
);
