'use client';

import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { Plus, ShieldAlert } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { AdminShell } from '@/components/layout/AdminShell';
import { AdminGuard } from '@/components/AuthGuard';
import { AdminPageHeader, DefList, StatusBadge, monoClass } from '@/components/admin/ui';
import { FlagBadges } from '@/components/admin/turns/TurnBadges';
import {
  api,
  type AdminAlertDTO,
  type SourceResponseDTO,
  type StatsResponseDTO,
  type TurnSummaryDTO,
  type TurnSummaryCountsDTO,
} from '@/lib/api';
import { SOURCE_TYPE_CONFIG } from '@/types/source';
import { format } from 'date-fns';

type UserStats = {
  total_users: number;
  total_conversations: number;
  users_with_profiles: number;
  research_data_consent: number;
};

function Section({ title, to, linkLabel, children }: { title: string; to: string; linkLabel: string; children: React.ReactNode }) {
  const id = `dash-${title.toLowerCase().replace(/\W+/g, '-')}`;
  return (
    <section aria-labelledby={id} className="space-y-2">
      <div className="flex items-baseline justify-between gap-3">
        <h2 id={id} className="font-display text-lg font-bold">{title}</h2>
        <Link to={to} className="rounded-sm text-sm underline underline-offset-2 hover:text-primary">{linkLabel}</Link>
      </div>
      <ul className="rounded-md border bg-card">{children}</ul>
    </section>
  );
}

const rowClass = 'flex min-h-11 items-center gap-3 border-b px-3 py-1.5 last:border-0 hover:bg-accent';

export default function AdminDashboardPage() {
  const [stats, setStats] = useState<StatsResponseDTO | null>(null);
  const [userStats, setUserStats] = useState<UserStats | null>(null);
  const [recentSources, setRecentSources] = useState<SourceResponseDTO[]>([]);
  const [turns, setTurns] = useState<TurnSummaryDTO[]>([]);
  const [turnCounts, setTurnCounts] = useState<TurnSummaryCountsDTO | null>(null);
  const [alerts, setAlerts] = useState<AdminAlertDTO[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const from = new Date(Date.now() - 7 * 86400000).toISOString().slice(0, 10);
        const [statsData, sourcesData, userStatsData] = await Promise.all([
          api.dashboard.stats(),
          api.sources.list({ limit: 5 }),
          api.users.stats(),
        ]);
        setStats(statsData);
        setRecentSources(sourcesData.sources);
        setUserStats(userStatsData);
        // Secondary lists: a failure here must not hide the core counts.
        api.turns
          .list({ limit: 6, dateFrom: from })
          .then((r) => setTurns(r.turns))
          .catch(() => {});
        api.turns
          .summary({ dateFrom: from })
          .then(setTurnCounts)
          .catch(() => {});
        api.alerts
          .list()
          .then((r) => setAlerts(r.alerts))
          .catch(() => {});
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load dashboard');
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  // Exact counts over the whole range; a dash until they load (or if they fail).
  const show = (n: number | undefined) => (turnCounts ? String(n ?? 0) : '–');

  const flaggedSources = recentSources.filter(
    (s) => s.status === 'error' || !s.title || s.authors.length === 0 || !s.content_sensitivity,
  );
  const openAlerts = alerts.filter((a) => a.resolved !== 'true').slice(0, 5);

  return (
    <AdminGuard>
      <AdminShell>
        <div className="space-y-6">
          <AdminPageHeader
            title="Dashboard"
            note="Knowledge base and review overview"
            actions={
              <Button asChild>
                <Link to="/admin/sources/new">
                  <Plus className="w-4 h-4 mr-2" aria-hidden />
                  Add source
                </Link>
              </Button>
            }
          />

          {loading && <p role="status" className="py-12 text-center text-sm text-muted-foreground">Loading dashboard…</p>}

          {error && !loading && (
            <div className="text-center py-12">
              <p role="alert" className="text-sm text-destructive mb-2">{error}</p>
              <Button variant="outline" size="sm" onClick={() => window.location.reload()}>
                Retry
              </Button>
            </div>
          )}

          {!loading && !error && stats?.embedding_cooldown_active && (
            <div role="alert" className="flex gap-3 rounded-md border border-ochre bg-ochre/20 p-3 text-sm">
              <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0" aria-hidden />
              <div>
                <p className="font-bold">Embedding API quota reached, cooldown active</p>
                <p>
                  The HuggingFace embedding API returned a quota/rate-limit error. Semantic chunking and
                  new document ingestion are paused for about {Math.ceil(stats.embedding_cooldown_remaining_seconds / 60)} minutes.
                  Existing sources can still be browsed; chat falls back to LLM-only mode until the cooldown expires.
                </p>
              </div>
            </div>
          )}

          {!loading && !error && stats && (
            <>
              <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                <section aria-labelledby="dash-kb" className="space-y-2">
                  <h2 id="dash-kb" className="font-display text-lg font-bold">Knowledge base</h2>
                  <DefList
                    items={[
                      ['Chat knowledge base', stats.total_sources],
                      ['Profile knowledge base', <Link key="kb-profiles" to="/admin/sources?kb=profiles" className="rounded-sm underline">{stats.profile_sources}</Link>],
                      ['Indexed', stats.indexed_sources],
                      ['Processing', stats.processing_sources],
                      ['With errors', stats.error_sources],
                      ['Incomplete metadata', stats.incomplete_metadata],
                      ...Object.entries(SOURCE_TYPE_CONFIG)
                        .map(([type, cfg]) => [cfg.label, stats.sources_by_type?.[type] ?? 0] as [string, number])
                        .filter(([, n]) => n > 0),
                    ]}
                  />
                </section>
                <section aria-labelledby="dash-review" className="space-y-2">
                  <h2 id="dash-review" className="font-display text-lg font-bold">Review, last 7 days</h2>
                  <DefList
                    items={[
                      ['Turns', show(turnCounts?.total)],
                      ['Flagged turns', show(turnCounts?.flagged)],
                      ['Declined', show(turnCounts?.by_flag.declined)],
                      ['Unverified answers', show(turnCounts?.by_flag.unverified)],
                      ['Unresolved alerts', stats.unresolved_alerts],
                      ...(userStats
                        ? ([
                            ['Users', userStats.total_users],
                            ['Conversations', userStats.total_conversations],
                            ['With research consent', userStats.research_data_consent],
                          ] as [string, number][])
                        : []),
                    ]}
                  />
                </section>
              </div>

              <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                <Section title="Latest turns" to="/admin/turns" linkLabel="All turns">
                  {turns.slice(0, 6).map((t) => (
                    <li key={t.message_id} className={rowClass}>
                      <Link to={`/admin/turns/${t.message_id}`} className="min-w-0 flex-1 truncate rounded-sm font-bold hover:underline" title={t.question}>
                        {t.question}
                      </Link>
                      <FlagBadges flags={t.flags} />
                      <span className={`hidden text-muted-foreground sm:inline ${monoClass}`}>{format(new Date(t.created_at), 'MMM d HH:mm')}</span>
                    </li>
                  ))}
                  {turns.length === 0 && <li className="px-3 py-3 text-sm text-muted-foreground">No turns yet.</li>}
                </Section>

                <Section title="Latest alerts" to="/admin/alerts" linkLabel="All alerts">
                  {openAlerts.map((a) => (
                    <li key={a.id} className={rowClass}>
                      <StatusBadge tone={a.severity === 'critical' ? 'bad' : a.severity === 'warning' ? 'warn' : 'neutral'}>
                        {a.severity}
                      </StatusBadge>
                      <span className="min-w-0 flex-1 truncate">{a.title}</span>
                      <span className={`hidden text-muted-foreground sm:inline ${monoClass}`}>{format(new Date(a.timestamp), 'MMM d HH:mm')}</span>
                    </li>
                  ))}
                  {openAlerts.length === 0 && <li className="px-3 py-3 text-sm text-muted-foreground">No unresolved alerts.</li>}
                </Section>

                <Section title="Recent additions" to="/admin/sources" linkLabel="All sources">
                  {recentSources.map((s) => (
                    <li key={s.id} className={rowClass}>
                      <Link to={`/admin/sources/${s.id}`} className="min-w-0 flex-1 truncate rounded-sm font-bold hover:underline">
                        {s.title}
                      </Link>
                      <span className="text-sm text-muted-foreground">{SOURCE_TYPE_CONFIG[s.source_type as keyof typeof SOURCE_TYPE_CONFIG]?.label ?? s.source_type}</span>
                      <span className="text-sm tabular-nums text-muted-foreground">{s.chunk_count} chunk{s.chunk_count !== 1 ? 's' : ''}</span>
                    </li>
                  ))}
                  {recentSources.length === 0 && <li className="px-3 py-3 text-sm text-muted-foreground">No sources yet.</li>}
                </Section>

                <Section title="Needs attention" to="/admin/sources" linkLabel="All sources">
                  {flaggedSources.map((s) => {
                    const isError = s.status === 'error';
                    return (
                      <li key={s.id} className={rowClass}>
                        <Link to={`/admin/sources/${s.id}`} className="min-w-0 flex-1 truncate rounded-sm font-bold hover:underline">
                          {s.title}
                        </Link>
                        <span className="hidden truncate text-sm text-muted-foreground sm:inline max-w-[14rem]">
                          {isError ? s.error_message?.slice(0, 60) : 'Missing required metadata'}
                        </span>
                        <StatusBadge tone={isError ? 'bad' : 'warn'}>{isError ? 'Error' : 'Incomplete'}</StatusBadge>
                      </li>
                    );
                  })}
                  {flaggedSources.length === 0 && <li className="px-3 py-3 text-sm text-muted-foreground">All recent sources are complete.</li>}
                </Section>
              </div>
            </>
          )}
        </div>
      </AdminShell>
    </AdminGuard>
  );
}
