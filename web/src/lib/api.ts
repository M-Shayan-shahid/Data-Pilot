import type {
  AuthResponse,
  AuthUser,
  CleaningConfig,
  CleaningPreview,
  ConversationDetail,
  ConversationSummary,
  DashboardSummary,
  DatasetDetail,
  DatasetSummary,
  ChartImage,
} from "./types";
import { clearSession, getToken } from "./auth";

// "same-origin" is used by the single-container deployment: FastAPI serves the
// exported Next.js app and the /api routes from the same host.
const configuredApiUrl = process.env.NEXT_PUBLIC_API_URL;

export const API_URL =
  configuredApiUrl === "same-origin" ? "" : configuredApiUrl || "http://127.0.0.1:8000";

function authHeaders(): Record<string, string> {
  const token = getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

function handleUnauthorized(path: string, status: number) {
  if (status !== 401 || path.startsWith("/api/auth/")) return;
  clearSession();
  if (typeof window !== "undefined") window.dispatchEvent(new Event("dp:unauthorized"));
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    cache: "no-store",
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...authHeaders(),
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    handleUnauthorized(path, res.status);
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (typeof data?.detail === "string") detail = data.detail;
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  return text ? (JSON.parse(text) as T) : (undefined as T);
}

export const api = {
  signup: (email: string, name: string, password: string) =>
    request<AuthResponse>("/api/auth/signup", {
      method: "POST",
      body: JSON.stringify({ email, name, password }),
    }),
  login: (email: string, password: string) =>
    request<AuthResponse>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  logout: () => request<{ ok: boolean }>("/api/auth/logout", { method: "POST" }),
  me: () => request<{ user: AuthUser }>("/api/auth/me"),

  bootstrap: () => request<{ sample_id: number | null; datasets: DatasetSummary[] }>("/api/bootstrap"),
  listDatasets: () => request<DatasetSummary[]>("/api/datasets"),
  getDataset: (id: number) => request<DatasetDetail>(`/api/datasets/${id}`),
  loadSample: () => request<DatasetDetail>("/api/datasets/sample", { method: "POST" }),
  uploadDataset: async (file: File, mode: string, mapping?: Record<string, string>) => {
    const form = new FormData();
    form.append("file", file);
    form.append("name", file.name);
    form.append("mode", mode);
    if (mapping && Object.keys(mapping).length) form.append("mapping", JSON.stringify(mapping));
    return request<DatasetDetail>("/api/datasets", { method: "POST", body: form });
  },
  deleteDataset: (id: number) => request<{ ok: boolean }>(`/api/datasets/${id}`, { method: "DELETE" }),

  previewCleaning: (dataset_id: number, config: Partial<CleaningConfig>) =>
    request<CleaningPreview>("/api/cleaning/preview", { method: "POST", body: JSON.stringify({ dataset_id, config }) }),
  applyCleaning: (dataset_id: number, config: Partial<CleaningConfig>, conversation_id?: number | null) =>
    request<{ saved: DatasetSummary; changes: string[]; dataset: DatasetDetail }>("/api/cleaning/apply", {
      method: "POST",
      body: JSON.stringify({ dataset_id, config, conversation_id: conversation_id ?? null }),
    }),
  saveCleaningCopy: (dataset_id: number, config: Partial<CleaningConfig>) =>
    request<{ saved: DatasetSummary; changes: string[] }>("/api/cleaning/save-copy", {
      method: "POST",
      body: JSON.stringify({ dataset_id, config }),
    }),
  resetCleaning: (dataset_id: number, conversation_id?: number | null) =>
    request<{ dataset: DatasetDetail }>("/api/cleaning/reset", {
      method: "POST",
      body: JSON.stringify({ dataset_id, conversation_id: conversation_id ?? null }),
    }),
  downloadCleaned: async (dataset_id: number, config: Partial<CleaningConfig>) => {
    const res = await fetch(`${API_URL}/api/cleaning/download`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({ dataset_id, config }),
    });
    if (!res.ok) {
      handleUnauthorized("/api/cleaning/download", res.status);
      throw new Error("Could not download the cleaned file.");
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "cleaned_data.csv";
    a.click();
    URL.revokeObjectURL(url);
  },

  dashboard: (datasetId: number, theme = "light") =>
    request<{ charts: ChartImage[] }>(`/api/dashboard/${datasetId}?theme=${encodeURIComponent(theme)}`),
  listDashboards: () => request<DashboardSummary[]>("/api/dashboards"),
  saveDashboard: (dataset_id: number, name: string, charts: ChartImage[]) =>
    request<{ id: number; charts: number }>("/api/dashboards", { method: "POST", body: JSON.stringify({ dataset_id, name, charts }) }),
  deleteDashboard: (id: number) => request<{ ok: boolean }>(`/api/dashboards/${id}`, { method: "DELETE" }),

  listConversations: () => request<ConversationSummary[]>("/api/conversations"),
  getConversation: (id: number) => request<ConversationDetail>(`/api/conversations/${id}`),
  deleteConversation: (id: number) => request<{ ok: boolean }>(`/api/conversations/${id}`, { method: "DELETE" }),

  chat: (payload: { dataset_id: number; thread_id: string; conversation_id: number | null; question: string }) =>
    request<{ conversation_id: number; answer: string; agents: string[]; charts: ChartImage[] }>("/api/chat", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
