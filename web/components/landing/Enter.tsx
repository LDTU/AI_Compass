"use client";

import Link from "next/link";
import { useSyncExternalStore } from "react";
import { landing as t } from "@/copy/site";
import { getHome } from "@/lib/device";
import { ButtonLink } from "../ui/ui";

const never = () => () => {};
/** Máy đang nhớ ai đó thì trang đầu mời vào tiếp, không mời tạo tài khoản lần nữa. */
const useKnown = () => useSyncExternalStore(never, () => !!getHome(), () => false);

export const EnterLink = () => <Link href="/login/" className="py-3 font-bold underline underline-offset-4">{useKnown() ? t.back : t.login}</Link>;

export function EnterButton() {
  const known = useKnown();
  return <ButtonLink href={known ? "/login/" : "/register/"}>{known ? t.back : t.signUp}</ButtonLink>;
}
