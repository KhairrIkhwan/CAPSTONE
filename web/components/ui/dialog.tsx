"use client";
// Client-side Radix dialog wrapper used throughout the portal.

import * as D from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import type { ReactNode } from "react";
/** Accessible modal shell with backdrop dismissal, a title, and caller-provided content. */
export function Dialog({
  title,
  children,
  close,
}: {
  title: string;
  children: ReactNode;
  close: () => void;
}) {
  return (
    <D.Root open onOpenChange={(o) => !o && close()}>
      <D.Portal>
        <D.Overlay className="fixed inset-0 z-40 bg-slate-950/30 backdrop-blur-[2px]" />
        <D.Content
          aria-describedby={undefined}
          className="dialog fixed top-1/2 left-1/2 z-50 w-[min(94vw,540px)] max-h-[90dvh] overflow-y-auto -translate-x-1/2 -translate-y-1/2 bg-white shadow-xl rounded-2xl p-6"
        >
          <div className="flex justify-between items-center mb-5 gap-2">
            <D.Title className="text-xl font-semibold tracking-tight">
              {title}
            </D.Title>
            <D.Close aria-label="Close">
              <X size={20} />
            </D.Close>
          </div>
          {children}
        </D.Content>
      </D.Portal>
    </D.Root>
  );
}
