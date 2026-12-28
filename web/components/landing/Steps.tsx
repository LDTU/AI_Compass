"use client";

import { useEffect, useRef } from "react";
import { landing as t } from "@/copy/site";
import { Frac } from "../ui/ui";
import { STEP_ART } from "./StepArt";

/** Năm phần của một buổi học. Cuộn tới bước nào thì hình của bước đó diễn một lần rồi đứng yên ở hình cuối. */
export function Steps() {
  const list = useRef<HTMLOListElement>(null);
  useEffect(() => {
    const seen = new IntersectionObserver((entries) => {
      for (const { isIntersecting, target } of entries) {
        if (!isIntersecting) continue;
        target.setAttribute("data-seen", "");
        seen.unobserve(target);
      }
    }, { threshold: 0.6 });
    for (const li of list.current!.children) seen.observe(li);
    return () => seen.disconnect();
  }, []);
  return (
    <ol ref={list} className="mt-8 grid overflow-hidden rounded-card border-[3px] border-ink md:grid-cols-5">
      {t.steps.map(([name, body], i) => {
        const Art = STEP_ART[i]!;
        return (
          <li key={name} className="grid grid-cols-[5.5rem_1fr] items-start gap-4 border-ink bg-white p-4 max-md:not-first:border-t-[3px] md:grid-cols-1 md:content-start md:gap-3 md:p-5 md:not-first:border-l-[3px]">
            <Art />
            <div>
              <h3 className="flex items-center gap-2 text-2xl"><span className="text-lg text-bo-600"><Frac n={i + 1} d={5} /></span> {name}</h3>
              <p className="mt-1">{body}</p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
