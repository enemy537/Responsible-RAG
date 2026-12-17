'use client';

import { Fragment, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Check } from 'lucide-react';
import { format } from 'date-fns';
import { DefList, StatusBadge, monoClass } from '@/components/admin/ui';
import { AdminShell } from '@/components/layout/AdminShell';
import { AdminGuard } from '@/components/AuthGuard';
import { api, type TurnDetailDTO } from '@/lib/api';
import { ConsentBadge, FlagBadges, formatMs } from '@/components/admin/turns/TurnBadges';

const fmtScore = (n: number | null | undefined) => (n === null || n === undefined ? '-' : n.toFixed(3));

const chunkAnchor = (n: number) => `chunk-${n}`;

/** Render the answer with each [n] (or [n, m]) linked to the retrieved chunk it cites. */
function CitedAnswer({ text, chunkCount }: { text: string; chunkCount: number }) {
  const parts = text.split(/(\[\d+(?:\s*,\s*\d+)*\])/g);
  return (
    <p className="text-lg whitespace-pre-wrap leading-relaxed max-w-[68ch]">
      {parts.map((part, i) => {
        const nums = /^\[[\d,\s]+\]$/.test(part) ? part.slice(1, -1).split(',').map((s) => Number(s.trim())) : null;
        if (!nums) return <Fragment key={i}>{part}</Fragment>;
        return (
          <Fragment key={i}>
            {nums.map((n) =>
              n >= 1 && n <= chunkCount ? (
                <a
                  key={n}
                  href={`#${chunkAnchor(n)}`}
                  className="trail-post"
                  title={`Jump to retrieved chunk ${n}`}
                  aria-label={`Citation ${n}, jump to retrieved chunk ${n}`}
                >
                  {n}
                </a>
              ) : (
                <span key={n} className="trail-post trail-post-missing" title="No retrieved chunk with this number">
                  {n}
                </span>
              ),
            )}
          </Fragment>
        );
      })}
    </p>
  );
}

export default function AdminTurnDetailPage() {
  const { messageId } = useParams<{ messageId: string }>();
  const [turn, setTurn] = useState<TurnDetailDTO | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!messageId) return;
    let cancelled = false;
    setTurn(null);
    setError(null);
    api.turns
      .get(messageId)
      .then((t) => !cancelled && setTurn(t))
      .catch((err) => !cancelled && setError(err instanceof Error ? err.message : 'Failed to load turn'));
    return () => {
      cancelled = true;
    };
  }, [messageId]);

  return (
    <AdminGuard>
      <AdminShell>
        <div className="space-y-6">
          <Link
            to="/admin/turns"
            className="inline-flex items-center gap-1 rounded-sm text-sm text-muted-foreground hover:text-foreground"
          >
            <ArrowLeft className="w-4 h-4" /> All turns
          </Link>

          {error && (
            <p role="alert" className="text-sm text-destructive rounded-md border border-destructive/40 bg-destructive/5 p-3">
              {error}
            </p>
          )}
          {!turn && !error && (
            <p role="status" className="text-sm text-muted-foreground">Loading turn…</p>
          )}

          {turn && (
            <>
              <div className="flex flex-wrap items-center gap-3 border-b pb-3">
                <h1 className="font-display text-xl font-bold">Turn</h1>
                <span className={`text-muted-foreground ${monoClass}`}>
                  {format(new Date(turn.created_at), 'MMM d, yyyy HH:mm:ss')}
                </span>
                <StatusBadge className="capitalize">{turn.intent}</StatusBadge>
                <ConsentBadge consent={turn.research_data_consent} />
                <FlagBadges flags={turn.flags} />
              </div>

              <section aria-labelledby="t-question" className="space-y-2">
                <h2 id="t-question" className="font-display text-lg font-bold">Question</h2>
                <p className="whitespace-pre-wrap text-lg max-w-[68ch]">{turn.question}</p>
                {turn.search_query && (
                  <p className="text-sm text-muted-foreground">
                    Search query: <span className={monoClass}>{turn.search_query}</span>
                  </p>
                )}
              </section>

              <section aria-labelledby="t-answer" className="space-y-2">
                <h2 id="t-answer" className="font-display text-lg font-bold">Answer</h2>
                <div className="rounded-md border bg-card p-5">
                  <CitedAnswer text={turn.answer} chunkCount={turn.retrieved.length} />
                </div>
              </section>

              <section aria-labelledby="t-chunks" className="space-y-2">
                <h2 id="t-chunks" className="font-display text-lg font-bold">
                  Retrieved chunks ({turn.retrieved.length}
                  {turn.dropped > 0 ? `, ${turn.dropped} dropped` : ''})
                </h2>
                {turn.retrieved.length === 0 && (
                  <p className="text-sm text-muted-foreground">No chunks retrieved.</p>
                )}
                <ol className="space-y-3">
                  {turn.retrieved.map((c) => (
                    <li
                      key={c.number}
                      id={chunkAnchor(c.number)}
                      className="chunk-card post-card scroll-mt-6 rounded-md border bg-card p-4 space-y-2"
                    >
                      <div className="flex flex-wrap items-start gap-3">
                        <span className="trail-post" aria-label={`Chunk ${c.number}`}>{c.number}</span>
                        <span className="min-w-0 flex-1 font-bold">{c.title}</span>
                        {c.cited && (
                          <StatusBadge tone="ok"><Check className="w-3 h-3" aria-hidden /> cited</StatusBadge>
                        )}
                        <span className="text-sm text-muted-foreground tabular-nums">
                          dense {fmtScore(c.dense_score)} · rerank {fmtScore(c.rerank_score)}
                        </span>
                      </div>
                      <p className="max-w-[68ch] whitespace-pre-wrap text-base leading-relaxed">{c.text}</p>
                    </li>
                  ))}
                </ol>
              </section>

              <section aria-labelledby="t-trace" className="space-y-2">
                <h2 id="t-trace" className="font-display text-lg font-bold">Trace</h2>
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <DefList
                    items={[
                      ['Router model', turn.models.router],
                      ['Answer model', turn.models.answer],
                      ['Fallback used', turn.models.fallback_used ? 'yes' : 'no'],
                      ['Tokens in / out', `${turn.tokens_in} / ${turn.tokens_out}`],
                      ['Cited / retrieved', `${turn.cited_count} / ${turn.retrieved_count}`],
                    ]}
                  />
                  <DefList
                    items={[
                      ['Total', formatMs(turn.latency_ms.total)],
                      ['Route', formatMs(turn.latency_ms.route)],
                      ['Retrieve', formatMs(turn.latency_ms.retrieve)],
                      ['Answer', formatMs(turn.latency_ms.answer)],
                      ['Error code', turn.guardrails.error_code ? <span className={monoClass}>{turn.guardrails.error_code}</span> : 'none'],
                    ]}
                  />
                </div>
              </section>

              <section aria-labelledby="t-profile" className="space-y-2">
                <h2 id="t-profile" className="font-display text-lg font-bold">Reader profile</h2>
                {turn.profile ? (
                  <DefList
                    className="max-w-xl"
                    items={Object.entries(turn.profile)
                      .filter(([, value]) => value)
                      .map(([key, value]) => [key.replace(/_/g, ' '), String(value)] as [string, string])}
                  />
                ) : (
                  <p className="text-sm text-muted-foreground">
                    {turn.research_data_consent
                      ? 'This user has no profile.'
                      : 'Shown only when the user gives research-data consent.'}
                  </p>
                )}
              </section>
            </>
          )}
        </div>
      </AdminShell>
    </AdminGuard>
  );
}
