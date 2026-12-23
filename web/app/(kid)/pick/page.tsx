import type { Metadata } from "next";
import { Queries } from "@/components/Queries";
import { PickScreen } from "@/components/learn/PickScreen";

export const metadata: Metadata = { title: "Chọn bài" };

export default function Page() {
  return (
    <Queries>
      <PickScreen />
    </Queries>
  );
}
