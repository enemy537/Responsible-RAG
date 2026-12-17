import { useEffect, useState } from 'react';
import { ChevronRight } from 'lucide-react';
import { Skeleton } from '@/components/ui/skeleton';
import { chatEndpoints } from '@/lib/api/endpoints/chat';

const FALLBACK_STARTERS = [
  'What is responsible AI and why does it matter in Canada?',
  'How does Canadian privacy law apply to AI systems?',
  'What is retrieval-augmented generation (RAG)?',
  'What are the main privacy risks of using personal data in AI?',
];

// Fetched once per page load; shared across mounts so switching
// conversations never refetches.
let cached: string[] | null = null;
let inflight: Promise<string[]> | null = null;

function loadStarters(): Promise<string[]> {
  if (cached) return Promise.resolve(cached);
  if (!inflight) {
    inflight = chatEndpoints
      .starters()
      .then((r) => {
        const list = (r.starters ?? []).filter(Boolean).slice(0, 4);
        cached = list.length > 0 ? list : FALLBACK_STARTERS;
        return cached;
      })
      .catch(() => {
        cached = FALLBACK_STARTERS;
        return cached;
      })
      .finally(() => {
        inflight = null;
      });
  }
  return inflight;
}

interface Props {
  onPick: (question: string) => void;
  disabled?: boolean;
}

/** A plain list of question links: each one asks that question. */
export function StarterQuestions({ onPick, disabled }: Props) {
  const [starters, setStarters] = useState<string[] | null>(cached);

  useEffect(() => {
    if (starters) return;
    let active = true;
    loadStarters().then((s) => {
      if (active) setStarters(s);
    });
    return () => {
      active = false;
    };
  }, [starters]);

  if (!starters) {
    return (
      <div className="space-y-3 w-full" aria-busy="true" aria-label="Loading suggested questions">
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-6 w-full max-w-md rounded-md" />
        ))}
      </div>
    );
  }

  return (
    <ul className="w-full text-left divide-y divide-border border-y border-border" aria-label="Suggested questions">
      {starters.map((q) => (
        <li key={q}>
          <button
            type="button"
            disabled={disabled}
            onClick={() => onPick(q)}
            className="group flex w-full items-start gap-2 py-3 text-left text-lg leading-snug text-primary underline decoration-1 underline-offset-4 hover:decoration-2 disabled:opacity-50 disabled:pointer-events-none"
          >
            <ChevronRight className="w-5 h-5 mt-0.5 shrink-0 no-underline" aria-hidden />
            <span>{q}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}
