import type { Metadata } from "next";
import { DoneScreen } from "@/components/learn/DoneScreen";

export const metadata: Metadata = { title: "Tổng kết" };

export default function Page() {
  return <DoneScreen />;
}
