'use client';

import type { Citation } from '@/types/chat';
import { useTrail } from '@/components/chat/trail';

/** Inline citation: an upright ochre post that leads to its source card. */
export function TrailPost({
  messageId,
  n,
  citation,
}: {
  messageId: string;
  n: number;
  citation: Citation | undefined;
}) {
  const trail = useTrail();

  if (!citation) {
    return (
      <span className="trail-post trail-post-missing" role="img" aria-label={`Source ${n} (not available)`}>
        {n}
      </span>
    );
  }

  const ref = { messageId, n };
  const active = trail.highlight?.messageId === messageId && trail.highlight.n === n;

  return (
    <button
      type="button"
      className="trail-post"
      data-active={active}
      aria-label={`Source ${n}: ${citation.source.title}`}
      onMouseEnter={() => trail.setHighlight(ref)}
      onMouseLeave={() => trail.setHighlight(null)}
      onFocus={() => trail.setHighlight(ref)}
      onBlur={() => trail.setHighlight(null)}
      onClick={() => trail.activate(ref)}
    >
      {n}
    </button>
  );
}
