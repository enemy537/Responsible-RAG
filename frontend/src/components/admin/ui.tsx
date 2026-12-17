import type { ReactNode } from 'react';
import { cn } from '@/lib/utils';

/** Page title block: Overpass title at a modest size, optional plain-text note and actions. */
export function AdminPageHeader({
  title,
  note,
  actions,
}: {
  title: string;
  note?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-b pb-3">
      <div className="min-w-0">
        <h1 className="font-display text-xl font-bold leading-tight">{title}</h1>
        {note && <p className="text-sm text-muted-foreground">{note}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  );
}

export type Tone = 'ok' | 'warn' | 'bad' | 'neutral';

const toneClass: Record<Tone, string> = {
  ok: 'bg-primary/10 text-primary border-primary/30 dark:bg-primary/15',
  warn: 'bg-ochre/25 text-foreground border-ochre/60',
  bad: 'bg-rust/10 text-rust border-rust/50',
  neutral: 'bg-muted text-foreground border-border',
};

/** Small text badge: tinted fill, full border, text carries the meaning. */
export function StatusBadge({
  tone = 'neutral',
  children,
  className,
}: {
  tone?: Tone;
  children: ReactNode;
  className?: string;
}) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 whitespace-nowrap rounded-sm border px-1.5 py-0.5 text-xs font-bold',
        toneClass[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

/** Table shell: ruled rows, 44px rows, sticky header, tabular numerals, hover tint. */
export function RuledTable({
  children,
  className,
  label,
}: {
  children: ReactNode;
  className?: string;
  label?: string;
}) {
  return (
    <div className="max-h-[75vh] overflow-auto rounded-md border bg-card">
      <table
        aria-label={label}
        className={cn(
          'w-full border-collapse text-[0.9375rem] tabular-nums',
          '[&_thead_th]:sticky [&_thead_th]:top-0 [&_thead_th]:z-10 [&_thead_th]:bg-card [&_thead_th]:border-b [&_thead_th]:px-3 [&_thead_th]:h-10 [&_thead_th]:text-left [&_thead_th]:text-sm [&_thead_th]:font-bold [&_thead_th]:text-muted-foreground',
          '[&_tbody_tr]:h-11 [&_tbody_tr]:border-b [&_tbody_tr:last-child]:border-0 [&_tbody_tr:hover]:bg-accent',
          '[&_tbody_td]:px-3 [&_tbody_td]:py-1.5 [&_tbody_td]:align-middle',
          className,
        )}
      >
        {children}
      </table>
    </div>
  );
}

/** Ruled two-column definition list (term left, value right). */
export function DefList({ items, className }: { items: [string, ReactNode][]; className?: string }) {
  return (
    <dl className={cn('rounded-md border bg-card text-[0.9375rem]', className)}>
      {items.map(([k, v]) => (
        <div key={k} className="flex min-h-11 items-center justify-between gap-4 border-b px-3 py-1.5 last:border-0">
          <dt className="text-muted-foreground">{k}</dt>
          <dd className="text-right font-bold tabular-nums">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Numbered trail post for wizard steps and similar. */
export function Post({ n }: { n: number }) {
  return (
    <span
      aria-hidden
      className="inline-flex h-7 min-w-7 items-start justify-center rounded-t-[0.9rem] rounded-b-[0.2rem] bg-ochre px-1.5 pt-1 font-display text-sm font-bold leading-none text-ink tabular-nums"
    >
      {n}
    </span>
  );
}

export const monoClass = 'font-mono text-sm';
