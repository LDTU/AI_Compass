"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, useSyncExternalStore } from "react";
import { onAuthChange } from "@/lib/auth";
import { forget, getHome } from "@/lib/device";
import { startOf } from "@/lib/home";
import { AuthForm } from "./AuthForm";
import { Profiles } from "./Profiles";

const look = () => startOf() ?? (getHome()?.token ? "profiles" : "form");

/** Lối vào: đang đăng nhập thì đi thẳng, máy nhớ gia đình thì chọn người, còn lại là mẫu đăng nhập. */
export function Door({ mode }: { mode: "login" | "register" }) {
  const router = useRouter();
  const [other, setOther] = useState(false);
  const view = useSyncExternalStore(onAuthChange, look, () => null);
  const inside = view?.startsWith("/") ? view : null;
  useEffect(() => {
    if (inside) router.replace(inside);
  }, [inside, router]);
  if (!view || inside) return null;
  if (mode === "login" && view === "profiles" && !other) return <Profiles onOther={(expired) => { if (expired) forget(); setOther(true); }} />;
  return <AuthForm mode={mode} />;
}
