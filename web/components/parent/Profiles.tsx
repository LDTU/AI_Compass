"use client";

import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { adult } from "@/copy/parent";
import { ApiError } from "@/lib/api";
import { enterAs, listProfiles, unlock, type Profile } from "@/lib/home";
import { Button, cx, HOVER, Sheet } from "../ui/ui";
import { Field, goTo, Page, Problem } from "./ui";

const t = adult.profiles;

export const Avatar = ({ name }: { name: string }) => (
  <span aria-hidden className="grid size-14 shrink-0 place-items-center rounded-full border-[3px] border-seed-800 bg-seed-600 font-display text-2xl font-bold text-white">{[...name.trim()][0]?.toUpperCase()}</span>
);

/** Mở hồ sơ bé; có mã PIN thì hỏi trước. `sheet` phải được đặt trong trang. */
export function useKidDoor(kid: Pick<Profile, "student_id" | "nickname" | "has_pin">, onIn?: () => void) {
  const [asking, setAsking] = useState(false);
  const [pin, setPin] = useState("");
  const [pinProblem, setPinProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<unknown>(null);

  async function enter(withPin?: string) {
    setFailure(null);
    setBusy(true);
    try {
      await enterAs(kid.student_id, withPin);
      onIn?.();
    } catch (error) {
      setBusy(false);
      setFailure(error);
    }
  }
  const sheet: ReactNode = (
    <Sheet title={t.pinOf(kid.nickname)} open={asking} onClose={() => setAsking(false)}>
      <form className="flex flex-col gap-4" noValidate onSubmit={(e) => { e.preventDefault(); if (pin.length === 4) return void enter(pin); setPinProblem(adult.child.badPin); goTo("pin"); }}>
        <Field id="pin" label={t.pinLabel} error={pinProblem} inputMode="numeric" autoComplete="off" maxLength={4} value={pin} onChange={(e) => { setPin(e.target.value.replace(/\D/g, "")); setPinProblem(""); }} />
        <Problem error={failure} />
        <Button type="submit" isBusy={busy}>{t.enter}</Button>
      </form>
    </Sheet>
  );
  return { open: () => (kid.has_pin ? setAsking(true) : void enter()), busy, problem: !asking && <Problem error={failure} />, sheet };
}

/** Máy đã nhớ gia đình: bé chạm tên mình, bố mẹ gõ mật khẩu. `onOther`: sang mẫu đăng nhập thường. */
export function Profiles({ onOther }: { onOther: (expired: boolean) => void }) {
  const [asking, setAsking] = useState(false);
  const { data: kids, error, refetch } = useQuery({
    queryKey: ["profiles"],
    queryFn: () => listProfiles().catch((e) => {
      if (e instanceof ApiError && e.code === "UNAUTHENTICATED") onOther(true); // thẻ hết hạn, hoặc tài khoản đã xóa
      throw e;
    }),
  });
  return (
    <Page title={t.title} bo="talking" says={kids?.some((k) => k.ready) ? t.lead : undefined}>
      <Problem error={error} />
      {error && <Button tone="paper" onPress={() => void refetch()}>{t.retry}</Button>}
      <ul className="flex flex-col gap-4">
        {kids?.map((k) => <li key={k.student_id}><KidRow kid={k} onParent={() => setAsking(true)} /></li>)}
      </ul>
      {(kids || error) && <Button tone="paper" icon="lock" onPress={() => setAsking(true)}>{t.parent}</Button>}
      <Button tone="quiet" size="sm" className="self-center" onPress={() => onOther(false)}>{t.other}</Button>
      <Sheet title={t.parent} open={asking} onClose={() => setAsking(false)}><Unlock /></Sheet>
    </Page>
  );
}

function KidRow({ kid, onParent }: { kid: Profile; onParent: () => void }) {
  const door = useKidDoor(kid);
  return (
    <div className="flex flex-col gap-3">
      <button
        type="button"
        aria-disabled={door.busy || undefined}
        onClick={() => { if (!door.busy) (kid.ready ? door.open : onParent)(); }}
        className={cx("flex w-full items-center gap-4 rounded-card border-[3px] border-ink bg-white p-4 text-left shadow-press active:translate-y-1 active:shadow-none", HOVER)}
      >
        <Avatar name={kid.nickname} />
        <span className="min-w-0">
          <span className="block font-display text-2xl font-bold break-words">{kid.nickname}</span>
          <span className="block text-lg">{kid.ready ? t.enter : t.notReady}</span>
        </span>
      </button>
      {door.problem}
      {door.sheet}
    </div>
  );
}

function Unlock() {
  const [password, setPassword] = useState("");
  const [todo, setTodo] = useState("");
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<unknown>(null);
  return (
    <form
      noValidate
      className="flex flex-col gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (!password) {
          setTodo(t.needPassword);
          return goTo("unlock");
        }
        setBusy(true);
        setFailure(null);
        unlock(password).catch((error) => { setFailure(error); setBusy(false); });
      }}
    >
      <Field id="unlock" type="password" label={adult.auth.password} hint={t.parentHint} error={todo} autoComplete="current-password" value={password} onChange={(e) => { setPassword(e.target.value); setTodo(""); }} />
      <Problem error={failure} />
      <Button type="submit" isBusy={busy}>{adult.auth.login}</Button>
    </form>
  );
}
