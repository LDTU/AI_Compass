"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { pick } from "@/copy/pick";
import { vi } from "@/copy/vi";
import { ApiError, DEMO, get } from "@/lib/api";
import { unlockAudio } from "@/lib/audio";
import { setAuth } from "@/lib/auth";
import { openSession, resetLearn, whyNot, type OpenOptions } from "@/lib/learn-store";
import { rememberOpen } from "@/lib/open-options";
import { topics as topicsSchema, truthCard, type TruthCardData } from "@/lib/schemas";
import { useRole } from "@/lib/use-auth";
import { Bo } from "../bo/Bo";
import { Icon } from "../ui/Icon";
import { Button, Notice, Sheet } from "../ui/ui";
import { StaticBar } from "./FractionBar";
import { NoteBadge } from "./Notebook";
import { CardPage } from "./TruthCard";

const t = pick;
/** Hình nhỏ gợi nội dung từng bài: đọc là hiểu ngay bài nói về gì. */
const PICTURE: Record<string, [number, number][]> = {
  "khai-niem-phan-so": [[3, 4]],
  "so-sanh-phan-so": [[1, 2], [1, 3]],
  "phan-so-bang-nhau-rut-gon": [[1, 2], [2, 4]],
  "quy-dong-mau-so": [[2, 3], [4, 6]],
  "phep-cong-phan-so": [[2, 5], [3, 5]],
  "phep-tru-phan-so": [[5, 6], [3, 6]],
};

const DOOR = "flex items-center gap-4 rounded-card border-[3px] border-ink p-4 shadow-press active:translate-y-1 active:shadow-none";

export function PickScreen() {
  const auth = useRole("student");
  const router = useRouter();
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const [conflict, setConflict] = useState<{ wanted: OpenOptions; code: string; name: string; cards: TruthCardData[] } | null>(null);
  const [seen, setSeen] = useState(-1); // đang xem thẻ thứ mấy của bài cũ; -1 là còn ở hộp thoại
  const { data, isError, refetch } = useQuery({ queryKey: ["topics", auth?.profile.user_id], queryFn: () => get(topicsSchema, "/topics"), enabled: !!auth, staleTime: 0 });
  if (!auth) return null;
  const voice = auth.consents_active?.includes("voice_stt") ?? false;

  async function open(options: OpenOptions) {
    unlockAudio(); // đang ở trong cú chạm của bé
    setBusy(true);
    setProblem("");
    resetLearn();
    try {
      await openSession(options);
      rememberOpen({ ...options, replace_paused: undefined });
      router.push("/learn/");
    } catch (error) {
      setBusy(false);
      if (error instanceof ApiError && ["PAUSED_CONFLICT", "SESSION_OPEN_OTHER_CONCEPT"].includes(error.code)) {
        setConflict({ wanted: options, code: String(error.details.concept_code), name: String(error.details.concept_name), cards: [error.details.truth_card, ...((error.details.more_cards as unknown[] | undefined) ?? [])].flatMap((c) => truthCard.safeParse(c).data ?? []) });
      } else setProblem(whyNot(error));
    }
  }
  function startOver() {
    if (conflict) void open({ ...conflict.wanted, replace_paused: true });
    setConflict(null);
    setSeen(-1);
  }
  const input_mode = voice ? "voice_ptt" : "text";
  const library = data?.topics.filter((x) => !x.from_teacher) ?? [];
  const mine = data?.topics.filter((x) => x.from_teacher).flatMap((x) => x.concepts) ?? [];
  const level = data?.bo_level ?? 1;
  const all = data?.topics.flatMap((x) => x.concepts) ?? [];
  const given = (c: { code: string }) => !!data?.assigned.includes(c.code);
  const assigned = all.filter(given);
  const others = (list: typeof all) => list.filter((c) => !given(c));
  const draft = library.some((x) => x.is_draft) && <Notice>{t.draft}</Notice>; // chỉ nói về thư viện chung: bài giáo viên soạn thì đã duyệt rồi
  const groups = [
    { title: t.assigned, lessons: assigned, note: null },
    { title: t.fromTeacher, lessons: others(mine), note: null },
    ...library.map((x, i) => ({ note: i === 0 && mine.length > 0 && draft, title: library.length > 1 ? x.name : assigned.length || mine.length ? t.others : "", lessons: others(x.concepts) })),
  ];

  // Bài cũ dừng lúc Bơ còn nói sai: bỏ bài đó thì vẫn phải thấy điều đúng trước
  const card = conflict?.cards[seen];
  if (conflict && card) return <CardPage key={seen} card={card} onAck={() => (seen + 1 < conflict.cards.length ? setSeen(seen + 1) : startOver())} />;
  return (
    <main className="paper-grid min-h-dvh px-4 py-6 text-kid">
      <div className="mx-auto flex max-w-3xl flex-col gap-6">
        <header className="flex items-end gap-4">
          <Bo mood="talking" wears={auth.profile.wears} className="h-32 shrink-0 sm:h-44" />
          <div className="mb-3 rounded-bubble rounded-bl-tail bg-bo-100 px-5 py-3">
            <p className="font-semibold">{t.hello(auth.profile.nickname)}</p>
            <h1 className="text-2xl sm:text-3xl">{t.title}</h1>
          </div>
        </header>
        <nav className="grid gap-4 sm:grid-cols-2">
          <Link href="/chat/" onClick={unlockAudio} className={`${DOOR} bg-bo-600 text-white`}>
            <Icon name="phone" className="size-9" />
            <span><strong className="block font-display text-2xl leading-tight">{t.chat}</strong>{t.chatBody}</span>
          </Link>
          <Link href="/corner/" className={`${DOOR} bg-white`}>
            <Icon name="star" className="size-9 text-seed-600" />
            <span><strong className="block font-display text-2xl leading-tight">{t.corner}</strong>{vi.exam.level(level, vi.exam.levels[level - 1] ?? vi.exam.levels.at(-1)!)}</span>
          </Link>
        </nav>
        {!mine.length && draft}
        {(problem || isError) && (
          <Notice tone="warn">
            {problem || vi.problem.offline} {isError && <Button tone="quiet" onPress={() => void refetch()}>{vi.problem.retry}</Button>}
          </Notice>
        )}
        {!data && !isError && <p role="status" className="text-ink-soft">{t.loading}</p>}
        {data && !all.length && <Notice>{t.empty}</Notice>}
        {groups.map(({ title, lessons, note }) => lessons.length > 0 && (
          <section key={title} className="flex flex-col gap-3">
            {title && <h2 className="text-2xl">{title}</h2>}
            {note}
            <ul className="flex flex-col gap-4">
              {lessons.map((c) => (
                <li key={c.code}>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void open({ concept_code: c.code, input_mode })}
                    className="grid w-full grid-cols-[5.5rem_1fr] items-center gap-x-4 gap-y-2 rounded-card border-[3px] border-ink bg-white p-4 text-left shadow-press active:translate-y-1 active:shadow-none disabled:opacity-60 hover:not-disabled:brightness-95 sm:grid-cols-[9rem_1fr_auto]"
                  >
                    <span className="row-span-2 flex flex-col gap-2 sm:row-span-1">
                      {PICTURE[c.code]?.map(([n, d]) => <StaticBar key={`${n}/${d}`} n={n} d={d} tone="bg-bo-600" />) ?? <Icon name="notebook" className="size-14 self-center text-bo-600" />}
                    </span>
                    <span className="font-display text-2xl font-bold leading-tight">
                      {c.name}
                      {c.passed && <span className="mt-1 flex items-center gap-1.5 font-body text-kid text-seed-800"><Icon name="star" className="size-5" /> {vi.exam.sticker}</span>}
                    </span>
                    {c.practice_level && <span className="col-start-2 sm:col-start-3"><NoteBadge display={c.practice_level} /></span>}
                  </button>
                </li>
              ))}
            </ul>
          </section>
        ))}
        {DEMO && !!library.length && <Button tone="paper" icon="search" isDisabled={busy} onPress={() => void open({ concept_code: "phep-cong-phan-so", input_mode, demo: true, demo_from: "teaching" })}>{t.demo}</Button>}
        <Button tone="quiet" className="self-center" onPress={() => setAuth(null)}>{t.leave}</Button>
      </div>
      <Sheet open={!!conflict} title={conflict ? t.paused(conflict.name) : ""} onClose={() => setConflict(null)}>
        <p className="text-kid">{t.pausedBody}</p>
        <Button onPress={() => { setConflict(null); if (conflict) void open({ concept_code: conflict.code, input_mode }); }}>{t.continue}</Button>
        <Button tone="paper" onPress={() => (conflict?.cards.length ? setSeen(0) : startOver())}>{t.replace}</Button>
      </Sheet>
    </main>
  );
}
