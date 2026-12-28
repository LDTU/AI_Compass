import Link from "next/link";
import { CatchBo } from "@/components/landing/CatchBo";
import { EnterButton, EnterLink } from "@/components/landing/Enter";
import { Invited } from "@/components/landing/Invited";
import { SampleReport } from "@/components/landing/SampleReport";
import { Steps } from "@/components/landing/Steps";
import { Bo } from "@/components/bo/Bo";
import { ButtonLink } from "@/components/ui/ui";
import { shared } from "@/copy/shared";
import { landing as t } from "@/copy/site";

const TEACHER = "/register/?role=teacher";

export default function Home() {
  return (
    <main>
      <header className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
        <span className="font-display text-2xl font-bold">{shared.brand}</span>
        <EnterLink />
      </header>

      <section className="mx-auto grid max-w-6xl gap-8 px-4 pt-4 pb-14 lg:grid-cols-2 lg:items-start lg:gap-12 lg:pt-10">
        <div className="flex flex-col items-start gap-5 lg:pt-24">
          <h1 className="text-4xl leading-[1.12] sm:text-5xl">{t.headline.map((line) => <span key={line} className="block text-balance">{line}</span>)}</h1>
          <p className="max-w-prose text-xl leading-relaxed">{t.lead}</p>
          <Invited />
          <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
            <EnterButton />
            <SampleReport />
          </div>
          <Link href={TEACHER} className="py-3 font-bold underline underline-offset-4">{t.signUpTeacher}</Link>
        </div>
        <CatchBo />
      </section>

      <section className="border-y-[3px] border-ink bg-paper">
        <div className="mx-auto max-w-6xl px-4 py-14">
          <h2 className="text-3xl sm:text-4xl">{t.stepsTitle}</h2>
          <Steps />
        </div>
      </section>

      <section className="mx-auto grid max-w-6xl gap-10 px-4 py-14 md:grid-cols-2">
        {t.facts.map((f) => (
          <div key={f.title}>
            <h2 className="text-3xl">{f.title}</h2>
            <p className="mt-3 max-w-prose">
              {f.body}
              {f.more && <> <Link href="/privacy/" className="font-bold underline underline-offset-4">{f.more}</Link></>}
            </p>
            {f.sample && <SampleReport />}
          </div>
        ))}
      </section>

      <section className="border-t-[3px] border-ink bg-paper">
        <div className="mx-auto flex max-w-6xl flex-col items-start gap-5 px-4 py-14 md:flex-row md:items-center md:justify-between md:gap-12">
          <div className="max-w-prose">
            <h2 className="text-3xl">{t.forTeachers.title}</h2>
            <p className="mt-3">{t.forTeachers.body}</p>
          </div>
          <span className="shrink-0"><ButtonLink tone="paper" href={TEACHER}>{t.forTeachers.go}</ButtonLink></span>
        </div>
      </section>

      {/* Đọc tới cuối thì lối vào nằm ngay đây, không phải cuộn ngược lên */}
      <section className="paper-grid overflow-hidden border-t-[3px] border-ink">
        <div className="mx-auto flex max-w-6xl flex-col items-center gap-5 px-4 pt-10 text-center md:flex-row-reverse md:justify-center md:gap-12 md:text-left">
          <div className="flex flex-col items-center gap-4 md:items-start md:pb-10">
            <h2 className="text-3xl sm:text-4xl">{t.last.title}</h2>
            <p className="text-lg">{t.last.body}</p>
            <EnterButton />
          </div>
          <Bo mood="idle" className="-mb-4 h-52 shrink-0" />
        </div>
      </section>
    </main>
  );
}
