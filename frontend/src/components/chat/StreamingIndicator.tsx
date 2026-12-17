'use client';

/** Calm waiting state: three posts fade in turn. The pulse stops under reduced motion. */
export function StreamingIndicator({ text = 'Thinking…' }: { text?: string }) {
  return (
    <div
      role="status"
      className="inline-flex items-center gap-3 rounded-lg border border-border bg-panel px-4 py-3 text-base text-muted-foreground"
    >
      <span className="flex items-end gap-1" aria-hidden>
        {[0, 1, 2].map((i) => (
          <span
            key={i}
            className="inline-block w-2.5 h-4 rounded-t-md rounded-b-[2px] bg-ochre animate-pulse"
            style={{ animationDelay: `${i * 200}ms` }}
          />
        ))}
      </span>
      <span>{text}</span>
    </div>
  );
}
