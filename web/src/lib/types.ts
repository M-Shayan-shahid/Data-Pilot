export type AuthUser = {
  id: number;
  email: string;
  name: string;
  created_at: string;
};

export type AuthResponse = { token: string; user: AuthUser };

export type DatasetSummary = {
  id: number;
  name: string;
  rows: number;
  mode: "sales" | "general";
  created_at: string;
  last_used: string;
  label?: string;
  parent_id?: number | null;
};

export type Version = {
  id: number;
  name: string;
  label: string;
  rows: number;
  created_at: string;
};

export type Preview = { columns: string[]; rows: (string | number | null)[][] };

export type ProfileColumn = {
  column: string;
  dtype: string;
  kind: "numeric" | "numeric_text" | "datetime" | "datetime_text" | "text" | "boolean" | "empty";
  missing: number;
  missing_pct: number;
  unique: number;
  sample: string;
  issue: string;
  suggested: string;
  numeric_parse_invalid: number;
  date_parse_invalid: number;
};

export type Profile = {
  rows: number;
  columns: number;
  duplicate_rows: number;
  missing_cells: number;
  missing_pct: number;
  quality_score: number;
  issue_columns: number;
  required_missing: string[];
  column_report: ProfileColumn[];
};

export type ColumnMeta = {
  name: string;
  kind: ProfileColumn["kind"];
  dtype: string;
  missing: number;
  fill_options: { value: string; label: string }[];
  type_options: { value: string; label: string }[];
};

export type Kpi = { label: string; value: string; hint?: string };
export type Suggestion = { label: string; question: string };

export type DatasetDetail = DatasetSummary & {
  columns: string[];
  mapping: Record<string, string> | null;
  root_id: number;
  versions: Version[];
  preview: Preview;
  profile: Profile;
  columns_meta: ColumnMeta[];
  kpis: Kpi[];
  subtitle: string;
  suggestions: Suggestion[];
};

export type ChartImage = { name?: string; title?: string; data_url: string };

export type ChatMessage = {
  role: "user" | "assistant";
  content: string;
  agents?: string[];
  charts?: ChartImage[];
};

export type ConversationSummary = {
  id: number;
  title: string;
  created_at: string;
  updated_at: string;
  dataset_name: string;
  dataset_id: number;
};

export type ConversationDetail = {
  id: number;
  title: string;
  dataset_id: number;
  messages: ChatMessage[];
};

export type DashboardSummary = {
  id: number;
  name: string;
  created_at: string;
  dataset_name: string;
  chart_count: number;
  charts: ChartImage[];
};

export type CleaningPreview = {
  before: { rows: number; columns: number; missing_cells: number };
  after: { rows: number; columns: number; missing_cells: number };
  changes: string[];
  preview: Preview;
  csv_data_url: string;
};

export type CleaningConfig = {
  trim_text: boolean;
  empty_to_missing: boolean;
  remove_duplicates: boolean;
  rename_columns: Record<string, string>;
  missing_actions: Record<string, string>;
  custom_fill_values: Record<string, string>;
  type_conversions: Record<string, string>;
  outlier_columns: string[];
  outlier_action: "none" | "cap" | "remove";
};
