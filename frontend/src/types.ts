export type AppScreen = 'hub' | 'wizard' | 'workbench';
export type CanvasTab = 'decision' | 'voice' | 'evidence';
export type RightDrawerKind = null | 'evidence' | 'calibration' | 'copilot' | 'export';
export type RefineSection = 'personas' | 'swot' | 'competitors' | 'differentiated_strategy';

export interface GroupStat {
  group_key?: string;
  name: string;
  n: number;
  pos: number;
  neg: number;
  neu: number;
  pos_pct: number;
  neg_pct: number;
  neu_pct: number;
  mean: number;
  median: number;
}

export interface PainpointQuote {
  evidence_code: string;
  author: string;
  likes: number;
  label: string;
  sample_group: string;
  text: string;
}

export interface PainpointStat {
  category: string;
  mentions: number;
  share_all_pct: number;
  share_of_mentions_pct: number;
  avg_likes: number;
  median_likes: number;
  max_likes: number;
  neg_mentions: number;
  neg_share_pct: number;
  sample_quotes: PainpointQuote[];
}

export interface ProjectMetrics {
  n_total: number;
  n_active: number;
  exclude_promo_active: boolean;
  threshold: number;
  question_deweight_active: boolean;
  overall: GroupStat;
  brand_organic: GroupStat;
  promo_suspect: GroupStat;
  category_ref: GroupStat;
  by_sample_group: GroupStat[];
  by_platform: GroupStat[];
  by_source: GroupStat[];
  score_histogram: { bin_start: number; bin_end: number; count: number }[];
  within_02_pct: number;
  painpoints_all: PainpointStat[];
  painpoints_brand_organic: PainpointStat[];
  likes_sum: number;
  top1_likes: number;
  likes_ge50: number;
  question_adjusted_count: number;
  human_reviewed_count: number;
}

export interface AnalysisConfig {
  threshold: number;
  question_deweight: boolean;
  question_factor: number;
  exclude_promo: boolean;
  pos_lexicon: Record<string, number>;
  neg_lexicon: Record<string, number>;
  topic_lexicon: Record<string, string[]>;
}

export interface StrategyKPI {
  label: string;
  value: string;
  delta: string;
  sample: string;
  tone: 'signal' | 'risk' | 'ok' | 'neutral';
  evidence_id?: string;
}

export interface PersonaItem {
  code: string;
  name: string;
  source_scope: string;
  source_group?: string;
  demographics: string;
  jtbd: string;
  pain_points: string[];
  channels: string[];
  evidence_ids: string[];
}

export interface SwotEntry {
  title: string;
  detail: string;
  evidence_ids: string[];
}

export interface CompetitorItem {
  name: string;
  positioning: string;
  specs: string;
  gap: string;
  evidence_ids: string[];
}

export interface StrategyAction {
  channel: string;
  action: string;
  kpi: string;
  evidence_ids: string[];
}

export interface StrategyData {
  executive_kpis?: StrategyKPI[];
  personas?: PersonaItem[];
  swot?: {
    S?: SwotEntry[];
    W?: SwotEntry[];
    O?: SwotEntry[];
    T?: SwotEntry[];
    cross_strategies?: { SO?: string; ST?: string; WO?: string; WT?: string };
  };
  competitors?: CompetitorItem[];
  differentiated_strategy?: {
    headline?: string;
    subheadline?: string;
    target_audience?: string;
    excluded_route?: string;
    summary?: string;
    actions?: StrategyAction[];
  };
  unverified_facts?: string[];
}

export interface ProjectSummary {
  id: string;
  session_id: string;
  name: string;
  category: string;
  brand_name: string;
  description: string;
  is_template: boolean;
  analysis_config: AnalysisConfig;
  metrics: ProjectMetrics;
  strategy: StrategyData;
  created_at: string;
  updated_at: string;
}

export interface ReportMeta {
  id: string;
  code: string;
  filename: string;
  institution: string;
  title: string;
  publish_date: string;
  page_count: number;
  report_nature: string;
  extract_note: string;
  readable_ratio: number;
}

export interface ReportClaim {
  id: string;
  report_id: string | null;
  evidence_code: string;
  institution: string;
  page_no: number;
  claim_type: 'fact' | 'estimate' | 'forecast';
  topic: string;
  text: string;
  dedup_group: string;
  is_primary: number;
  conflict_note: string;
  errata_original: string;
  errata_corrected: string;
}

export interface CommentSource {
  id: string;
  name: string;
  platform: string;
  sample_group: 'brand_organic' | 'promo_suspect' | 'category_ref';
  source_url: string;
  raw_count: number;
  valid_count: number;
  short_reply_pct: number;
  promo_warning: number;
}

export interface CommentItem {
  id: string;
  source_id: string;
  source_name?: string;
  evidence_code: string;
  platform: string;
  level: string;
  author: string;
  date: string;
  region: string;
  likes: number;
  text: string;
  sample_group: 'brand_organic' | 'promo_suspect' | 'category_ref';
  snownlp_score: number;
  base_score: number;
  final_score: number;
  final_label: '正' | '中' | '负';
  method: string;
  lex_hits: string;
  question_adjusted: boolean;
  topics: string[];
  human_label: string | null;
  human_note: string;
  human_reviewed_at: string | null;
}

export interface CalibrationWarning {
  id: string;
  rule_code: string;
  severity: 'high' | 'medium' | 'info';
  title: string;
  detail: string;
  evidence_refs: string[];
  acknowledged: boolean;
}

export interface ToolCallLog {
  name: string;
  status: 'running' | 'done' | 'error';
  summary: string;
  args?: Record<string, unknown>;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  tool_calls: ToolCallLog[];
  created_at: string;
}

export interface ProjectBundle {
  project: ProjectSummary;
  reports: ReportMeta[];
  claims: ReportClaim[];
  comment_sources: CommentSource[];
  warnings: CalibrationWarning[];
  chats: ChatMessage[];
  reviewed_comments: CommentItem[];
}

export interface EvidenceResolution {
  kind: 'report_claim' | 'report_page' | 'comment';
  evidence_code: string;
  claim?: ReportClaim;
  report?: ReportMeta;
  page_no?: number;
  page_text?: string;
  claims?: ReportClaim[];
  comment?: CommentItem;
}

export interface LLMPreset {
  id: string;
  name: string;
  base_url: string;
  default_model: string;
  note: string;
}

export interface LLMConfigStatus {
  active: {
    tier: 'byok' | 'hosted' | 'offline';
    model: string;
    base_url: string;
    quota_used: number;
    quota_limit: number;
    note: string;
  };
  presets: LLMPreset[];
  category_presets: string[];
  retention_days?: number;
}

export interface ByokConfig {
  base_url: string;
  api_key: string;
  model: string;
}

export interface DemoPackMeta {
  id: string;
  name: string;
  brand_name: string;
  category: string;
  badge: string;
  tagline: string;
  highlights: string[];
  report_pages: number;
  comment_count: number;
  source_count: number;
}

export interface AutoIngestItem {
  kind: 'report' | 'comments' | 'error';
  id?: string;
  code?: string;
  name: string;
  platform?: string;
  sample_group?: 'brand_organic' | 'promo_suspect' | 'category_ref';
  count?: number;
  page_count?: number;
  claims_extracted?: number;
  short_reply_pct?: number;
  promo_warning?: boolean;
  reason: string;
}

export interface AutopilotStep {
  step: number;
  key: string;
  title: string;
  status: 'pending' | 'running' | 'done' | 'error';
  summary?: string;
}
