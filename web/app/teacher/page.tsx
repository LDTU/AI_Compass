import type { Metadata } from "next";
import { Queries } from "@/components/Queries";
import { Teacher } from "@/components/parent/Teacher";

export const metadata: Metadata = { title: "Lớp học" };

export default function Page() {
  return (
    <Queries>
      <Teacher />
    </Queries>
  );
}
