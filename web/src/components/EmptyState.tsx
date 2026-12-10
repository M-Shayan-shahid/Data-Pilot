"use client";

import { BarChart3, MessageSquare, Sparkles, Upload, Wand2 } from "lucide-react";

const FEATURES = [
  { icon: MessageSquare, title: "Ask in plain English", text: "Specialist agents answer revenue, profit, forecast, and comparison questions." },
  { icon: BarChart3, title: "Auto dashboards", text: "Charts are generated from the dataset and saved as shareable snapshots." },
  { icon: Wand2, title: "Safe cleaning", text: "Preview fixes and save cleaned versions without touching the original." },
];

export function EmptyState({ onSample, onUploadClick }: { onSample: () => void; onUploadClick: () => void }) {
  return (
    <div className="mx-auto mt-6 max-w-3xl">
      <div className="panel relative overflow-hidden p-10 text-center">
        <div className="pointer-events-none absolute -left-16 -top-16 h-56 w-56 rounded-full bg-accent/[0.07] blur-3xl" />
        <div className="pointer-events-none absolute -bottom-20 -right-16 h-64 w-64 rounded-full bg-plum/[0.08] blur-3xl" />

        <div className="relative">
          <div className="mx-auto flex h-16 w-16 animate-float items-center justify-center rounded-2xl bg-accent-gradient text-white shadow-glow">
            <BarChart3 size={30} />
          </div>
          <p className="mt-6 text-[10.5px] font-bold uppercase tracking-[0.18em] text-plum">Data Pilot</p>
          <h2 className="mt-1 text-4xl font-bold leading-tight tracking-tight text-mist">Start with a dataset</h2>
          <p className="mx-auto mt-3 max-w-md text-sm leading-6 text-[#5B5B6B]">
            Upload a CSV or load the built-in sales sample. Then ask questions, generate charts, and clean the data — all locally on your machine.
          </p>
          <div className="mt-8 flex flex-wrap justify-center gap-3">
            <button className="btn-primary px-5 py-2.5" onClick={onUploadClick}><Upload size={16} /> Upload a CSV</button>
            <button className="btn-secondary px-5 py-2.5" onClick={onSample}><Sparkles size={16} /> Use sample data</button>
          </div>
        </div>
      </div>

      <div className="mt-6 grid gap-4 sm:grid-cols-3">
        {FEATURES.map(({ icon: Icon, title, text }) => (
          <div key={title} className="panel card-hover p-5">
            <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-accent/[0.07] text-accent ring-1 ring-accent/10">
              <Icon size={16} />
            </span>
            <p className="mt-3 text-base font-bold leading-tight text-mist">{title}</p>
            <p className="mt-1 text-xs leading-5 text-muted">{text}</p>
          </div>
        ))}
      </div>
    </div>
  );
}
