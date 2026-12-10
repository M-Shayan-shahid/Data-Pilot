"use client";

import { Download, RefreshCw, Wand2 } from "lucide-react";
import type { CleaningConfig, CleaningPreview, DatasetDetail, ProfileColumn } from "@/lib/types";
import { QualityRing } from "@/components/QualityRing";

function Toggle({
  checked,
  onChange,
  title,
  desc,
}: {
  checked: boolean;
  onChange: (v: boolean) => void;
  title: string;
  desc: string;
}) {
  return (
    <label className="panel-muted flex cursor-pointer items-center justify-between gap-3 px-4 py-3 transition hover:border-accent/30">
      <span className="min-w-0">
        <span className="block text-sm text-mist">{title}</span>
        <span className="mt-0.5 block text-[11px] leading-4 text-muted">{desc}</span>
      </span>
      <span className={`relative h-6 w-11 shrink-0 rounded-full transition ${checked ? "bg-accent" : "bg-panel"}`}>
        <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow ring-1 ring-black/5 transition-all ${checked ? "left-[22px]" : "left-0.5"}`} />
      </span>
      <input type="checkbox" className="sr-only" checked={checked} onChange={(e) => onChange(e.target.checked)} />
    </label>
  );
}

export function CleaningView({
  dataset,
  config,
  setConfig,
  preview,
  onPreview,
  onApply,
  onSaveCopy,
  onReset,
  onDownload,
  qualityColor,
}: {
  dataset: DatasetDetail;
  config: CleaningConfig;
  setConfig: React.Dispatch<React.SetStateAction<CleaningConfig>>;
  preview: CleaningPreview | null;
  onPreview: () => void;
  onApply: () => void;
  onSaveCopy: () => void;
  onReset: () => void;
  onDownload: () => void;
  qualityColor: string;
}) {
  const missingCols = dataset.columns_meta.filter((c) => c.missing > 0);
  const outlierCandidates = dataset.columns_meta.filter((c) => c.kind === "numeric");
  const renameCount = Object.entries(config.rename_columns).filter(
    ([current, next]) => next.trim() && next.trim() !== current
  ).length;

  function setMissingAction(col: string, value: string) {
    setConfig((cfg) => ({ ...cfg, missing_actions: { ...cfg.missing_actions, [col]: value } }));
  }
  function setMissingCustom(col: string, value: string) {
    setConfig((cfg) => ({ ...cfg, custom_fill_values: { ...cfg.custom_fill_values, [col]: value } }));
  }
  function setTypeConversion(col: string, value: string) {
    setConfig((cfg) => ({ ...cfg, type_conversions: { ...cfg.type_conversions, [col]: value } }));
  }
  function setRename(col: string, value: string) {
    setConfig((cfg) => ({ ...cfg, rename_columns: { ...cfg.rename_columns, [col]: value } }));
  }
  function toggleOutlier(col: string) {
    setConfig((cfg) => {
      const has = cfg.outlier_columns.includes(col);
      return { ...cfg, outlier_columns: has ? cfg.outlier_columns.filter((x) => x !== col) : [...cfg.outlier_columns, col] };
    });
  }

  return (
    <div className="space-y-6">
      <div className="grid gap-6 xl:grid-cols-[340px_minmax(0,1fr)]">
        <div className="panel p-5">
          <p className="label">Data quality</p>
          <div className="mt-1 flex items-center gap-5">
            <QualityRing value={dataset.profile.quality_score} size={124} />
            <div className="min-w-0">
              <p className={`text-lg font-bold ${qualityColor}`}>
                {dataset.profile.quality_score >= 85 ? "Healthy" : dataset.profile.quality_score >= 60 ? "Needs attention" : "Low quality"}
              </p>
              <p className="mt-1 text-xs leading-5 text-muted">
                {dataset.profile.issue_columns} of {dataset.profile.columns} columns carry issues.
              </p>
            </div>
          </div>

          <div className="mt-5 space-y-3 text-sm">
            <Row label="Rows" value={dataset.profile.rows.toLocaleString()} />
            <Row label="Columns" value={String(dataset.profile.columns)} />
            <Row label="Missing cells" value={`${dataset.profile.missing_cells.toLocaleString()} (${dataset.profile.missing_pct.toFixed(1)}%)`} />
            <Row label="Duplicate rows" value={dataset.profile.duplicate_rows.toLocaleString()} />
          </div>

          <div className="mt-6 border-t border-lineSoft pt-4">
            <p className="label">Versions</p>
            <div className="mt-2 space-y-1.5">
              {dataset.versions.map((v) => (
                <div key={v.id} className={`flex items-center justify-between rounded-lg px-3 py-2 text-sm ${v.id === dataset.id ? "bg-surface text-mist ring-1 ring-lineSoft" : "text-[#5B5B6B]"}`}>
                  <span className="truncate pr-3">{v.label ? `v${v.id} · ${v.label}` : v.name}</span>
                  <span className="shrink-0 font-mono text-[11px] text-[#9A9AA8]">{v.rows} rows</span>
                </div>
              ))}
            </div>
          </div>
        </div>

        <div className="panel p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-lg font-bold leading-tight">Cleaning actions</h2>
              <p className="text-xs text-muted">Preview changes before applying them. Apply saves a new dataset version.</p>
            </div>
            <button className="btn-ghost" onClick={onReset}><RefreshCw size={15} /> Reset to original</button>
          </div>

          <div className="mt-5 grid gap-3 sm:grid-cols-3">
            <Toggle
              checked={config.trim_text}
              onChange={(v) => setConfig({ ...config, trim_text: v })}
              title="Trim whitespace"
              desc="Clean leading / trailing spaces in text."
            />
            <Toggle
              checked={config.empty_to_missing}
              onChange={(v) => setConfig({ ...config, empty_to_missing: v })}
              title="Standardize blanks"
              desc="Turn empty strings into missing values."
            />
            <Toggle
              checked={config.remove_duplicates}
              onChange={(v) => setConfig({ ...config, remove_duplicates: v })}
              title="Remove duplicates"
              desc="Drop duplicate rows before saving."
            />
          </div>

          <div className="mt-6 border-t border-lineSoft pt-5">
            <div className="flex flex-wrap items-end justify-between gap-2">
              <div>
                <p className="label mb-0">Rename columns</p>
                <p className="mt-0.5 text-[11px] text-muted">
                  Type a new name; leave blank to keep the current one.
                </p>
              </div>
              {renameCount > 0 && <span className="chip">{renameCount} pending rename{renameCount > 1 ? "s" : ""}</span>}
            </div>
            <div className="mt-3 grid max-h-64 gap-2 overflow-auto pr-1 sm:grid-cols-2">
              {dataset.columns_meta.map((col) => (
                <div key={col.name} className="flex items-center gap-2">
                  <span className="w-28 shrink-0 truncate text-xs text-[#5B5B6B]" title={col.name}>{col.name}</span>
                  <span className="text-[#9A9AA8]" aria-hidden="true">→</span>
                  <input
                    value={config.rename_columns[col.name] || ""}
                    onChange={(e) => setRename(col.name, e.target.value)}
                    placeholder={col.name}
                    className="input py-1.5 text-xs"
                    aria-label={`New name for ${col.name}`}
                  />
                </div>
              ))}
            </div>
          </div>

          <div className="mt-6 grid gap-6 lg:grid-cols-2">
            <div>
              <p className="label">Missing values</p>
              {missingCols.length === 0 ? (
                <p className="mt-2 rounded-lg border border-dashed border-lineSoft px-3 py-4 text-sm text-muted">No missing values detected.</p>
              ) : (
                <div className="mt-2 space-y-3">
                  {missingCols.map((col) => (
                    <div key={col.name} className="panel-muted p-3">
                      <div className="mb-2 flex items-center justify-between gap-3">
                        <span className="truncate text-sm font-medium text-mist">{col.name}</span>
                        <span className="shrink-0 text-[11px] text-muted">{col.missing} missing · {col.kind}</span>
                      </div>
                      <select value={config.missing_actions[col.name] || "leave"} onChange={(e) => setMissingAction(col.name, e.target.value)} className="input">
                        {col.fill_options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                      </select>
                      {config.missing_actions[col.name] === "custom" && (
                        <input value={config.custom_fill_values[col.name] || ""} onChange={(e) => setMissingCustom(col.name, e.target.value)} className="input mt-2" placeholder="Custom fill value" />
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="space-y-6">
              <div>
                <p className="label">Type conversions</p>
                <div className="mt-2 space-y-2">
                  {dataset.columns_meta.slice(0, 12).map((col) => (
                    <div key={col.name} className="flex items-center gap-3">
                      <span className="w-32 shrink-0 truncate text-sm text-[#3D3D4D]" title={col.name}>{col.name}</span>
                      <select value={config.type_conversions[col.name] || "keep"} onChange={(e) => setTypeConversion(col.name, e.target.value)} className="input">
                        {col.type_options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                      </select>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <p className="label">Outliers (numeric IQR)</p>
                <div className="mt-2 flex flex-wrap gap-2">
                  {outlierCandidates.length === 0 && <p className="text-sm text-muted">No numeric columns.</p>}
                  {outlierCandidates.map((col) => {
                    const active = config.outlier_columns.includes(col.name);
                    return (
                      <button key={col.name} onClick={() => toggleOutlier(col.name)} className={`rounded-full border px-3 py-1 text-xs transition ${active ? "border-accent bg-accent/15 text-accentSoft" : "border-lineSoft bg-surface text-[#5B5B6B] hover:border-line"}`}>
                        {col.name}
                      </button>
                    );
                  })}
                </div>
                <select value={config.outlier_action} onChange={(e) => setConfig({ ...config, outlier_action: e.target.value as CleaningConfig["outlier_action"] })} className="input mt-3 max-w-xs">
                  <option value="none">Do nothing</option>
                  <option value="cap">Cap to IQR bounds</option>
                  <option value="remove">Remove outlier rows</option>
                </select>
              </div>
            </div>
          </div>

          <div className="mt-6 flex flex-wrap gap-2 border-t border-lineSoft pt-5">
            <button className="btn-secondary" onClick={onPreview}>Preview changes</button>
            <button className="btn-primary" onClick={onApply}><Wand2 size={15} /> Apply &amp; save version</button>
            <button className="btn-secondary" onClick={onSaveCopy}>Save as copy</button>
            <button className="btn-ghost" onClick={onDownload}><Download size={15} /> Download cleaned CSV</button>
          </div>
        </div>
      </div>

      {preview && (
        <div className="panel animate-fade-up p-5">
          <h3 className="text-base font-bold leading-tight">Preview</h3>
          <div className="mt-4 grid gap-4 sm:grid-cols-3">
            <Metric label="Rows" before={preview.before.rows} after={preview.after.rows} />
            <Metric label="Columns" before={preview.before.columns} after={preview.after.columns} />
            <Metric label="Missing cells" before={preview.before.missing_cells} after={preview.after.missing_cells} />
          </div>
          <div className="mt-4">
            <p className="label">Changes</p>
            {preview.changes.length === 0 ? <p className="text-sm text-muted">No changes.</p> : (
              <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-[#3D3D4D]">
                {preview.changes.map((c, i) => <li key={i}>{c}</li>)}
              </ul>
            )}
          </div>
          <div className="mt-5 overflow-auto rounded-xl border border-lineSoft">
            <table className="min-w-full text-left text-sm">
              <thead className="table-head">
                <tr>{preview.preview.columns.map((c) => <th key={c} className="whitespace-nowrap px-3 py-2 font-medium">{c}</th>)}</tr>
              </thead>
              <tbody>
                {preview.preview.rows.map((row, i) => (
                  <tr key={i} className="border-t border-lineSoft/70 odd:bg-[#FAFBFC]">
                    {row.map((cell, j) => <td key={j} className="whitespace-nowrap px-3 py-2 text-[#3D3D4D]">{cell === null ? <span className="text-[#9A9AA8]">—</span> : String(cell)}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="panel p-5">
        <h3 className="text-base font-bold leading-tight">Column report</h3>
        <div className="mt-4 overflow-auto rounded-xl border border-lineSoft">
          <table className="min-w-full text-left text-sm">
            <thead className="table-head">
              <tr>
                <th className="px-3 py-2 font-medium">Column</th>
                <th className="px-3 py-2 font-medium">Type</th>
                <th className="px-3 py-2 font-medium">Missing</th>
                <th className="px-3 py-2 font-medium">Unique</th>
                <th className="px-3 py-2 font-medium">Issue</th>
                <th className="px-3 py-2 font-medium">Suggested</th>
              </tr>
            </thead>
            <tbody>
              {dataset.profile.column_report.map((c: ProfileColumn) => (
                <tr key={c.column} className="border-t border-lineSoft/70 odd:bg-[#FAFBFC]">
                  <td className="px-3 py-2 font-medium text-mist">{c.column}</td>
                  <td className="px-3 py-2 text-[#5B5B6B]">{c.kind}</td>
                  <td className="px-3 py-2 font-mono text-[#5B5B6B]">{c.missing} ({c.missing_pct.toFixed(1)}%)</td>
                  <td className="px-3 py-2 font-mono text-[#5B5B6B]">{c.unique}</td>
                  <td className="px-3 py-2 text-warning">{c.issue || <span className="text-[#9A9AA8]">—</span>}</td>
                  <td className="px-3 py-2 text-success">{c.suggested}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between gap-4 border-b border-lineSoft/50 pb-2 last:border-0 last:pb-0">
      <span className="text-muted">{label}</span>
      <span className="font-mono font-medium text-mist">{value}</span>
    </div>
  );
}

function Metric({ label, before, after }: { label: string; before: number; after: number }) {
  const delta = after - before;
  return (
    <div className="stat-tile">
      <p className="text-[10px] font-semibold uppercase tracking-[0.12em] text-muted">{label}</p>
      <p className="mt-2 font-mono text-2xl font-semibold text-mist">{after.toLocaleString()}</p>
      <p className={`mt-1 text-xs ${delta === 0 ? "text-muted" : delta < 0 ? "text-success" : "text-warning"}`}>
        {delta === 0 ? "No change" : `${delta > 0 ? "+" : ""}${delta.toLocaleString()} from ${before.toLocaleString()}`}
      </p>
    </div>
  );
}
