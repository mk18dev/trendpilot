export interface Counts {
  [key: string]: number;
}

export interface Metric {
  views?: number;
  likes?: number;
  score?: number;
  stars?: number;
  votes?: number;
  engagement?: number;
  shares?: number;
  comments?: number;
}

export interface FeedItem {
  author?: string;
  text?: string;
  url?: string;
  age?: number;
  metrics?: Metric;
  fa?: boolean;
  tr?: string;
}

export interface Evidence {
  platform: string;
  author?: string;
  url?: string;
  title?: string;
  engagement?: number;
  age_hours?: number;
  /** The post's own sentence, as collected. */
  excerpt?: string;
  /** ISO timestamp of the post, empty when the source gave no date. */
  published_at?: string;
}

export interface Idea {
  id?: number | null;
  topic_key?: string;
  topic_fa?: string;
  platform?: string;
  format?: string;
  hook?: string;
  angle?: string;
  why?: string;
  title?: string;
  confidence?: string;
  score?: number;
  sources?: string[];
  /** Where the idea came from: llm, template or engine. */
  source?: string;
  /** The cited post this idea stands on, so one hook can be checked alone. */
  source_url?: string;
  source_platform?: string;
  source_title?: string;
  /** The source post's own sentence and its publication date. */
  source_quote?: string;
  source_published_at?: string;
}

export interface Topic {
  key: string;
  fa?: string;
  label?: string;
  keywords?: string[];
  platforms?: string[];
  post_count?: number;
  score?: number;
  lift?: number;
  evidence?: Evidence[];
  ideas?: Idea[];
}

export interface Calibration {
  samples?: number;
  median?: number;
  median_rate?: number;
  metric?: string;
}

export interface Engine {
  confidence?: string;
  feedback_samples?: number;
  ideas_backend?: string;
  calibration?: Calibration;
  ratings?: { total?: number };
}

export interface Freshness {
  sources?: number;
  fresh?: number;
  stale?: number;
  degraded?: number;
  blocked?: number;
  newest_age_hours?: number | null;
  oldest_age_hours?: number | null;
}

export interface Stats {
  items_window?: number;
  clusters?: number;
  topics?: number;
  ideas?: number;
}

export interface Digest {
  date?: string;
  date_label?: string;
  language?: string;
  generated_at?: number;
  run_id?: string;
  stats?: Stats;
  engine?: Engine;
  freshness?: Freshness;
  sources?: SourceRow[];
  topics?: Topic[];
  ideas?: Idea[];
  picks?: Idea[];
}

export interface SourceRow {
  key: string;
  label?: string;
  kind?: string;
  status: string;
  enabled?: number;
  newest_age_hours?: number | null;
  fresh?: boolean;
  last_error?: string | null;
  failures?: number;
}

export interface Angle {
  id?: number | null;
  hook?: string;
  angle?: string;
  why_now?: string;
  platform?: string;
  format?: string;
  stance?: string;
  heat?: number;
}

export interface CuratedTopic {
  key?: string;
  label?: string;
  fa?: string;
  keywords?: string[];
  angles?: Angle[];
}

export interface Content {
  topics?: CuratedTopic[];
  translations?: Record<string, { fa?: string } | string>;
}

export interface LlmConfig {
  // The published health file no longer describes the backend: it only says
  // whether the studio is on. An old snapshot that still carries base_url is
  // honoured, because the browser needs one endpoint to call.
  base_url?: string;
  model?: string;
  studio?: boolean;
}

export interface Health {
  ok?: boolean;
  version?: string;
  llm?: boolean;
  llm_config?: LlmConfig;
  run?: { ok?: boolean; digest?: string; static?: boolean };
  counts?: Counts;
}

export interface FeedsResponse {
  ok?: boolean;
  counts?: Counts;
  feeds?: { key: string; count: number }[];
}

export interface FeedResponse {
  ok?: boolean;
  key?: string;
  count?: number;
  items?: FeedItem[];
}

export interface RatingRow {
  idea_id: number | null;
  topic_key: string;
  platform: string;
  format: string;
  verdict: number;
  created_at: number;
}

export interface PerformanceRow {
  platform: string;
  posted_at: number;
  impressions: number;
  likes: number;
  comments: number;
  shares: number;
  note: string;
}

export interface SourceSelection {
  key: string;
  angleIndex: number;
  label: string;
  hook: string;
  angle: string;
  why: string;
  platform: string;
  topicKey: string | null;
  quote: string;
  author: string;
  url: string;
}
