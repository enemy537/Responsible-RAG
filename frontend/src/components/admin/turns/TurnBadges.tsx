import { StatusBadge, type Tone } from '@/components/admin/ui';

const flagTone = (f: string): Tone => {
  if (f.includes('decline') || f.includes('error')) return 'bad';
  return 'warn';
};

export function FlagBadges({ flags }: { flags: string[] }) {
  if (flags.length === 0) return <span className="text-sm text-muted-foreground">none</span>;
  return (
    <div className="flex flex-wrap gap-1">
      {flags.map((f) => (
        <StatusBadge key={f} tone={flagTone(f)}>
          {f.replace(/_/g, ' ')}
        </StatusBadge>
      ))}
    </div>
  );
}

/** Research-data consent: informational (it gates the research export, not this view). */
export function ConsentBadge({ consent }: { consent: boolean }) {
  return (
    <StatusBadge tone={consent ? 'ok' : 'neutral'}>
      {consent ? 'research consent' : 'no research consent'}
    </StatusBadge>
  );
}

export function formatMs(ms?: number): string {
  if (ms === undefined || ms === null) return '-';
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : `${Math.round(ms)} ms`;
}
