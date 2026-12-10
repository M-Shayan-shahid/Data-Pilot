"use client";

import { useEffect } from "react";
import { Download, X } from "lucide-react";
import type { ChartImage } from "@/lib/types";

function downloadDataUrl(chart: ChartImage, index = 0) {
  const a = document.createElement("a");
  const safe = (chart.title || chart.name || `chart-${index + 1}`).replace(/[^A-Za-z0-9._-]+/g, "-");
  a.href = chart.data_url;
  a.download = `${safe}.png`;
  a.click();
}

export function ChartLightbox({ chart, onClose }: { chart: ChartImage | null; onClose: () => void }) {
  useEffect(() => {
    if (!chart) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [chart, onClose]);

  if (!chart) return null;

  return (
    <div
      className="fixed inset-0 z-[75] flex animate-fade-in items-center justify-center bg-[#191825]/45 p-4 backdrop-blur-md"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label={chart.title || "Chart preview"}
    >
      <div
        className="flex w-full max-w-5xl animate-scale-in flex-col overflow-hidden rounded-2xl border border-line bg-surface shadow-soft"
        onClick={(e) => e.stopPropagation()}
      >
        <header className="flex items-center justify-between gap-3 border-b border-lineSoft px-5 py-3.5">
          <p className="truncate text-base font-bold text-mist">{chart.title || chart.name || "Chart"}</p>
          <div className="flex shrink-0 items-center gap-1">
            <button className="btn-ghost px-2.5 py-1.5 text-xs" onClick={() => downloadDataUrl(chart)}>
              <Download size={14} /> Save PNG
            </button>
            <button className="rounded-lg p-2 text-muted transition hover:bg-panel/60 hover:text-mist" onClick={onClose} aria-label="Close preview">
              <X size={18} />
            </button>
          </div>
        </header>
        <div className="max-h-[80vh] overflow-auto bg-surface p-2 sm:p-3">
          <img src={chart.data_url} alt={chart.title || "Chart"} className="mx-auto w-full rounded-lg" />
        </div>
      </div>
    </div>
  );
}
