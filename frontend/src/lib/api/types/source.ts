/** Knowledge-base source DTOs. */

import type { KnowledgeBase } from '../../knowledgeBase';

export interface SourceResponseDTO {
  id: string;
  title: string;
  source_type: string;
  authors: string[];
  publication_date: string | null;
  publisher: string | null;
  url: string;
  doi: string | null;
  language: string | null;
  description: string | null;
  tags: string[];
  content_sensitivity: string;
  internal_notes: string | null;
  /** Which knowledge base the source belongs to. */
  kb: KnowledgeBase;
  status: 'uploading' | 'processing' | 'transcribing' | 'indexed' | 'error';
  error_message: string | null;
  chunk_count: number;
  /** Reference to the original file. The raw file itself is not kept after ingestion. */
  original_filename?: string | null;
  size_bytes?: number | null;
  sha256?: string | null;
}

/** One page of the source list; ``total`` counts every match of the filters. */
export interface SourceListResponseDTO {
  sources: SourceResponseDTO[];
  total: number;
  page: number;
  limit: number;
}

/** Fields the source list can be sorted by (validated by the API). */
export type SourceSortField =
  | 'title'
  | 'source_type'
  | 'publication_date'
  | 'status'
  | 'chunk_count';

/** Query for one page of the source list; filtering happens server-side. */
export interface SourceListParams {
  /** Knowledge base to list (server default: chat). */
  kb?: KnowledgeBase;
  /** 1-based page number. */
  page?: number;
  limit?: number;
  status?: string;
  sourceType?: string;
  /** Free-text search over titles and authors. */
  q?: string;
  sort?: SourceSortField;
  dir?: 'asc' | 'desc';
}

export interface SourceUpdateRequestDTO {
  title?: string;
  authors?: string[];
  publication_date?: string | null;
  publisher?: string | null;
  url?: string | null;
  doi?: string | null;
  language?: string | null;
  description?: string | null;
  tags?: string[];
  content_sensitivity?: string;
  internal_notes?: string | null;
}

export interface StatsResponseDTO {
  total_sources: number;
  indexed_sources: number;
  processing_sources: number;
  error_sources: number;
  incomplete_metadata: number;
  /** Sources in the profile knowledge base (total_sources counts the chat one). */
  profile_sources: number;
  /** Whether the embedding API is in cooldown (quota exceeded). */
  embedding_cooldown_active: boolean;
  /** Seconds remaining in the current cooldown (0 if none). */
  embedding_cooldown_remaining_seconds: number;
  /** Number of unresolved system alerts. */
  unresolved_alerts: number;
  /** Count of sources per source_type (e.g. { pdf: 40, webpage: 12 }). */
  sources_by_type: Record<string, number>;
}
