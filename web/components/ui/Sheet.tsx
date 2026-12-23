"use client";

import type { ReactNode } from "react";
import { Dialog, Heading, Modal, ModalOverlay } from "react-aria-components";

/** Tờ giấy kéo lên từ đáy trên điện thoại, hộp giữa màn trên tablet. */
export function Sheet({ title, open, onClose, dismissable = true, children }: { title: string; open: boolean; onClose?: () => void; dismissable?: boolean; children: ReactNode }) {
  return (
    <ModalOverlay isOpen={open} onOpenChange={(o) => !o && onClose?.()} isDismissable={dismissable} isKeyboardDismissDisabled={!dismissable} className="fixed inset-0 z-40 flex items-end justify-center bg-ink/45 md:items-center">
      <Modal className="max-h-[92dvh] w-full max-w-xl animate-rise overflow-y-auto rounded-t-card bg-paper pb-[env(safe-area-inset-bottom)] md:rounded-card">
        <Dialog className="flex flex-col gap-4 p-5 outline-none sm:p-6">
          <Heading slot="title" className="text-2xl">
            {title}
          </Heading>
          {children}
        </Dialog>
      </Modal>
    </ModalOverlay>
  );
}
