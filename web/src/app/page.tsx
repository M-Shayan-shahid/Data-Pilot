"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  Database,
  History,
  LayoutDashboard,
  Layers,
  Loader2,
  LayoutGrid,
  LogOut,
  MessageSquare,
  Package,
  Radar,
  Sparkles,
  TrendingUp,
  Upload,
  Wallet,
  Wand2,
  X,
} from "lucide-react";
import { api, API_URL } from "@/lib/api";
import { clearSession, getToken } from "@/lib/auth";
import type {
  AuthUser,
  ChartImage,
  ChatMessage,
  CleaningConfig,
  CleaningPreview,
  ConversationSummary,
  DashboardSummary,
  DatasetDetail,
  DatasetSummary,
} from "@/lib/types";
import { AuthView } from "@/components/AuthView";
import { ChatView } from "@/components/ChatView";
import { DashboardView } from "@/components/DashboardView";
import { CleaningView } from "@/components/CleaningView";
import { HistoryView } from "@/components/HistoryView";
import { EmptyState } from "@/components/EmptyState";
import { ToastStack, type ToastItem } from "@/components/Toast";
import { ChartLightbox } from "@/components/ChartLightbox";
import { QualityRing } from "@/components/QualityRing";

type View = "chat" | "dashboard" | "cleaning" | "history";
type DeleteTarget = { kind: "dataset" | "conversation" | "dashboard"; id: number; name: string };

const NAV: { id: View; label: string; hint: string; icon: typeof MessageSquare }[] = [
  { id: "chat", label: "Chat", hint: "Ask questions", icon: MessageSquare },
  { id: "dashboard", label: "Dashboard", hint: "Auto charts", icon: LayoutDashboard },
  { id: "cleaning", label: "Data cleaning", hint: "Fix quality", icon: Wand2 },
  { id: "history", label: "History", hint: "Saved work", icon: History },
];

const KPI_ICONS = [Wallet, TrendingUp, Package, LayoutGrid];

const KPI_TINTS = [
  "bg-accent/[0.07] text-accent ring-accent/15",
  "bg-plumSoft text-plum ring-plum/20",
  "bg-irisSoft text-accent ring-iris/60",
  "bg-sandSoft text-[#8A6A52] ring-sand",
];

const VIEW_META: Record<View, { title: string; blurb: string }> = {
  chat: { title: "Ask your data", blurb: "Plain-English questions, routed to specialist agents." },
  dashboard: { title: "Dashboard", blurb: "Automatically generated charts from the active dataset." },
  cleaning: { title: "Data cleaning", blurb: "Profile, preview, and save cleaned versions safely." },
  history: { title: "History", blurb: "Reopen datasets and conversations saved on this machine." },
};

const emptyConfig = (): CleaningConfig => ({
  trim_text: true,
  empty_to_missing: true,
  remove_duplicates: false,
  rename_columns: {},
  missing_actions: {},
  custom_fill_values: {},
  type_conversions: {},
  outlier_columns: [],
  outlier_action: "none",
});

function errMsg(e: unknown) {
  return e instanceof Error ? e.message : "Something went wrong.";
}

function makeThreadId() {
  return `web-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

export default function Home() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [authReady, setAuthReady] = useState(false);
  const [view, setView] = useState<View>("chat");
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [dataset, setDataset] = useState<DatasetDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const [lightbox, setLightbox] = useState<ChartImage | null>(null);

  // chat
  const [threadId, setThreadId] = useState(makeThreadId);
  const [conversationId, setConversationId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [question, setQuestion] = useState("");
  const [sending, setSending] = useState(false);

  // dashboard
  const [dashCharts, setDashCharts] = useState<ChartImage[]>([]);
  const [dashLoading, setDashLoading] = useState(false);
  const [dashName, setDashName] = useState("My dashboard");
  const [savedDashboards, setSavedDashboards] = useState<DashboardSummary[]>([]);

  // cleaning
  const [config, setConfig] = useState<CleaningConfig>(emptyConfig());
  const [preview, setPreview] = useState<CleaningPreview | null>(null);

  // history
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [pendingDelete, setPendingDelete] = useState<DeleteTarget | null>(null);

  // upload
  const [uploadMode, setUploadMode] = useState("auto");
  const fileRef = useRef<HTMLInputElement>(null);
  const chatEndRef = useRef<HTMLDivElement>(null);

  const notify = useCallback((kind: ToastItem["kind"], text: string) => {
    const id = Date.now() + Math.random();
    setToasts((list) => [...list.slice(-3), { id, kind, text }]);
    window.setTimeout(() => setToasts((list) => list.filter((t) => t.id !== id)), 5200);
  }, []);

  const dismissToast = (id: number) => setToasts((list) => list.filter((t) => t.id !== id));

  const loadDataset = useCallback(async (id: number) => {
    const detail = await api.getDataset(id);
    setDataset(detail);
    setConfig(emptyConfig());
    setPreview(null);
    return detail;
  }, []);

  const refreshDatasets = useCallback(async () => {
    const list = await api.listDatasets();
    setDatasets(list);
    return list;
  }, []);

  const refreshConversations = useCallback(async () => {
    setConversations(await api.listConversations());
  }, []);

  const refreshDashboards = useCallback(async () => {
    setSavedDashboards(await api.listDashboards());
  }, []);

  function resetWorkspace() {
    setDatasets([]);
    setDataset(null);
    setMessages([]);
    setConversationId(null);
    setThreadId(makeThreadId());
    setPreview(null);
    setConfig(emptyConfig());
    setDashCharts([]);
    setSavedDashboards([]);
    setConversations([]);
    setPendingDelete(null);
    setLightbox(null);
    setView("chat");
  }

  // Validate a stored token once on load; it may have expired or been revoked.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      if (!getToken()) {
        setAuthReady(true);
        return;
      }
      try {
        const session = await api.me();
        if (!cancelled) setUser(session.user);
      } catch {
        clearSession();
        if (!cancelled) setUser(null);
      } finally {
        if (!cancelled) setAuthReady(true);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  // A 401 on any request (expired token, deleted session) returns to sign-in.
  useEffect(() => {
    const onUnauthorized = () => setUser(null);
    window.addEventListener("dp:unauthorized", onUnauthorized);
    return () => window.removeEventListener("dp:unauthorized", onUnauthorized);
  }, []);

  useEffect(() => {
    if (!user) return;
    let cancelled = false;
    setLoading(true);
    resetWorkspace();
    (async () => {
      try {
        const boot = await api.bootstrap();
        if (cancelled) return;
        setDatasets(boot.datasets);
        const first = boot.datasets[0]?.id ?? boot.sample_id;
        if (first) await loadDataset(first);
      } catch (e) {
        if (!cancelled) notify("err", errMsg(e));
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user?.id, loadDataset, notify]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  useEffect(() => {
    if (view === "dashboard" && dataset) void loadDashboard(dataset.id);
    if (view === "history") {
      void refreshConversations();
      void refreshDashboards();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [view, dataset?.id]);

  async function loadDashboard(datasetId: number) {
    setDashLoading(true);
    try {
      const res = await api.dashboard(datasetId, "light");
      setDashCharts(res.charts);
      setSavedDashboards(await api.listDashboards());
    } catch (e) {
      notify("err", errMsg(e));
    } finally {
      setDashLoading(false);
    }
  }

  function resetSession() {
    setThreadId(makeThreadId());
    setConversationId(null);
    setMessages([]);
    setDashCharts([]);
  }

  function handleAuthenticated(nextUser: AuthUser) {
    resetWorkspace();
    setUser(nextUser);
  }

  async function handleSignOut() {
    try {
      await api.logout();
    } catch {
      /* the token may already be gone; signing out locally is enough */
    }
    clearSession();
    resetWorkspace();
    setUser(null);
    setLoading(true);
  }

  async function handleSelectDataset(id: number) {
    if (busy) return;
    setBusy("Loading dataset…");
    try {
      await loadDataset(id);
      resetSession();
      notify("ok", "Dataset loaded.");
    } catch (e) {
      notify("err", errMsg(e));
    } finally {
      setBusy("");
    }
  }

  async function handleUpload(file: File) {
    setBusy("Uploading and preparing data…");
    try {
      const detail = await api.uploadDataset(file, uploadMode);
      setDataset(detail);
      setDatasets(await api.listDatasets());
      resetSession();
      setPreview(null);
      setConfig(emptyConfig());
      setView("chat");
      notify("ok", `Loaded ${detail.name}.`);
    } catch (e) {
      notify("err", errMsg(e));
    } finally {
      setBusy("");
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  async function handleLoadSample() {
    setBusy("Loading sample…");
    try {
      const detail = await api.loadSample();
      setDataset(detail);
      await refreshDatasets();
      resetSession();
      setPreview(null);
      setConfig(emptyConfig());
      setView("chat");
      notify("ok", "Sample data loaded.");
    } catch (e) {
      notify("err", errMsg(e));
    } finally {
      setBusy("");
    }
  }

  async function sendQuestion(text?: string) {
    const q = (text ?? question).trim();
    if (!q || !dataset || sending) return;
    setQuestion("");
    setMessages((m) => [...m, { role: "user", content: q }]);
    setSending(true);
    try {
      const res = await api.chat({
        dataset_id: dataset.id,
        thread_id: threadId,
        conversation_id: conversationId,
        question: q,
      });
      setConversationId(res.conversation_id);
      setMessages((m) => [...m, { role: "assistant", content: res.answer, agents: res.agents, charts: res.charts }]);
    } catch (e) {
      setMessages((m) => [...m, { role: "assistant", content: `Sorry — ${errMsg(e)}` }]);
    } finally {
      setSending(false);
    }
  }

  async function handlePreview() {
    if (!dataset) return;
    setBusy("Building preview…");
    try {
      setPreview(await api.previewCleaning(dataset.id, config));
    } catch (e) {
      notify("err", errMsg(e));
    } finally {
      setBusy("");
    }
  }

  async function handleApply() {
    if (!dataset) return;
    setBusy("Applying cleaning…");
    try {
      const res = await api.applyCleaning(dataset.id, config, conversationId);
      setDataset(res.dataset);
      await refreshDatasets();
      setPreview(null);
      setConfig(emptyConfig());
      setThreadId(makeThreadId()); // rebuild the graph against the new version
      notify("ok", `Saved as ${res.dataset.name}. ${res.changes.join(" ")}`);
    } catch (e) {
      notify("err", errMsg(e));
    } finally {
      setBusy("");
    }
  }

  async function handleSaveCopy() {
    if (!dataset) return;
    setBusy("Saving copy…");
    try {
      const res = await api.saveCleaningCopy(dataset.id, config);
      await refreshDatasets();
      notify("ok", `Saved copy: ${res.saved.name}.`);
    } catch (e) {
      notify("err", errMsg(e));
    } finally {
      setBusy("");
    }
  }

  async function handleResetOriginal() {
    if (!dataset) return;
    setBusy("Restoring original…");
    try {
      const res = await api.resetCleaning(dataset.id, conversationId);
      setDataset(res.dataset);
      setConfig(emptyConfig());
      setPreview(null);
      setThreadId(makeThreadId());
      notify("ok", "Reverted to the original dataset version.");
    } catch (e) {
      notify("err", errMsg(e));
    } finally {
      setBusy("");
    }
  }

  async function openConversation(id: number) {
    setBusy("Loading conversation…");
    try {
      const conv = await api.getConversation(id);
      await loadDataset(conv.dataset_id);
      setConversationId(conv.id);
      setThreadId(`conversation-${conv.id}`);
      setMessages(conv.messages);
      setDashCharts([]);
      setView("chat");
    } catch (e) {
      notify("err", errMsg(e));
    } finally {
      setBusy("");
    }
  }

  async function confirmDelete() {
    if (!pendingDelete) return;
    const { kind, id } = pendingDelete;
    setBusy("Deleting…");
    try {
      if (kind === "dataset") {
        await api.deleteDataset(id);
        const list = await refreshDatasets();
        if (dataset?.id === id) {
          const next = list[0]?.id;
          if (next) await loadDataset(next);
          else setDataset(null);
          resetSession();
        }
      } else if (kind === "conversation") {
        await api.deleteConversation(id);
        if (conversationId === id) resetSession();
        await refreshConversations();
      } else {
        await api.deleteDashboard(id);
        await refreshDashboards();
      }
      setPendingDelete(null);
      notify("ok", "Deleted.");
    } catch (e) {
      notify("err", errMsg(e));
    } finally {
      setBusy("");
    }
  }

  async function saveDashboard() {
    if (!dataset || dashCharts.length === 0) return;
    setBusy("Saving dashboard…");
    try {
      await api.saveDashboard(dataset.id, dashName || "Dashboard", dashCharts);
      await refreshDashboards();
      notify("ok", "Dashboard saved.");
    } catch (e) {
      notify("err", errMsg(e));
    } finally {
      setBusy("");
    }
  }

  const quality = dataset?.profile.quality_score ?? 0;
  const qualityText = quality >= 85 ? "text-success" : quality >= 60 ? "text-warning" : "text-danger";

  if (!authReady) return <AuthLoading />;
  if (!user) return <AuthView onAuthenticated={handleAuthenticated} />;

  return (
    <div className="relative z-[1] min-h-screen text-mist">
      <ToastStack toasts={toasts} onDismiss={dismissToast} />

      <div className="mx-auto flex min-h-screen max-w-[1820px]">
        {/* Sidebar */}
        <aside className="sticky top-0 hidden h-screen w-[276px] shrink-0 flex-col border-r border-lineSoft bg-surface/70 px-5 py-6 backdrop-blur-xl lg:flex">
          <div className="mb-8 flex items-center gap-3">
            <div className="relative flex h-11 w-11 items-center justify-center rounded-[14px] bg-accent-gradient text-white shadow-glow">
              <Radar size={21} strokeWidth={2.1} />
            </div>
            <div className="min-w-0">
              <p className="text-xl font-bold leading-none tracking-tight text-mist">Data Pilot</p>
              <p className="mt-1 text-[10.5px] font-semibold uppercase tracking-[0.16em] text-muted">Analytics workspace</p>
            </div>
          </div>

          <nav className="space-y-1">
            {NAV.map(({ id, label, hint, icon: Icon }) => {
              const active = view === id;
              return (
                <button key={id} onClick={() => setView(id)} className={`nav-item ${active ? "nav-item-active" : ""}`}>
                  <span className={`flex h-8 w-8 items-center justify-center rounded-lg transition ${active ? "bg-accent/[0.09] text-accent ring-1 ring-accent/10" : "bg-panel/60 text-[#8A8A99]"}`}>
                    <Icon size={16} />
                  </span>
                  <span className="min-w-0 flex-1 text-left">
                    <span className="block leading-tight">{label}</span>
                    <span className={`block text-[11px] font-normal ${active ? "text-muted" : "text-[#9A9AA8]"}`}>{hint}</span>
                  </span>
                </button>
              );
            })}
          </nav>

          <div className="mt-8">
            <p className="label">Active dataset</p>
            {dataset ? (
              <div className="panel-muted flex items-center gap-3 p-3">
                <QualityRing value={quality} size={52} label="" />
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-mist" title={dataset.name}>{dataset.name}</p>
                  <p className="mt-0.5 text-[11px] text-muted">
                    {dataset.rows.toLocaleString()} rows · {dataset.columns.length} cols
                  </p>
                  <p className="mt-0.5 text-[11px] capitalize text-plum">{dataset.mode} data</p>
                </div>
              </div>
            ) : (
              <div className="panel-muted p-3 text-xs text-muted">Upload a CSV to begin.</div>
            )}
          </div>

          <div className="mt-6 min-h-0 flex-1 overflow-auto pr-1">
            <div className="mb-2 flex items-center justify-between">
              <p className="label mb-0">Saved datasets</p>
              <span className="rounded-full bg-panel px-2 py-0.5 text-[10px] font-semibold text-muted">{datasets.length}</span>
            </div>
            <div className="space-y-1">
              {datasets.length === 0 && <p className="px-1 text-xs text-[#9A9AA8]">No saved datasets yet.</p>}
              {datasets.map((d) => {
                const active = d.id === dataset?.id;
                return (
                  <button
                    key={d.id}
                    onClick={() => handleSelectDataset(d.id)}
                    className={`flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left text-sm transition ${
                      active ? "bg-surface text-mist shadow-sm ring-1 ring-lineSoft" : "text-[#5B5B6B] hover:bg-surface/80 hover:text-mist"
                    }`}
                  >
                    <Database size={14} className="shrink-0 text-accent/70" />
                    <span className="min-w-0 flex-1 truncate">{d.name}</span>
                    <span className="shrink-0 text-[10px] uppercase tracking-wide text-[#9A9AA8]">{d.mode}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="mt-5 border-t border-lineSoft pt-4">
            <div className="flex items-center gap-2.5">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-plumSoft text-xs font-bold uppercase text-plum ring-1 ring-plum/15">
                {user.name.slice(0, 2)}
              </span>
              <div className="min-w-0 flex-1">
                <p className="truncate text-xs font-semibold text-mist" title={user.name}>{user.name}</p>
                <p className="truncate text-[11px] text-muted" title={user.email}>{user.email}</p>
              </div>
              <button
                type="button"
                onClick={() => void handleSignOut()}
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-[#9A9AA8] transition hover:bg-panel hover:text-danger focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/40"
                title="Sign out"
                aria-label="Sign out"
              >
                <LogOut size={14} />
              </button>
            </div>
            <p className="mt-3 flex items-center gap-1.5 text-[11px] leading-5 text-[#9A9AA8]">
              <Layers size={12} /> Private workspace · {API_URL.replace(/^https?:\/\//, "") || "same origin"}
            </p>
          </div>
        </aside>

        {/* Main */}
        <main className="min-w-0 flex-1 pb-24 lg:pb-0">
          <header className="sticky top-0 z-30 border-b border-lineSoft bg-surface/75 px-4 py-4 backdrop-blur-xl md:px-8">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div className="flex min-w-0 items-center gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-accent-gradient text-white shadow-glow lg:hidden">
                  <Radar size={19} />
                </div>
                <div className="min-w-0">
                  <p className="truncate text-[10.5px] font-bold uppercase tracking-[0.16em] text-plum">
                    {dataset?.subtitle || "Analytics workspace"}
                  </p>
                  <h1 className="mt-0.5 truncate text-2xl font-bold leading-tight text-mist md:text-[1.9rem]">
                    {VIEW_META[view].title}
                  </h1>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <label className="btn-secondary cursor-pointer">
                  <Upload size={15} />
                  <span className="hidden sm:inline">Upload CSV</span>
                  <input
                    ref={fileRef}
                    type="file"
                    accept=".csv"
                    className="hidden"
                    disabled={!!busy}
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) void handleUpload(f);
                    }}
                  />
                </label>
                <select value={uploadMode} onChange={(e) => setUploadMode(e.target.value)} className="input w-auto py-2 text-xs" title="Data type">
                  <option value="auto">Auto-detect</option>
                  <option value="sales">Sales data</option>
                  <option value="general">General data</option>
                </select>
                <button onClick={() => void handleLoadSample()} className="btn-primary" disabled={!!busy}>
                  <Sparkles size={15} /> <span className="hidden sm:inline">Sample</span>
                </button>
                <button
                  onClick={() => void handleSignOut()}
                  className="btn-secondary"
                  title={`Signed in as ${user.email}`}
                >
                  <LogOut size={15} />
                  <span className="hidden md:inline">Sign out</span>
                </button>
              </div>
            </div>

            {dataset && (
              <p className="mt-2 hidden text-xs text-muted md:block">{VIEW_META[view].blurb}</p>
            )}
          </header>

          <div className="px-4 py-6 md:px-8 md:py-8">
            {busy && (
              <div className="mb-5 inline-flex items-center gap-2 rounded-full border border-accent/30 bg-accent/10 px-4 py-1.5 text-xs font-medium text-accentSoft animate-fade-in">
                <Loader2 size={14} className="animate-spin" /> {busy}
              </div>
            )}

            {loading ? (
              <BootSkeleton />
            ) : !dataset ? (
              <EmptyState onSample={() => void handleLoadSample()} onUploadClick={() => fileRef.current?.click()} />
            ) : (
              <>
                <div className="stagger mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                  {dataset.kpis.map((k, i) => {
                    const Icon = KPI_ICONS[i % KPI_ICONS.length];
                    return (
                      <div key={k.label} className="panel card-hover p-5">
                        <div className="flex items-start justify-between gap-3">
                          <p className="text-[10.5px] font-semibold uppercase tracking-[0.12em] text-muted">{k.label}</p>
                          <span className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ring-1 ${KPI_TINTS[i % KPI_TINTS.length]}`}>
                            <Icon size={15} />
                          </span>
                        </div>
                        <p className="kpi-value mt-4">{k.value}</p>
                        {k.hint ? (
                          <p className="mt-1.5 text-xs font-medium text-success">{k.hint}</p>
                        ) : (
                          <p className="mt-1.5 text-[11px] text-[#9A9AA8]">Live from the active dataset</p>
                        )}
                      </div>
                    );
                  })}
                </div>

                <div key={view} className="animate-fade-up">
                  {view === "chat" && (
                    <ChatView
                      dataset={dataset}
                      messages={messages}
                      question={question}
                      setQuestion={setQuestion}
                      sending={sending}
                      onSend={(q) => void sendQuestion(q)}
                      chatEndRef={chatEndRef}
                      onNew={resetSession}
                      onOpenImage={setLightbox}
                    />
                  )}

                  {view === "dashboard" && (
                    <DashboardView
                      charts={dashCharts}
                      loading={dashLoading}
                      name={dashName}
                      setName={setDashName}
                      onRefresh={() => void loadDashboard(dataset.id)}
                      onSave={() => void saveDashboard()}
                      saved={savedDashboards}
                      onDelete={(d) => setPendingDelete({ kind: "dashboard", id: d.id, name: d.name })}
                      onOpenImage={setLightbox}
                    />
                  )}

                  {view === "cleaning" && (
                    <CleaningView
                      dataset={dataset}
                      config={config}
                      setConfig={setConfig}
                      preview={preview}
                      onPreview={() => void handlePreview()}
                      onApply={() => void handleApply()}
                      onSaveCopy={() => void handleSaveCopy()}
                      onReset={() => void handleResetOriginal()}
                      onDownload={() => dataset && void api.downloadCleaned(dataset.id, config).catch((e) => notify("err", errMsg(e)))}
                      qualityColor={qualityText}
                    />
                  )}

                  {view === "history" && (
                    <HistoryView
                      datasets={datasets}
                      conversations={conversations}
                      currentDatasetId={dataset.id}
                      onOpenDataset={(id) => void handleSelectDataset(id)}
                      onOpenConversation={(id) => void openConversation(id)}
                      onAskDelete={(item) => setPendingDelete(item)}
                    />
                  )}
                </div>
              </>
            )}
          </div>
        </main>
      </div>

      {/* Mobile bottom nav */}
      <nav className="fixed inset-x-0 bottom-0 z-40 border-t border-lineSoft bg-surface/95 px-2 py-2 backdrop-blur-xl lg:hidden">
        <div className="mx-auto flex max-w-lg items-stretch justify-between">
          {NAV.map(({ id, label, icon: Icon }) => {
            const active = view === id;
            return (
              <button
                key={id}
                onClick={() => setView(id)}
                className={`flex flex-1 flex-col items-center gap-1 rounded-xl px-2 py-1.5 text-[10px] font-semibold transition ${
                  active ? "text-accent" : "text-[#9A9AA8]"
                }`}
              >
                <span className={`flex h-9 w-9 items-center justify-center rounded-xl transition ${active ? "bg-accent/[0.08] ring-1 ring-accent/15" : ""}`}>
                  <Icon size={18} />
                </span>
                {label}
              </button>
            );
          })}
        </div>
      </nav>

      <ChartLightbox chart={lightbox} onClose={() => setLightbox(null)} />

      {pendingDelete && (
        <div className="fixed inset-0 z-[70] flex animate-fade-in items-center justify-center bg-[#191825]/40 p-4 backdrop-blur-sm">
          <div className="panel w-full max-w-md animate-scale-in p-6">
            <div className="flex items-center gap-3">
              <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-danger/10 text-danger ring-1 ring-danger/20">
                <X size={18} />
              </span>
              <h3 className="text-xl font-bold text-mist">Confirm delete</h3>
            </div>
            <p className="mt-3 text-sm leading-6 text-[#5B5B6B]">
              Delete <span className="font-medium text-mist">{pendingDelete.name}</span>? This cannot be undone.
            </p>
            <div className="mt-6 flex justify-end gap-2">
              <button className="btn-secondary" onClick={() => setPendingDelete(null)} disabled={!!busy}>Cancel</button>
              <button className="btn-danger" onClick={() => void confirmDelete()} disabled={!!busy}>
                Delete
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function AuthLoading() {
  return (
    <div className="relative z-[1] flex min-h-screen items-center justify-center px-6 text-mist">
      <div className="flex flex-col items-center gap-4 text-center">
        <span className="flex h-14 w-14 items-center justify-center rounded-[18px] bg-accent-gradient text-white shadow-glow">
          <Radar size={24} />
        </span>
        <div>
          <p className="text-lg font-bold tracking-tight">Data Pilot</p>
          <p className="mt-1 flex items-center justify-center gap-2 text-xs text-muted">
            <Loader2 size={13} className="animate-spin" /> Checking your session…
          </p>
        </div>
      </div>
    </div>
  );
}

function BootSkeleton() {
  return (
    <div className="space-y-6 animate-fade-in">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="panel p-5">
            <div className="skeleton h-3 w-24" />
            <div className="skeleton mt-4 h-8 w-32" />
          </div>
        ))}
      </div>
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
        <div className="panel min-h-[60vh] p-5">
          <div className="skeleton h-4 w-40" />
          <div className="skeleton mt-6 h-20 w-3/4" />
          <div className="skeleton ml-auto mt-4 h-16 w-2/3" />
        </div>
        <div className="panel h-64 p-5">
          <div className="skeleton h-3 w-28" />
          <div className="skeleton mt-4 h-10 w-full" />
          <div className="skeleton mt-2 h-10 w-full" />
        </div>
      </div>
      <p className="flex items-center gap-2 text-sm text-[#5B5B6B]"><Loader2 className="animate-spin text-accent" size={15} /> Loading workspace…</p>
    </div>
  );
}
