"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import * as z from "zod/mini";
import { SCOPES } from "@/copy/parent";
import { get, post } from "@/lib/api";
import { consentList, type Scope } from "@/lib/schemas";
import { useRole } from "@/lib/use-auth";
import { Button, ButtonLink, Notice, Sheet } from "../ui/ui";
import { Card, Page, Problem } from "./ui";

const date = (iso: string) => new Date(iso).toLocaleDateString("vi-VN");

export function DataPage() {
  const me = useRole("parent");
  const client = useQueryClient();
  const student = useSearchParams().get("student") ?? "";
  const { data, error } = useQuery({ queryKey: ["consents", student], queryFn: () => get(consentList, `/consents?student_id=${student}`), enabled: !!me && !!student });
  const [confirm, setConfirm] = useState<{ scopes: string[]; deletion: boolean } | null>(null);
  const [failure, setFailure] = useState<unknown>(null);
  if (!me) return null;

  async function revoke() {
    if (!confirm) return;
    setFailure(null);
    try {
      await post(z.unknown(), "/consents", { action: "revoke", student_id: student, scopes: confirm.scopes, request_deletion: confirm.deletion });
      await client.invalidateQueries();
    } catch (e) {
      setFailure(e);
    }
    setConfirm(null);
  }
  const stopsLearning = confirm?.scopes.includes("app_use");
  return (
    <Page title="Dữ liệu của con" back={{ href: "/family/", label: "Về hồ sơ gia đình" }}>
      <Problem error={error ?? failure} />
      {data?.deletion_due_at && <Notice>Đã nhận yêu cầu xóa. Toàn bộ dữ liệu của con sẽ được xóa trước ngày {date(data.deletion_due_at)}.</Notice>}
      {data?.consents.map((c) => (
        <Card key={c.id} className="flex flex-col gap-2">
          <h2 className="text-xl">{SCOPES[c.scope as Scope]?.title ?? c.scope}</h2>
          {c.recipient_name && <p>Người nhận: {c.recipient_name}</p>}
          <p className="text-ink-soft">Bố mẹ đồng ý ngày {date(c.parent_consent_at)}{c.child_assent_at && `, con đồng ý ngày ${date(c.child_assent_at)}`}</p>
          <Button tone="quiet" className="self-start !px-0" onPress={() => setConfirm({ scopes: [c.scope], deletion: false })}>Rút đồng ý</Button>
        </Card>
      ))}
      {data && data.consents.length === 0 && !data.deletion_due_at && <p>Hiện chưa có mục nào được đồng ý.</p>}
      <ButtonLink tone="paper" href={`/consent/?student=${student}`}>Thêm mục đồng ý</ButtonLink>
      {data && !data.deletion_due_at && (
        <Card className="flex flex-col gap-3">
          <h2 className="text-xl">Xóa toàn bộ dữ liệu của con</h2>
          <p>Xóa hồ sơ, các buổi học, Sổ tay Bơ và báo cáo. Không khôi phục được.</p>
          <Button tone="paper" onPress={() => setConfirm({ scopes: ["app_use"], deletion: true })}>Yêu cầu xóa</Button>
        </Card>
      )}
      <Sheet title={confirm?.deletion ? "Xóa toàn bộ dữ liệu?" : "Rút đồng ý?"} open={!!confirm} onClose={() => setConfirm(null)}>
        <p>
          {confirm?.deletion
            ? "Con sẽ không vào học được nữa. Dữ liệu bị xóa hẳn trong thời hạn hiển thị ở trang này."
            : stopsLearning
              ? "Con sẽ không vào học được cho tới khi bố mẹ và con đồng ý lại. Các mục khác cũng được rút theo."
              : "Mục này ngừng hiệu lực ngay."}
        </p>
        <Button onPress={() => void revoke()}>{confirm?.deletion ? "Yêu cầu xóa" : "Rút đồng ý"}</Button>
        <Button tone="paper" onPress={() => setConfirm(null)}>Giữ nguyên</Button>
      </Sheet>
    </Page>
  );
}
