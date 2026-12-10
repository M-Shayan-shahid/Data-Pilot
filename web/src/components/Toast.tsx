"use client";

import { AlertTriangle, CheckCircle2, Info, X } from "lucide-react";

export type ToastItem = { id: number; kind: "ok" | "err" | "info"; text: string };

const STYLES: Record<ToastItem["kind"], { ring: string; icon: string; Icon: typeof Info }> = {
  ok: { ring: "border-success/40", icon: "text-success", Icon: CheckCircle2 },
  err: { ring: "border-danger/45", icon: "text-danger", Icon: AlertTriangle },
  info: { ring: "border-accent/45", icon: "text-accentSoft", Icon: Info },
};

export function ToastStack({ toasts, onDismiss }: { toasts: ToastItem[]; onDismiss: (id: number) => void }) {
  return (
    <div className="pointer-events-none fixed inset-x-0 top-4 z-[80] flex flex-col items-center gap-2 px-4 sm:items-end sm:px-5">
      {toasts.map((toast) => {
        const { ring, icon, Icon } = STYLES[toast.kind];
        return (
          <div
            key={toast.id}
            className={`pointer-events-auto flex w-full max-w-sm animate-slide-in-right items-start gap-3 rounded-xl border ${ring} bg-surface/95 px-4 py-3 shadow-soft backdrop-blur-xl`}
            role="status"
          >
            <Icon size={18} className={`mt-0.5 shrink-0 ${icon}`} />
            <p className="flex-1 text-sm leading-6 text-mist">{toast.text}</p>
            <button
              onClick={() => onDismiss(toast.id)}
              className="shrink-0 rounded-md p-1 text-muted transition hover:bg-panel/60 hover:text-mist"
              aria-label="Dismiss"
            >
              <X size={14} />
            </button>
          </div>
        );
      })}
    </div>
  );
}
