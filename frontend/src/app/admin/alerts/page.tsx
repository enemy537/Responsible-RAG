'use client';

import { useState, useEffect } from 'react';
import { CheckCircle2, RefreshCw } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { AdminPageHeader, RuledTable, StatusBadge, monoClass, type Tone } from '@/components/admin/ui';
import { AdminShell } from '@/components/layout/AdminShell';
import { AdminGuard } from '@/components/AuthGuard';
import { api, type AdminAlertDTO } from '@/lib/api';
import { format } from 'date-fns';

const severityTone: Record<string, Tone> = { critical: 'bad', warning: 'warn', info: 'neutral' };

function AlertRow({ alert, onResolve }: { alert: AdminAlertDTO; onResolve: (id: string) => void }) {
  const isResolved = alert.resolved === 'true';
  return (
    <tr className={isResolved ? 'text-muted-foreground' : ''}>
      <td className="whitespace-nowrap">
        {isResolved ? <StatusBadge>Resolved</StatusBadge> : (
          <StatusBadge tone={severityTone[alert.severity] ?? 'neutral'} className="capitalize">{alert.severity}</StatusBadge>
        )}
      </td>
      <td className="max-w-xl py-2">
        <p className="font-bold">{alert.title}</p>
        <p className="whitespace-pre-wrap text-sm text-muted-foreground">{alert.message}</p>
        {alert.cooldown_until && !isResolved && (
          <p className="text-sm text-muted-foreground">
            Cooldown until <span className={monoClass}>{format(new Date(alert.cooldown_until), 'MMM d, h:mm a')} UTC</span>
          </p>
        )}
      </td>
      <td className={`whitespace-nowrap ${monoClass}`}>{format(new Date(alert.timestamp), 'MMM d, yyyy h:mm a')}</td>
      <td className="text-right">
        {!isResolved && (
          <Button variant="outline" size="sm" onClick={() => onResolve(alert.id)}>
            <CheckCircle2 className="w-3 h-3 mr-1" aria-hidden />
            Dismiss
          </Button>
        )}
      </td>
    </tr>
  );
}

export default function AdminAlertsPage() {
  const [alerts, setAlerts] = useState<AdminAlertDTO[]>([]);
  const [total, setTotal] = useState(0);
  const [unresolvedCount, setUnresolvedCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAlerts = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.alerts.list();
      setAlerts(data.alerts);
      setTotal(data.total);
      setUnresolvedCount(data.unresolved_count);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load alerts');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAlerts();
  }, []);

  const handleResolve = async (alertId: string) => {
    try {
      await api.alerts.resolve(alertId);
      // Optimistic update
      setAlerts((prev) =>
        prev.map((a) => (a.id === alertId ? { ...a, resolved: 'true' } : a)),
      );
      setUnresolvedCount((prev) => Math.max(0, prev - 1));
    } catch (err) {
      console.error('Failed to resolve alert', err);
    }
  };

  return (
    <AdminGuard>
      <AdminShell>
        <div className="space-y-6">
          <AdminPageHeader
            title="System alerts"
            note={
              unresolvedCount > 0
                ? `${unresolvedCount} unresolved alert${unresolvedCount !== 1 ? 's' : ''}`
                : 'No unresolved alerts'
            }
            actions={
              <Button variant="outline" onClick={loadAlerts} disabled={loading}>
                <RefreshCw className={`w-4 h-4 mr-2 motion-reduce:animate-none ${loading ? 'animate-spin' : ''}`} aria-hidden />
                Refresh
              </Button>
            }
          />

          {/* Loading */}
          {loading && (
            <div className="text-center py-12">
              <p className="text-sm text-muted-foreground">Loading alerts…</p>
            </div>
          )}

          {/* Error */}
          {error && !loading && (
            <div className="text-center py-12">
              <p role="alert" className="text-sm text-destructive mb-2">{error}</p>
              <Button variant="outline" size="sm" onClick={loadAlerts}>
                Retry
              </Button>
            </div>
          )}

          {/* Alert list */}
          {!loading && !error && (
            <>
              {alerts.length === 0 ? (
                <p className="py-12 text-center text-sm text-muted-foreground">No system alerts to show.</p>
              ) : (
                <RuledTable label="System alerts" className="[&_tbody_tr]:h-auto">
                  <thead>
                    <tr>
                      <th scope="col">Severity</th>
                      <th scope="col">Alert</th>
                      <th scope="col">Time</th>
                      <th scope="col"><span className="sr-only">Actions</span></th>
                    </tr>
                  </thead>
                  <tbody>
                    {alerts.map((alert) => (
                      <AlertRow key={alert.id} alert={alert} onResolve={handleResolve} />
                    ))}
                  </tbody>
                </RuledTable>
              )}
              <p className="text-sm text-muted-foreground">
                {total} alert{total !== 1 ? 's' : ''} total
              </p>
            </>
          )}
        </div>
      </AdminShell>
    </AdminGuard>
  );
}
