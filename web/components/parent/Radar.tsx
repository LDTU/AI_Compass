import { adult } from "@/copy/parent";
import type { RadarSpot } from "@/lib/schemas";
import { cx, MathText } from "../ui/ui";

const t = adult.radar;

/** Radar chỗ hay nhầm (§11.8.1). Câu trích là lời con, đã che tên và số điện thoại, và chỉ là câu máy tự kiểm được là chưa đúng. */
export function Radar({ spots }: { spots: RadarSpot[] }) {
  return (
    <ul className="flex flex-col gap-4">
      {spots.map((s) => (
        <li key={s.title} className="flex flex-col gap-1 border-l-4 border-truth-600 pl-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="min-w-0 flex-1 basis-48 text-lg">{s.title}</h3>
            <span className={cx("rounded-full px-3 py-1 font-bold", s.learn_together || !s.fixed ? "bg-fuzzy-bg text-fuzzy" : "bg-done-bg text-done")}>
              {s.learn_together ? t.together : s.fixed ? t.fixed : t.still}
            </span>
          </div>
          {s.quote && <p>{s.by_tiles ? t.built : t.said} “<MathText>{s.quote}</MathText>”</p>}
          {s.heard && <p>{t.heard} <MathText>{s.heard}</MathText></p>}
          {s.truth && <p>{t.truth} <MathText>{s.truth}</MathText></p>}
          {s.learn_together && <p className="font-semibold">{t.togetherWhy}</p>}
        </li>
      ))}
    </ul>
  );
}
