"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import * as z from "zod/mini";
import { get, post } from "@/lib/api";
import { schoolClass } from "@/lib/schemas";
import { useRole } from "@/lib/use-auth";
import { Button } from "../ui/ui";
import { Card, Field, Page, Problem } from "./ui";

export function Teacher() {
  const me = useRole("teacher");
  const client = useQueryClient();
  const [name, setName] = useState("");
  const [failure, setFailure] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const { data, error } = useQuery({ queryKey: ["classes"], queryFn: () => get(z.object({ classes: z.array(schoolClass) }), "/classes"), enabled: !!me });
  if (!me) return null;
  return (
    <Page title="Lớp của bạn" signOut>
      <Problem error={error ?? failure} />
      {data?.classes.length === 0 && <p>Bạn chưa có lớp nào. Tạo lớp để lấy mã gửi phụ huynh.</p>}
      {data?.classes.map((c) => (
        <Card key={c.class_id} className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="text-2xl">{c.name}</h2>
            <p>{c.student_count} học sinh</p>
          </div>
          <p>Mã lớp <strong className="ml-1 font-display text-3xl tracking-wider">{c.invite_code}</strong></p>
        </Card>
      ))}
      <Card>
        <form className="flex flex-col gap-4" onSubmit={(e) => {
          e.preventDefault();
          setFailure(null);
          setBusy(true);
          post(schoolClass, "/classes", { name: name.trim() })
            .then(() => { setName(""); return client.invalidateQueries({ queryKey: ["classes"] }); })
            .catch(setFailure)
            .finally(() => setBusy(false));
        }}>
          <Field id="class-name" label="Thêm lớp" hint="Ví dụ “4A3”." value={name} maxLength={80} onChange={(e) => setName(e.target.value)} />
          <Button type="submit" isDisabled={busy || !name.trim()}>Tạo lớp</Button>
        </form>
      </Card>
      <p>Gửi mã lớp cho phụ huynh. Bảng tiến độ chỉ gồm học sinh có phụ huynh và chính em đồng ý chia sẻ với bạn. Trong giai đoạn thử nghiệm, đội Học Trò AI xuất bảng và gửi cho bạn dưới dạng tệp có mật khẩu.</p>
    </Page>
  );
}
