/** Admin turn-review and feedback endpoints. */

import { apiRequest } from '../client';
import type {
  FeedbackListResponseDTO,
  TurnDetailDTO,
  TurnListParams,
  TurnListResponseDTO,
  TurnSummaryCountsDTO,
} from '../types/turn';

export const turnEndpoints = {
  /** One page of turns, newest first. */
  list: (params: TurnListParams = {}) => {
    const { cursor, limit = 20, dateFrom, dateTo, flag, sourceId, model, userId } = params;
    const q = new URLSearchParams({ limit: String(limit) });
    if (cursor) q.set('cursor', cursor);
    if (dateFrom) q.set('date_from', dateFrom);
    if (dateTo) q.set('date_to', dateTo);
    if (flag) q.set('flag', flag);
    if (sourceId) q.set('source_id', sourceId);
    if (model) q.set('model', model);
    if (userId) q.set('user_id', userId);
    return apiRequest<TurnListResponseDTO>('GET', `/admin/turns?${q}`);
  },

  /** Exact counts over every turn in the range (dashboard). */
  summary: ({ dateFrom, dateTo }: { dateFrom?: string; dateTo?: string } = {}) => {
    const q = new URLSearchParams();
    if (dateFrom) q.set('date_from', dateFrom);
    if (dateTo) q.set('date_to', dateTo);
    return apiRequest<TurnSummaryCountsDTO>('GET', `/admin/turns/summary?${q}`);
  },

  /** One turn with retrieved chunks and guardrails. */
  get: (messageId: string) =>
    apiRequest<TurnDetailDTO>('GET', `/admin/turns/${encodeURIComponent(messageId)}`),
};

export const adminFeedbackEndpoints = {
  /** One page of user feedback, newest first. */
  list: ({ cursor, limit = 50 }: { cursor?: string | null; limit?: number } = {}) => {
    const q = new URLSearchParams({ limit: String(limit) });
    if (cursor) q.set('cursor', cursor);
    return apiRequest<FeedbackListResponseDTO>('GET', `/admin/feedback?${q}`);
  },
};
