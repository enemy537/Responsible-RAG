/** Knowledge-base source and dashboard endpoints. */

import { apiRequest } from '../client';
import type {
  SourceListParams,
  SourceListResponseDTO,
  SourceResponseDTO,
  SourceUpdateRequestDTO,
  StatsResponseDTO,
} from '../types/source';

export const sourceEndpoints = {
  /** List one page of sources, filtered and sorted server-side. */
  list: (params: SourceListParams = {}) => {
    const { kb, page = 1, limit = 25, status, sourceType, q, sort, dir } = params;
    const query = new URLSearchParams({ page: String(page), limit: String(limit) });
    if (kb) query.set('kb', kb);
    if (status) query.set('status', status);
    if (sourceType) query.set('source_type', sourceType);
    if (q) query.set('q', q);
    if (sort) query.set('sort', sort);
    if (dir) query.set('dir', dir);
    return apiRequest<SourceListResponseDTO>('GET', `/admin/sources?${query}`);
  },

  /** Get a single source. */
  get: (id: string) =>
    apiRequest<SourceResponseDTO>('GET', `/admin/sources/${id}`),

  /** Update source metadata. */
  update: (id: string, body: SourceUpdateRequestDTO) =>
    apiRequest<SourceResponseDTO>('PUT', `/admin/sources/${id}`, body),

  /** Delete a source and all of its chunks. */
  delete: (id: string) =>
    apiRequest<{ status: string; source_id: string }>(
      'DELETE',
      `/admin/sources/${id}`,
    ),
};

export const dashboardEndpoints = {
  /** Aggregate platform statistics for the admin dashboard. */
  stats: () => apiRequest<StatsResponseDTO>('GET', '/admin/dashboard/stats'),
};
