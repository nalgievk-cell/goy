export type ChannelCategory = 'primary' | 'adjacent' | 'periodic' | 'rejected';

export type ChannelLanguage = 'RU' | 'EN' | 'MULTI' | 'OTHER';

export type SortOption = 'relevance' | 'subscribers' | 'last_post' | 'discovered';

export interface ClassificationSignal {
  label: string;
  score: number;
  max: number;
}

export interface ClassificationDetail {
  matched_terms: string[];
  topic_post_share: number;
  total_posts_analyzed: number;
  signals: ClassificationSignal[];
  llm_summary: string;
}

export interface ChannelPost {
  id: number;
  date: string;
  text: string;
}

export interface Channel {
  id: number;
  username: string;
  title: string;
  description: string;
  subscribers: number;
  category: ChannelCategory;
  previous_category?: Exclude<ChannelCategory, 'rejected'>;
  relevance_score: number;
  relevance_reason: string;
  language: ChannelLanguage;
  posts_analyzed: number;
  last_post_at: string;
  discovered_at: string;
  last_checked: string;
  source: string;
  run_id: number;
  is_archived: boolean;
  classification_json: ClassificationDetail;
  recent_posts: ChannelPost[];
}

export interface SearchRun {
  id: number;
  mode: 'quick_test' | 'group' | 'seed';
  query_group: string | null;
  language_filter: 'ALL' | 'RU' | 'EN';
  seed_channel: string | null;
  status: 'running' | 'paused' | 'interrupted' | 'failed' | 'completed';
  total_queries: number;
  processed_queries: number;
  current_query: string;
  results_found: number;
  unique_channels: number;
  new_channels: number;
  updated_channels: number;
  duplicates: number;
  rejected: number;
  flood_wait_until: string | null;
  started_at: string;
  finished_at: string | null;
}

export interface QueryGroup {
  id: string;
  label: string;
  query_count: number;
  sample_queries: string[];
}

export interface StatsResponse {
  activeCount: number;
  totalCount: number;
  archivedCount: number;
  categoryStats: {
    category: Exclude<ChannelCategory, 'rejected'>;
    label: string;
    count: number;
  }[];
  languageStats: {
    language: ChannelLanguage;
    count: number;
  }[];
  topChannels: Channel[];
  recentRuns: SearchRun[];
}

export interface SettingsState {
  telethonConnected: boolean;
  telethonAccount: string;
  telethonPhoneMasked: string;
  sessionFile: string;
  llmEnabled: boolean;
  llmProvider: string;
  queryLimit: number;
  floodWaitPolicy: string;
  ownerId: string;
  telegramAuthVerified: boolean;
  isTelegramEnv: boolean;
}
