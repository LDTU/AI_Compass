import Link from "next/link";
import { CatchBo } from "@/components/landing/CatchBo";
import { RememberLesson } from "@/components/landing/RememberLesson";
import { SampleReport } from "@/components/landing/SampleReport";
import { ButtonLink, Frac } from "@/components/ui/ui";
import { shared } from "@/copy/shared";
import { landing as t } from "@/copy/site";

export default function Home() {
  return (
    <main>
      <RememberLesson />
      <header className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
        <span className="font-display text-2xl font-bold">{shared.brand}</span>
        <Link href="/login/" className="py-3 font-bold underline underline-offset-4">{t.login}</Link>
      </header>

      <section className="mx-auto grid max-w-6xl gap-8 px-4 pt-4 pb-14 lg:grid-cols-2 lg:items-start lg:gap-12 lg:pt-10">
        <div className="flex flex-col items-start gap-5 lg:pt-24">
          <h1 className="text-4xl leading-[1.12] sm:text-5xl">{t.headline.map((line) => <span key={line} className="block text-balance">{line}</span>)}</h1>
          <p className="max-w-prose text-xl leading-relaxed">{t.lead}</p>
          <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
            <ButtonLink href="/register/">{t.signUp}</ButtonLink>
            <SampleReport />
          </div>
        </div>
        <CatchBo />
      </section>

      <section className="border-y-[3px] border-ink bg-paper">
        <div className="mx-auto max-w-6xl px-4 py-14">
          <h2 className="text-3xl sm:text-4xl">{t.stepsTitle}</h2>
          <ol className="mt-8 grid overflow-hidden rounded-card border-[3px] border-ink md:grid-cols-5">
            {t.steps.map(([name, body], i) => (
              <li key={name} className="flex gap-4 border-ink bg-white p-5 max-md:not-first:border-t-[3px] md:flex-col md:gap-3 md:not-first:border-l-[3px]">
                <span className="text-3xl text-bo-600"><Frac n={i + 1} d={5} /></span>
                <div>
                  <h3 className="text-2xl">{name}</h3>
                  <p className="mt-1">{body}</p>
                </div>
              </li>
            ))}
          </ol>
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
    </main>
  );
}
