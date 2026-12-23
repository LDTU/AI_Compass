import type { Metadata } from "next";
import { Queries } from "@/components/Queries";
import { DataPage } from "@/components/parent/DataPage";

export const metadata: Metadata = { title: "Dữ liệu của con" };

export default function Page() {
  return (
    <Queries>
      <DataPage />
    </Queries>
  );
}
