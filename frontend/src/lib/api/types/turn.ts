/** Admin turn-review DTOs (GET /admin/turns, GET /admin/turns/{message_id}). */

export type TurnFlag =
  | 'declined'
  | 'citations_removed'
  | 'unverified'
  | 'truncated'
  | 'fallback_used'
  | 'output_replaced'
  | 'error';

export const TURN_FLAGS: TurnFlag[] = [
  'declined',
  'citations_removed',
  'unverified',
  'truncated',
  'fallback_used',
  'output_replaced',
  'error',
];

export interface TurnSummaryDTO {
  message_id: string;
  conversation_id: string;
  /** UUID, never an email. */
  user_id: string;
  created_at: string;
  /** Informational: admins always see content; consent gates the research export only. */
  research_data_consent: boolean;
  question: string;
  answer: string;
  intent: 'question' | 'meta' | 'smalltalk';
  flags: string[];
  models: { router: string; answer: string; fallback_used: boolean };
  tokens_in: number;
  tokens_out: number;
  latency_ms: { total: number; route?: number; retrieve?: number; answer?: number };
  retrieved_count: number;
  cited_count: number;
  dropped: number;
}

export interface TurnChunkDTO {
  /** The [n] the answer uses to cite this chunk. */
  number: number;
  source_id: string;
  title: string;
  dense_score: number;
  rerank_score: number | null;
  cited: boolean;
  text: string;
}

export interface TurnGuardrailsDTO {
  declined: boolean;
  citations_removed: boolean;
  unverified: boolean;
  truncated: boolean;
  fallback_used: boolean;
  output_replaced: boolean;
  error_code: string | null;
}

/** Demographic profile; present only when the user gave research-data consent. */
export interface TurnProfileDTO {
  profile_mode: string | null;
  age_range: string | null;
  gender_identity: string | null;
  pronouns: string | null;
  primary_language: string | null;
  disability: string | null;
  immigration_status: string | null;
  indigenous_identity: string | null;
  education_level: string | null;
  literacy_comfort_ai: string | null;
}

export interface TurnDetailDTO extends TurnSummaryDTO {
  search_query: string;
  profile: TurnProfileDTO | null;
  retrieved: TurnChunkDTO[];
  guardrails: TurnGuardrailsDTO;
  rating?: 'up' | 'down' | null;
}

export interface TurnListResponseDTO {
  turns: TurnSummaryDTO[];
  next_cursor: string | null;
  limit: number;
}

export interface TurnListParams {
  cursor?: string | null;
  limit?: number;
  dateFrom?: string;
  dateTo?: string;
  flag?: string;
  sourceId?: string;
  model?: string;
  userId?: string;
}

export interface FeedbackItemDTO {
  feedback_id: string;
  user_id?: string | null;
  feedback_type: string;
  rating?: number | string | null;
  subject?: string | null;
  message?: string | null;
  comment?: string | null;
  conversation_id?: string | null;
  message_id?: string | null;
  created_at: string;
}

export interface FeedbackListResponseDTO {
  feedback: FeedbackItemDTO[];
  next_cursor: string | null;
  limit: number;
}

/** GET /admin/turns/summary: exact counts over the date range. */
export interface TurnSummaryCountsDTO {
  total: number;
  flagged: number;
  by_flag: Partial<Record<string, number>>;
}
