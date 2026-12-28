"use client";

import { useRef, useState, type PointerEvent, type ReactNode } from "react";
import { Dialog, Heading, Modal, ModalOverlay } from "react-aria-components";

const FAR = 90; // kéo quá chừng này (px) rồi thả thì đóng

/** Tờ giấy kéo lên từ đáy trên điện thoại, hộp giữa màn trên tablet. Điện thoại vuốt tay cầm xuống là đóng;
 * nút đóng vẫn luôn có, vuốt chỉ là cách thêm. */
export function Sheet({ title, open, onClose, dismissable = true, children }: { title: string; open: boolean; onClose?: () => void; dismissable?: boolean; children: ReactNode }) {
  const from = useRef<number | null>(null);
  const [by, setBy] = useState(0);
  const swipe = !!onClose && dismissable;
  function drop(e: PointerEvent) {
    const far = from.current !== null && e.type === "pointerup" && e.clientY - from.current > FAR;
    from.current = null;
    setBy(0);
    if (far) onClose?.();
  }
  return (
    <ModalOverlay isOpen={open} onOpenChange={(o) => !o && onClose?.()} isDismissable={dismissable} isKeyboardDismissDisabled={!dismissable} className="fixed inset-0 z-40 flex items-end justify-center bg-ink/45 md:items-center">
      <Modal style={by ? { transform: `translateY(${by}px)` } : undefined} className="sheet-in max-h-[92dvh] w-full max-w-xl overflow-y-auto overscroll-contain rounded-t-card bg-paper pb-[env(safe-area-inset-bottom)] md:rounded-card">
        {swipe && (
          <div
            aria-hidden
            data-grip
            onPointerDown={(e) => { from.current = e.clientY; e.currentTarget.setPointerCapture(e.pointerId); }}
            onPointerMove={(e) => { if (from.current !== null) setBy(Math.max(0, e.clientY - from.current)); }}
            onPointerUp={drop}
            onPointerCancel={drop}
            className="sticky top-0 z-10 -mb-3 grid h-8 touch-none place-items-center bg-paper md:hidden"
          >
            <span className="h-1.5 w-12 rounded-full bg-line-strong" />
          </div>
        )}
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
