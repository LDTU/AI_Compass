"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import * as z from "zod/mini";
import { adult, SCOPES } from "@/copy/parent";
import { get, post } from "@/lib/api";
import { consentList, type Scope } from "@/lib/schemas";
import { useRole } from "@/lib/use-auth";
import { Button, ButtonLink, Notice, Sheet } from "../ui/ui";
import { Card, day, Page, Problem, toFamily } from "./ui";

const t = adult.data;

export function DataPage() {
  const me = useRole("parent");
  const client = useQueryClient();
  const student = useSearchParams().get("student") ?? "";
  const { data, error } = useQuery({ queryKey: ["consents", student], queryFn: () => get(consentList, `/consents?student_id=${student}`), enabled: !!me && !!student });
  const [confirm, setConfirm] = useState<{ scopes: string[]; consent?: string; deletion: boolean } | null>(null);
  const [failure, setFailure] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  if (!me) return null;

  async function revoke() {
    if (!confirm) return;
    setFailure(null);
    setBusy(true);
    try {
      await post(z.unknown(), "/consents", { action: "revoke", student_id: student, scopes: confirm.scopes, consent_id: confirm.consent, request_deletion: confirm.deletion });
      await client.invalidateQueries();
    } catch (e) {
      setFailure(e);
    }
    setBusy(false);
    setConfirm(null);
  }
  const stopsLearning = confirm?.scopes.includes("app_use");
  return (
    <Page title={t.title} back={toFamily}>
      <Problem error={error ?? failure} />
      {data?.deletion_due_at && <Notice>{adult.deletionDue(day(data.deletion_due_at))}</Notice>}
      {data?.consents.map((c) => (
        <Card key={c.id} className="flex flex-col gap-2">
          <h2 className="text-xl">{SCOPES[c.scope as Scope]?.title ?? c.scope}</h2>
          {c.recipient_name && <p>{t.recipient(c.recipient_name)}</p>}
          <p className="text-ink-soft">{t.agreed(day(c.parent_consent_at), c.child_assent_at ? day(c.child_assent_at) : undefined)}</p>
          <Button tone="quiet" size="flush" className="self-start" onPress={() => setConfirm({ scopes: [c.scope], consent: c.scope === "teacher_csv_share" ? c.id : undefined, deletion: false })}>{t.revoke}</Button>
        </Card>
      ))}
      {data && data.consents.length === 0 && !data.deletion_due_at && <p>{t.empty}</p>}
      {!data?.deletion_due_at && <ButtonLink tone="paper" href={`/consent/?student=${student}`}>{t.add}</ButtonLink>}
      {data && !data.deletion_due_at && (
        <Card className="flex flex-col gap-3">
          <h2 className="text-xl">{t.deleteTitle}</h2>
          <p>{t.deleteBody}</p>
          <Button tone="paper" onPress={() => setConfirm({ scopes: ["app_use"], deletion: true })}>{t.delete}</Button>
        </Card>
      )}
      <Sheet title={confirm?.deletion ? t.askDelete : t.askRevoke} open={!!confirm} onClose={() => setConfirm(null)}>
        <p>
          {confirm?.deletion
            ? t.afterDelete
            : stopsLearning
              ? t.afterRevokeAll
              : t.afterRevoke}
        </p>
        <Button isBusy={busy} onPress={() => void revoke()}>{confirm?.deletion ? t.delete : t.revoke}</Button>
        <Button tone="paper" onPress={() => setConfirm(null)}>{t.keep}</Button>
      </Sheet>
    </Page>
  );
}
