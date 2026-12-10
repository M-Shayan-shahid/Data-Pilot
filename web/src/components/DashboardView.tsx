"use client";

import { Download, Maximize2, RefreshCw, Trash2 } from "lucide-react";
import type { ChartImage, DashboardSummary } from "@/lib/types";

function downloadChart(chart: ChartImage, index: number) {
  const a = document.createElement("a");
  const safe = (chart.title || chart.name || `chart-${index + 1}`).replace(/[^A-Za-z0-9._-]+/g, "-");
  a.href = chart.data_url;
  a.download = `${safe}.png`;
  a.click();
}

// Mirrors the CHART_COLORS palette in tools.py so card accents match the plots.
const CHART_ACCENTS = [
  { bar: "bg-accent", dot: "bg-accent" },
  { bar: "bg-plum", dot: "bg-plum" },
  { bar: "bg-teal", dot: "bg-teal" },
  { bar: "bg-amber", dot: "bg-amber" },
  { bar: "bg-violet", dot: "bg-violet" },
  { bar: "bg-terracotta", dot: "bg-terracotta" },
  { bar: "bg-sage", dot: "bg-sage" },
];

export function DashboardView({
  charts,
  loading,
  name,
  setName,
  onRefresh,
  onSave,
  saved,
  onDelete,
  onOpenImage,
}: {
  charts: ChartImage[];
  loading: boolean;
  name: string;
  setName: (v: string) => void;
  onRefresh: () => void;
  onSave: () => void;
  saved: DashboardSummary[];
  onDelete: (d: DashboardSummary) => void;
  onOpenImage: (chart: ChartImage) => void;
}) {
  return (
    <div className="space-y-6">
      <div className="panel flex flex-wrap items-center justify-between gap-4 p-5">
        <div className="flex items-center gap-3">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-accent/[0.07] text-accent ring-1 ring-accent/10">
            <Maximize2 size={17} />
          </span>
          <div>
            <h2 className="text-lg font-bold leading-tight">Automatic dashboard</h2>
            <p className="text-xs text-muted">Charts generated from the active dataset. Click any chart to enlarge.</p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input value={name} onChange={(e) => setName(e.target.value)} className="input w-48" placeholder="Dashboard name" />
          <button className="btn-secondary" onClick={onRefresh} disabled={loading}>
            <RefreshCw size={15} className={loading ? "animate-spin" : ""} /> Refresh
          </button>
          <button className="btn-primary" onClick={onSave} disabled={loading || charts.length === 0}>
            <Download size={15} /> Save snapshot
          </button>
        </div>
      </div>

      {loading ? (
        <div className="grid gap-5 xl:grid-cols-2">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="panel p-4">
              <div className="skeleton h-4 w-40" />
              <div className="skeleton mt-3 h-56 w-full" />
            </div>
          ))}
        </div>
      ) : charts.length === 0 ? (
        <div className="panel p-10 text-center text-sm text-[#5B5B6B]">No charts could be generated for this dataset.</div>
      ) : (
        <div className="stagger grid gap-5 xl:grid-cols-2">
          {charts.map((c, i) => (
            <figure key={i} className="panel group overflow-hidden card-hover">
              <div className={`h-1 w-full ${CHART_ACCENTS[i % CHART_ACCENTS.length].bar}`} />
              <div className="flex items-center justify-between gap-3 border-b border-lineSoft px-4 py-3">
                <figcaption className="flex min-w-0 items-center gap-2 text-sm font-semibold text-mist">
                  <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${CHART_ACCENTS[i % CHART_ACCENTS.length].dot}`} />
                  <span className="truncate">{c.title || c.name || `Chart ${i + 1}`}</span>
                </figcaption>
                <div className="flex shrink-0 items-center gap-1 opacity-0 transition group-hover:opacity-100">
                  <button className="rounded-md p-1.5 text-[#9A9AA8] transition hover:bg-panel hover:text-mist" onClick={() => onOpenImage(c)} title="Enlarge">
                    <Maximize2 size={14} />
                  </button>
                  <button className="rounded-md p-1.5 text-[#9A9AA8] transition hover:bg-panel hover:text-mist" onClick={() => downloadChart(c, i)} title="Download PNG">
                    <Download size={14} />
                  </button>
                </div>
              </div>
              <button onClick={() => onOpenImage(c)} className="block w-full cursor-zoom-in bg-white p-2 sm:p-3" title="Click to enlarge">
                <img
                  src={c.data_url}
                  alt={c.title || c.name || "Chart"}
                  className="w-full rounded-lg transition duration-500 group-hover:scale-[1.01]"
                />
              </button>
            </figure>
          ))}
        </div>
      )}

      <div className="panel p-5">
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h3 className="text-base font-bold leading-tight">Saved dashboards</h3>
            <p className="text-xs text-muted">Snapshots saved from this workspace.</p>
          </div>
          <span className="chip">{saved.length}</span>
        </div>
        {saved.length === 0 ? (
          <p className="text-sm text-[#9A9AA8]">No saved dashboards yet.</p>
        ) : (
          <div className="space-y-4">
            {saved.map((d) => (
              <div key={d.id} className="panel-muted p-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="truncate font-semibold text-mist">{d.name}</p>
                    <p className="text-xs text-muted">{d.dataset_name} · {d.chart_count} charts · {d.created_at}</p>
                  </div>
                  <button className="btn-danger px-3 py-1.5 text-xs" onClick={() => onDelete(d)}><Trash2 size={14} /> Delete</button>
                </div>
                {d.charts.length > 0 && (
                  <div className="mt-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
                    {d.charts.slice(0, 3).map((c, i) => (
                      <button key={i} onClick={() => onOpenImage(c)} className="overflow-hidden rounded-lg border border-lineSoft bg-surface transition hover:border-accent/40">
                        <img src={c.data_url} alt={c.title || "Saved chart"} className="w-full" />
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
