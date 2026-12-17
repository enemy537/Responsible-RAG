'use client';

import { useState, useEffect, useCallback, useRef } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Plus, Loader2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { AdminShell } from '@/components/layout/AdminShell';
import { AdminGuard } from '@/components/AuthGuard';
import { SourceTable } from '@/components/admin/SourceTable';
import { api, type SourceResponseDTO, type SourceSortField } from '@/lib/api';
import { toErrorMessage } from '@/lib/errors';
import { KNOWLEDGE_BASES, KB_LABEL, KB_DESCRIPTION, parseKb, type KnowledgeBase } from '@/lib/knowledgeBase';
import { cn } from '@/lib/utils';

// Page sizes offered in the table's "rows per page" selector.
// The page size is user-selectable; these are the available choices,
// not a hard cap on what can be displayed.
const PAGE_SIZE_OPTIONS = [10, 25, 50, 100] as const;
const DEFAULT_PAGE_SIZE = 25;

export default function SourcesLibraryPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const kb = parseKb(searchParams.get('kb'));
  const [sources, setSources] = useState<SourceResponseDTO[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Server-driven pagination + filters (single source of truth: the API)
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE);
  const [total, setTotal] = useState(0);
  const [q, setQ] = useState('');
  const [debouncedQ, setDebouncedQ] = useState('');
  const [typeFilter, setTypeFilter] = useState('all');
  const [sortField, setSortField] = useState<SourceSortField>('publication_date');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc');
  const pollingRef = useRef<ReturnType<typeof setInterval> | null>(null);
  // Always points at the latest loadSources so the polling interval never
  // calls a stale closure (e.g. one bound to a previous page).
  const loadSourcesRef = useRef<() => Promise<void>>(async () => {});
  // Monotonic sequence: responses from an older request are ignored so an
  // in-flight poll can't overwrite data for a page the user just navigated to.
  const requestSeqRef = useRef(0);

  // Debounce the search box so we don't fire a request per keystroke.
  useEffect(() => {
    const t = setTimeout(() => setDebouncedQ(q), 300);
    return () => clearTimeout(t);
  }, [q]);

  const loadSources = useCallback(async () => {
    const seq = ++requestSeqRef.current;
    setError(null);
    try {
      const data = await api.sources.list({
        kb,
        page,
        limit: pageSize,
        q: debouncedQ.trim() || undefined,
        sourceType: typeFilter === 'all' ? undefined : typeFilter,
        sort: sortField,
        dir: sortDir,
      });
      if (seq !== requestSeqRef.current) return; // stale response — ignore
      setSources(data.sources);
      setTotal(data.total);
    } catch (err) {
      if (seq !== requestSeqRef.current) return;
      setError(toErrorMessage(err, 'Failed to load sources'));
    } finally {
      if (seq === requestSeqRef.current) setLoading(false);
    }
  }, [kb, page, pageSize, debouncedQ, typeFilter, sortField, sortDir]);

  // Keep the ref pointing at the latest loadSources so the polling
  // interval never calls a stale closure (e.g. from a previous page).
  useEffect(() => {
    loadSourcesRef.current = loadSources;
  }, [loadSources]);

  // Fetch whenever page / page-size / filters / sort change.
  useEffect(() => {
    loadSources();
  }, [loadSources]);

  const hasMore = page * pageSize < total;

  const resetPaging = () => setPage(1);

  // Poll while any source on the current page is processing. The interval
  // always calls the *latest* loadSources (via ref) so polling keeps using
  // the page the user is currently viewing.
  useEffect(() => {
    const hasProcessing = sources.some((s) => ['uploading', 'processing', 'transcribing'].includes(s.status));
    if (hasProcessing && !pollingRef.current) {
      pollingRef.current = setInterval(() => loadSourcesRef.current(), 3000);
    } else if (!hasProcessing && pollingRef.current) {
      clearInterval(pollingRef.current);
      pollingRef.current = null;
    }
  }, [sources]);

  // Clean up the poll interval when leaving the page.
  useEffect(() => {
    return () => {
      if (pollingRef.current) clearInterval(pollingRef.current);
      pollingRef.current = null;
    };
  }, []);

  const handleKbChange = (next: KnowledgeBase) => {
    if (next === kb) return;
    setSearchParams(next === 'rag' ? {} : { kb: next });
    setSources([]);
    setTotal(0);
    setLoading(true);
    setPage(1);
    setQ('');
    setDebouncedQ('');
    setTypeFilter('all');
    setSortField('publication_date');
    setSortDir('desc');
  };

  const handleTabKeyDown = (e: React.KeyboardEvent, index: number) => {
    const last = KNOWLEDGE_BASES.length - 1;
    let target = -1;
    if (e.key === 'ArrowRight' || e.key === 'ArrowDown') target = index === last ? 0 : index + 1;
    else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') target = index === 0 ? last : index - 1;
    else if (e.key === 'Home') target = 0;
    else if (e.key === 'End') target = last;
    if (target < 0) return;
    e.preventDefault();
    handleKbChange(KNOWLEDGE_BASES[target]);
    document.getElementById(`kb-tab-${KNOWLEDGE_BASES[target]}`)?.focus();
  };

  const handleSearchChange = (value: string) => {
    setQ(value);
    resetPaging();
  };

  const handleTypeFilterChange = (value: string) => {
    setTypeFilter(value);
    resetPaging();
  };

  const handleSortChange = (field: SourceSortField) => {
    if (sortField === field) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortField(field);
      setSortDir('asc');
    }
    resetPaging();
  };

  const handlePageChange = (p: number) => {
    setPage(p);
  };

  const handlePageSizeChange = (n: number) => {
    setPageSize(n);
    resetPaging();
  };

  return (
    <AdminGuard>
    <AdminShell>
      <div className="space-y-6">
        {/* Header */}
        <div className="flex items-start justify-between">
          <div>
            <h1 className="text-xl font-bold font-display">Sources</h1>
          </div>
          <Button asChild>
            <Link to={`/admin/sources/new?kb=${kb}`}>
              <Plus className="w-4 h-4 mr-2" />
              Add Source
            </Link>
          </Button>
        </div>

        {/* Knowledge base switch */}
        <div className="space-y-2">
          <div
            role="tablist"
            aria-label="Knowledge base"
            className="inline-flex rounded-md border bg-card p-1"
          >
            {KNOWLEDGE_BASES.map((value, i) => {
              const selected = value === kb;
              return (
                <button
                  key={value}
                  id={`kb-tab-${value}`}
                  type="button"
                  role="tab"
                  aria-selected={selected}
                  aria-controls="kb-panel"
                  tabIndex={selected ? 0 : -1}
                  onClick={() => handleKbChange(value)}
                  onKeyDown={(e) => handleTabKeyDown(e, i)}
                  className={cn(
                    'min-h-11 rounded-sm px-4 text-base focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring',
                    selected
                      ? 'bg-primary font-bold text-primary-foreground'
                      : 'text-muted-foreground hover:text-foreground',
                  )}
                >
                  {KB_LABEL[value]}
                </button>
              );
            })}
          </div>
          <p className="text-sm text-muted-foreground">{KB_DESCRIPTION[kb]}</p>
        </div>

        <div id="kb-panel" role="tabpanel" aria-labelledby={`kb-tab-${kb}`} className="space-y-6">
        {/* Loading state */}
        {loading && (
          <div className="flex items-center justify-center py-12">
            <Loader2 className="w-6 h-6 animate-spin text-muted-foreground" />
            <span className="ml-2 text-sm text-muted-foreground">Loading sources…</span>
          </div>
        )}

        {/* Error state */}
        {error && !loading && (
          <div className="text-center py-12">
            <p className="text-sm text-destructive mb-2">{error}</p>
            <Button variant="outline" size="sm" onClick={loadSources}>
              Retry
            </Button>
          </div>
        )}

        {/* Source table */}
        {!loading && !error && (
          <SourceTable
            kb={kb}
            sources={sources.map(s => ({
              id: s.id,
              title: s.title,
              type: s.source_type as any,
              authors: s.authors,
              publicationDate: s.publication_date,
              publisher: s.publisher,
              url: s.url,
              doi: s.doi,
              language: s.language,
              description: s.description,
              tags: s.tags,
              contentSensitivity: s.content_sensitivity as any,
              internalNotes: s.internal_notes,
              status: s.status,
              errorMessage: s.error_message,
              chunkCount: s.chunk_count,
              originalFilename: s.original_filename,
              sizeBytes: s.size_bytes,
              sha256: s.sha256,
            }))}
            total={total}
            page={page}
            pageSize={pageSize}
            hasMore={hasMore}
            pageSizeOptions={[...PAGE_SIZE_OPTIONS]}
            search={q}
            typeFilter={typeFilter}
            sortField={sortField}
            sortDir={sortDir}
            onSearchChange={handleSearchChange}
            onTypeFilterChange={handleTypeFilterChange}
            onSortChange={handleSortChange}
            onPageChange={handlePageChange}
            onPageSizeChange={handlePageSizeChange}
            onRefresh={loadSources}
          />
        )}
        </div>
      </div>
    </AdminShell>
    </AdminGuard>
  );
}
