'use client';

import { Check, ExternalLink } from 'lucide-react';
import type { Citation } from '@/types/chat';
import { cardDomId, postKey, useTrail } from '@/components/chat/trail';

function getYear(date: string | null): string {
  if (!date) return '';
  const y = new Date(date).getFullYear();
  return Number.isNaN(y) ? '' : y.toString();
}

/** One source post card. Fixed format: number, title, author and year, one-line excerpt, visited tick. */
export function CitationCard({ messageId, citation }: { messageId: string; citation: Citation }) {
  const trail = useTrail();
  const ref = { messageId, n: citation.number };
  const active = trail.highlight?.messageId === messageId && trail.highlight.n === citation.number;
  const visited = trail.visited.has(postKey(messageId, citation.number));
  const year = getYear(citation.source.publicationDate);
  const byline = [citation.source.authors.join(', '), year].filter(Boolean).join(' · ');
  const url = citation.source.url;

  return (
    <li
      id={cardDomId(messageId, citation.number)}
      className="post-card grid grid-cols-[1.75rem_1fr] gap-3 rounded-lg border border-border bg-panel p-3.5 scroll-mt-4"
      data-active={active}
      onMouseEnter={() => trail.setHighlight(ref)}
      onMouseLeave={() => trail.setHighlight(null)}
      onFocus={() => trail.setHighlight(ref)}
      onBlur={() => trail.setHighlight(null)}
    >
      <span className="trail-post mt-0.5 m-0! cursor-default" aria-hidden>
        {citation.number}
      </span>
      <div className="min-w-0">
        <h3 className="font-sans text-base font-bold leading-snug">
          {url ? (
            <a
              href={url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-baseline gap-1 no-underline hover:underline focus-visible:underline decoration-1 underline-offset-[3px]"
              onClick={() => trail.markVisited(ref)}
            >
              <span className="line-clamp-3">{citation.source.title}</span>
              <ExternalLink className="w-3.5 h-3.5 shrink-0 self-center" aria-label="(opens in a new tab)" />
            </a>
          ) : (
            citation.source.title
          )}
        </h3>
        {byline && <p className="mt-0.5 text-sm text-muted-foreground">{byline}</p>}
        {citation.excerpt && (
          <p className="mt-1.5 text-sm leading-snug truncate" title={citation.excerpt}>
            &ldquo;{citation.excerpt}&rdquo;
          </p>
        )}
        {visited && (
          <p className="mt-1 inline-flex items-center gap-1 text-sm font-bold text-primary">
            <Check className="w-3.5 h-3.5" aria-hidden />
            Visited
          </p>
        )}
      </div>
    </li>
  );
}

/** The trail of sources for one answer. */
export function CitationList({
  messageId,
  citations,
  headingLevel = 2,
}: {
  messageId: string;
  citations: Citation[];
  headingLevel?: 2 | 3;
}) {
  if (citations.length === 0) return null;
  const Heading = headingLevel === 2 ? 'h2' : 'h3';
  return (
    <section aria-label={`Trail of sources (${citations.length})`}>
      <Heading className="text-[1.375rem] leading-tight mb-4">Trail of sources ({citations.length})</Heading>
      <ol className="space-y-3">
        {citations.map((c) => (
          <CitationCard key={c.id} messageId={messageId} citation={c} />
        ))}
      </ol>
    </section>
  );
}
