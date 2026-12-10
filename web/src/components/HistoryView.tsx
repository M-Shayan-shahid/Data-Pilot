"use client";

import { useState } from "react";
import { ArrowUpRight, Clock, Database, MessageSquare, Trash2 } from "lucide-react";
import type { ConversationSummary, DatasetSummary } from "@/lib/types";

function fmtDate(value: string) {
  if (!value) return "";
  return value.replace("T", " ").slice(0, 16);
}

export function HistoryView({
  datasets,
  conversations,
  currentDatasetId,
  onOpenDataset,
  onOpenConversation,
  onAskDelete,
}: {
  datasets: DatasetSummary[];
  conversations: ConversationSummary[];
  currentDatasetId: number;
  onOpenDataset: (id: number) => void;
  onOpenConversation: (id: number) => void;
  onAskDelete: (item: { kind: "dataset" | "conversation"; id: number; name: string }) => void;
}) {
  const [tab, setTab] = useState<"datasets" | "conversations">("datasets");

  return (
    <div className="panel p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold leading-tight">Saved on this machine</h2>
          <p className="text-xs text-muted">Everything stays local — reopen a dataset or continue a conversation.</p>
        </div>
        <div className="flex rounded-xl border border-lineSoft bg-panel p-1">
          <button
            onClick={() => setTab("datasets")}
            className={`flex items-center gap-2 rounded-lg px-3 py-1.5 text-sm transition ${tab === "datasets" ? "bg-surface text-mist shadow-sm" : "text-muted hover:text-mist"}`}
          >
            <Database size={14} /> Datasets <span className="rounded-full bg-[#E9EBEF] px-1.5 text-[10px]">{datasets.length}</span>
          </button>
          <button
            onClick={() => setTab("conversations")}
            className={`flex items-center gap-2 rounded-lg px-3 py-1.5 text-sm transition ${tab === "conversations" ? "bg-surface text-mist shadow-sm" : "text-muted hover:text-mist"}`}
          >
            <MessageSquare size={14} /> Chats <span className="rounded-full bg-[#E9EBEF] px-1.5 text-[10px]">{conversations.length}</span>
          </button>
        </div>
      </div>

      <div key={tab} className="mt-5 animate-fade-up">
        {tab === "datasets" ? (
          <div className="grid gap-3 lg:grid-cols-2">
            {datasets.length === 0 && <EmptyHint icon={<Database size={18} />} text="No datasets saved yet." />}
            {datasets.map((d) => {
              const active = d.id === currentDatasetId;
              return (
                <div key={d.id} className={`panel-muted flex items-center justify-between gap-3 px-4 py-3.5 transition hover:border-accent/30 ${active ? "ring-1 ring-accent/30" : ""}`}>
                  <div className="flex min-w-0 items-center gap-3">
                    <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-accent/10 text-accentSoft">
                      <Database size={15} />
                    </span>
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-mist">{d.name}</p>
                      <p className="truncate text-[11px] text-muted">
                        {d.rows.toLocaleString()} rows · <span className="capitalize">{d.mode}</span> · {fmtDate(d.last_used || d.created_at)}
                      </p>
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-1">
                    <button className="btn-ghost px-2.5 py-1.5 text-xs" onClick={() => onOpenDataset(d.id)}>
                      Open <ArrowUpRight size={13} />
                    </button>
                    <button className="rounded-md p-1.5 text-danger transition hover:bg-danger/10" onClick={() => onAskDelete({ kind: "dataset", id: d.id, name: d.name })} title="Delete dataset">
                      <Trash2 size={14} />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        ) : (
          <div className="grid gap-3 lg:grid-cols-2">
            {conversations.length === 0 && <EmptyHint icon={<MessageSquare size={18} />} text="No conversations yet. Ask a question to start one." />}
            {conversations.map((c) => (
              <div key={c.id} className="panel-muted flex items-center justify-between gap-3 px-4 py-3.5 transition hover:border-accent/30">
                <div className="flex min-w-0 items-center gap-3">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-accent/10 text-accentSoft">
                    <MessageSquare size={15} />
                  </span>
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-mist">{c.title || "Conversation"}</p>
                    <p className="flex items-center gap-1 truncate text-[11px] text-muted">
                      <Clock size={11} /> {c.dataset_name} · {fmtDate(c.updated_at)}
                    </p>
                  </div>
                </div>
                <div className="flex shrink-0 items-center gap-1">
                  <button className="btn-ghost px-2.5 py-1.5 text-xs" onClick={() => onOpenConversation(c.id)}>
                    Open <ArrowUpRight size={13} />
                  </button>
                  <button className="rounded-md p-1.5 text-danger transition hover:bg-danger/10" onClick={() => onAskDelete({ kind: "conversation", id: c.id, name: c.title || "conversation" })} title="Delete conversation">
                    <Trash2 size={14} />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function EmptyHint({ icon, text }: { icon: React.ReactNode; text: string }) {
  return (
    <div className="flex items-center gap-3 rounded-xl border border-dashed border-lineSoft px-4 py-6 text-sm text-muted">
      <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-panel/30 text-accentSoft">{icon}</span>
      {text}
    </div>
  );
}
