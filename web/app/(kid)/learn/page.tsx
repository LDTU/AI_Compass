import type { Metadata } from "next";
import { site } from "@/copy/site";
import { LearnScreen } from "@/components/learn/LearnScreen";

export const metadata: Metadata = { title: site.pages.learn };

export default function Page() {
  return <LearnScreen />;
}
