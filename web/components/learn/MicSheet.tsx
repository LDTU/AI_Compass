"use client";

import { vi } from "@/copy/vi";
import { inAppBrowser } from "@/lib/browser";
import { canRecord, startRecording } from "@/lib/recorder";
import { Button, Sheet } from "../ui/ui";

/** Hỏi trước khi trình duyệt hỏi quyền micro. */
export function MicSheet({ open, onClose, onDenied }: { open: boolean; onClose: (ok: boolean) => void; onDenied: () => void }) {
  const app = open ? inAppBrowser() : null;
  const blocked = app || (open && !canRecord());
  return (
    <Sheet open={open} title={app ? vi.inApp.title : vi.mic.title} dismissable={false}>
      {blocked ? (
        <>
          {app && <p className="text-kid">{vi.inApp.body(app)}</p>}
          {app && (
            <ol className="flex list-decimal flex-col gap-1 pl-6 text-kid">
              {vi.inApp.steps.map((s) => <li key={s}>{s}</li>)}
            </ol>
          )}
          <Button icon="keyboard" onPress={() => onClose(false)}>{vi.inApp.type}</Button>
        </>
      ) : (
        <>
          <p className="text-kid">{vi.mic.body}</p>
          <Button icon="mic" onPress={() => startRecording().then((r) => { r.cancel(); onClose(true); }, onDenied)}>{vi.mic.allow}</Button>
          <Button tone="quiet" onPress={() => onClose(false)}>{vi.mic.type}</Button>
        </>
      )}
    </Sheet>
  );
}
