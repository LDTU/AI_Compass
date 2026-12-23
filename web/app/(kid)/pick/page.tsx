import type { Metadata } from "next";
import { PickScreen } from "@/components/learn/PickScreen";

export const metadata: Metadata = { title: "Chọn bài" };

export default function Page() {
  return <PickScreen />;
}
