'use client';

import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Loader2 } from 'lucide-react';
import { format } from 'date-fns';
import { Button } from '@/components/ui/button';
import { AdminPageHeader, RuledTable, StatusBadge, monoClass } from '@/components/admin/ui';
import { AdminShell } from '@/components/layout/AdminShell';
import { AdminGuard } from '@/components/AuthGuard';
import { api, type TurnSummaryDTO } from '@/lib/api';
import { EMPTY_FILTERS, TurnFilters, type TurnFilterValues } from '@/components/admin/turns/TurnFilters';
import { FlagBadges, formatMs } from '@/components/admin/turns/TurnBadges';

export default function AdminTurnsPage() {
  const [filters, setFilters] = useState<TurnFilterValues>(EMPTY_FILTERS);
  const [applied, setApplied] = useState<TurnFilterValues>(EMPTY_FILTERS);
  const [turns, setTurns] = useState<TurnSummaryDTO[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchPage = useCallback(
    (f: TurnFilterValues, cursor: string | null) =>
      api.turns.list({
        cursor,
        dateFrom: f.dateFrom || undefined,
        dateTo: f.dateTo || undefined,
        flag: f.flag || undefined,
        sourceId: f.sourceId.trim() || undefined,
        model: f.model.trim() || undefined,
      }),
    [],
  );

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    fetchPage(applied, null)
      .then((res) => {
        if (cancelled) return;
        setTurns(res.turns);
        setNextCursor(res.next_cursor);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Failed to load turns');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [applied, fetchPage]);

  const loadMore = async () => {
    if (!nextCursor) return;
    setLoadingMore(true);
    try {
      const res = await fetchPage(applied, nextCursor);
      setTurns((prev) => [...prev, ...res.turns]);
      setNextCursor(res.next_cursor);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load more turns');
    } finally {
      setLoadingMore(false);
    }
  };

  return (
    <AdminGuard>
      <AdminShell>
        <div className="space-y-6">
          <AdminPageHeader title="Turn review" note="Question, retrieval, latency and guardrail flags for every chat turn." />

          <TurnFilters
            value={filters}
            onChange={setFilters}
            onApply={() => setApplied(filters)}
            onReset={() => {
              setFilters(EMPTY_FILTERS);
              setApplied(EMPTY_FILTERS);
            }}
          />

          {loading && <p role="status" className="text-sm text-muted-foreground text-center py-12">Loading turns…</p>}

          {error && !loading && <p role="alert" className="text-sm text-destructive text-center">{error}</p>}

          {!loading && !error && turns.length === 0 && (
            <p className="text-sm text-muted-foreground text-center py-12">No turns match.</p>
          )}

          {!loading && turns.length > 0 && (
            <RuledTable label="Turns">
              <thead>
                <tr>
                  <th scope="col">Question</th>
                  <th scope="col">Time</th>
                  <th scope="col">Model</th>
                  <th scope="col">Cited / retrieved</th>
                  <th scope="col">Latency</th>
                  <th scope="col">Flags</th>
                </tr>
              </thead>
              <tbody>
                {turns.map((t) => (
                  <tr key={t.message_id}>
                    <td className="max-w-md">
                      <Link
                        to={`/admin/turns/${t.message_id}`}
                        className="line-clamp-1 rounded-sm font-bold underline-offset-2 hover:underline"
                        title={t.question}
                      >
                        {t.question}
                      </Link>
                    </td>
                    <td className={`whitespace-nowrap text-muted-foreground ${monoClass}`}>
                      {format(new Date(t.created_at), 'MMM d, HH:mm:ss')}
                    </td>
                    <td className="whitespace-nowrap">
                      {t.models.answer}
                      {t.models.fallback_used && <StatusBadge tone="warn" className="ml-2">fallback</StatusBadge>}
                    </td>
                    <td className="whitespace-nowrap">{t.cited_count} / {t.retrieved_count}</td>
                    <td className="whitespace-nowrap">{formatMs(t.latency_ms.total)}</td>
                    <td><FlagBadges flags={t.flags} /></td>
                  </tr>
                ))}
              </tbody>
            </RuledTable>
          )}

          {nextCursor && !loading && (
            <div className="text-center">
              <Button variant="outline" onClick={loadMore} disabled={loadingMore}>
                {loadingMore && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}
                Load more
              </Button>
            </div>
          )}
        </div>
      </AdminShell>
    </AdminGuard>
  );
}
