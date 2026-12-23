import type { Metadata } from "next";
import { site } from "@/copy/site";
import { DoneScreen } from "@/components/learn/DoneScreen";

export const metadata: Metadata = { title: site.pages.done };

export default function Page() {
  return <DoneScreen />;
}
