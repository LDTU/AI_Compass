import type { Metadata } from "next";
import { Queries } from "@/components/Queries";
import { Consent } from "@/components/parent/Consent";

export const metadata: Metadata = { title: "Đồng ý sử dụng" };

export default function Page() {
  return (
    <Queries>
      <Consent />
    </Queries>
  );
}
