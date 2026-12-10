"use client";

import { useEffect, useRef, useState } from "react";
import { BarChart3, Check, ChevronRight, Copy, Loader2, Plus, Send, Sparkles, User } from "lucide-react";
import ReactMarkdown from "react-markdown";
import type { ChartImage, ChatMessage, DatasetDetail } from "@/lib/types";
import { QualityRing } from "@/components/QualityRing";

export function ChatView({
  dataset,
  messages,
  question,
  setQuestion,
  sending,
  onSend,
  chatEndRef,
  onNew,
  onOpenImage,
}: {
  dataset: DatasetDetail;
  messages: ChatMessage[];
  question: string;
  setQuestion: (v: string) => void;
  sending: boolean;
  onSend: (q?: string) => void;
  chatEndRef: React.RefObject<HTMLDivElement | null>;
  onNew: () => void;
  onOpenImage: (chart: ChartImage) => void;
}) {
  const textRef = useRef<HTMLTextAreaElement>(null);
  const [copied, setCopied] = useState<number | null>(null);

  useEffect(() => {
    const el = textRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 168)}px`;
  }, [question]);

  async function copyAnswer(index: number, text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(index);
      window.setTimeout(() => setCopied((c) => (c === index ? null : c)), 1600);
    } catch {
      /* clipboard unavailable */
    }
  }

  return (
    <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_330px]">
      <section className="panel flex min-h-[68vh] flex-col overflow-hidden">
        <div className="flex items-center justify-between gap-3 border-b border-lineSoft px-5 py-4">
          <div className="flex items-center gap-3">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-accent/[0.07] text-accent ring-1 ring-accent/10">
              <Sparkles size={16} />
            </span>
            <div>
              <h2 className="text-lg font-bold leading-tight text-mist">Conversation</h2>
              <p className="text-xs text-muted">Ask about trends, comparisons, forecasts, or charts.</p>
            </div>
          </div>
          <button className="btn-ghost" onClick={onNew}><Plus size={15} /> <span className="hidden sm:inline">New chat</span></button>
        </div>

        <div className="flex-1 space-y-5 overflow-auto px-4 py-6 sm:px-5">
          {messages.length === 0 && (
            <div className="mx-auto max-w-md rounded-2xl border border-dashed border-line bg-[#F8F9FB] px-6 py-10 text-center">
              <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-surface text-accent shadow-sm ring-1 ring-lineSoft">
                <BarChart3 size={22} />
              </span>
              <p className="mt-4 text-xl font-bold text-mist">What do you want to know?</p>
              <p className="mt-2 text-sm leading-6 text-muted">
                Try one of the suggested questions, or ask your own in plain English.
              </p>
            </div>
          )}

          {messages.map((m, i) => {
            const isUser = m.role === "user";
            return (
              <div key={i} className={`flex animate-fade-up gap-3 ${isUser ? "flex-row-reverse" : ""}`}>
                <span
                  className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ring-1 ${
                    isUser
                      ? "bg-plumSoft text-plum ring-plum/20"
                      : "bg-accent-gradient text-white ring-accent/20"
                  }`}
                >
                  {isUser ? <User size={15} /> : <Sparkles size={15} />}
                </span>

                <div className={`group min-w-0 max-w-[88%] ${isUser ? "items-end" : ""}`}>
                  <div
                    className={`rounded-2xl px-4 py-3 ${
                      isUser
                        ? "rounded-tr-md bg-accent-gradient text-white shadow-glow"
                        : "rounded-tl-md border border-lineSoft bg-[#F8F9FB] text-mist"
                    }`}
                  >
                    {isUser ? (
                      <p className="text-[15px] leading-7">{m.content}</p>
                    ) : (
                      <div className="markdown-body text-[15px] leading-7">
                        <ReactMarkdown>{m.content}</ReactMarkdown>
                      </div>
                    )}

                    {!isUser && m.charts && m.charts.length > 0 && (
                      <div className="mt-4 grid gap-3">
                        {m.charts.map((c, idx) => (
                          <button
                            key={idx}
                            onClick={() => onOpenImage(c)}
                            className="group/img relative overflow-hidden rounded-xl border border-lineSoft bg-surface transition hover:border-accent/40"
                            title="Click to enlarge"
                          >
                            <img src={c.data_url} alt={c.name || "Chart"} className="w-full transition duration-500 group-hover/img:scale-[1.02]" />
                          </button>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className={`mt-2 flex items-center gap-2 ${isUser ? "justify-end" : "justify-between"}`}>
                    {!isUser && m.agents && m.agents.length > 0 ? (
                      <div className="flex flex-wrap gap-1.5">
                        {m.agents.map((a) => <span key={a} className="chip">{a}</span>)}
                      </div>
                    ) : (
                      <span className="text-[10.5px] font-semibold uppercase tracking-[0.12em] text-[#9A9AA8]">{isUser ? "You" : "Data Pilot"}</span>
                    )}
                    {!isUser && (
                      <button
                        onClick={() => void copyAnswer(i, m.content)}
                        className="flex items-center gap-1 rounded-md px-1.5 py-1 text-[11px] text-[#9A9AA8] opacity-0 transition hover:bg-panel hover:text-mist group-hover:opacity-100"
                      >
                        {copied === i ? <><Check size={12} /> Copied</> : <><Copy size={12} /> Copy</>}
                      </button>
                    )}
                  </div>
                </div>
              </div>
            );
          })}

          {sending && (
            <div className="flex animate-fade-up gap-3">
              <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-accent-gradient text-white ring-1 ring-accent/20">
                <Sparkles size={15} />
              </span>
              <div className="flex items-center gap-2 rounded-2xl rounded-tl-md border border-lineSoft bg-[#F8F9FB] px-4 py-3.5">
                <span className="flex gap-1">
                  {[0, 1, 2].map((d) => (
                    <span
                      key={d}
                      className="h-1.5 w-1.5 animate-typing-bounce rounded-full bg-plum"
                      style={{ animationDelay: `${d * 0.15}s` }}
                    />
                  ))}
                </span>
                <span className="text-xs text-[#5B5B6B]">Analyzing…</span>
              </div>
            </div>
          )}

          <div ref={chatEndRef} />
        </div>

        <div className="border-t border-lineSoft bg-[#FCFCFD] p-4">
          <form
            className="flex items-end gap-2 rounded-2xl border border-line bg-surface p-2 transition focus-within:border-accent/50 focus-within:ring-4 focus-within:ring-accent/10"
            onSubmit={(e) => { e.preventDefault(); onSend(); }}
          >
            <textarea
              ref={textRef}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); onSend(); }
              }}
              placeholder="Ask a question about this dataset…"
              rows={1}
              className="max-h-[168px] min-h-[44px] flex-1 resize-none bg-transparent px-2.5 py-2 text-sm text-mist placeholder:text-[#9A9AA8] outline-none"
              disabled={sending}
            />
            <button type="submit" className="btn-primary h-11 w-11 shrink-0 rounded-xl p-0" disabled={sending || !question.trim()} aria-label="Send question">
              {sending ? <Loader2 size={16} className="animate-spin" /> : <Send size={16} />}
            </button>
          </form>
          <p className="mt-2 px-1 text-[11px] text-[#9A9AA8]">Enter to send · Shift+Enter for a new line · answers stay on this machine.</p>
        </div>
      </section>

      <aside className="space-y-4">
        <div className="panel p-5">
          <div className="flex items-center justify-between">
            <p className="label mb-0">Suggested questions</p>
            <span className="chip">{dataset.suggestions.length}</span>
          </div>
          <div className="mt-3 space-y-2">
            {dataset.suggestions.map((s) => (
              <button
                key={s.question}
                onClick={() => onSend(s.question)}
                disabled={sending}
                className="group flex w-full items-start gap-2.5 rounded-xl border border-lineSoft bg-surface px-3.5 py-3 text-left text-sm transition hover:border-accent/30 hover:bg-[#F8F9FB] disabled:opacity-60"
              >
                <ChevronRight size={15} className="mt-1 shrink-0 text-accent transition group-hover:translate-x-0.5" />
                <span className="min-w-0">
                  <span className="block text-[10px] font-bold uppercase tracking-[0.12em] text-muted">{s.label}</span>
                  <span className="mt-1 block text-[#3D3D4D]">{s.question}</span>
                </span>
              </button>
            ))}
          </div>
        </div>

        <div className="panel p-5">
          <p className="label">Active dataset</p>
          <div className="mt-3 flex items-center gap-4">
            <QualityRing value={dataset.profile.quality_score} size={64} label="score" />
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-mist" title={dataset.name}>{dataset.name}</p>
              <p className="mt-1 text-xs capitalize text-plum">{dataset.mode} data</p>
            </div>
          </div>
          <dl className="mt-4 space-y-2 text-sm">
            <div className="flex justify-between gap-4 border-b border-lineSoft pb-2"><dt className="text-muted">Rows</dt><dd className="font-mono text-mist">{dataset.rows.toLocaleString()}</dd></div>
            <div className="flex justify-between gap-4 border-b border-lineSoft pb-2"><dt className="text-muted">Columns</dt><dd className="font-mono text-mist">{dataset.columns.length}</dd></div>
            <div className="flex justify-between gap-4 border-b border-lineSoft pb-2"><dt className="text-muted">Missing</dt><dd className="font-mono text-mist">{dataset.profile.missing_pct.toFixed(1)}%</dd></div>
            <div className="flex justify-between gap-4"><dt className="text-muted">Versions</dt><dd className="font-mono text-mist">{dataset.versions.length}</dd></div>
          </dl>
        </div>
      </aside>
    </div>
  );
}
