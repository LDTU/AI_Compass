import type { Metadata } from "next";
import { LearnScreen } from "@/components/learn/LearnScreen";

export const metadata: Metadata = { title: "Dạy Bơ" };

export default function Page() {
  return <LearnScreen />;
}
