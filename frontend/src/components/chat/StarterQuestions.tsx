import { useEffect, useState } from 'react';
import { Sparkles } from 'lucide-react';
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
      <div
        className="grid grid-cols-1 sm:grid-cols-2 gap-2 w-full"
        aria-busy="true"
        aria-label="Loading suggested questions"
      >
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-16 rounded-xl" />
        ))}
      </div>
    );
  }

  return (
    <div
      className="grid grid-cols-1 sm:grid-cols-2 gap-2 w-full text-left"
      role="group"
      aria-label="Suggested questions"
    >
      {starters.map((q) => (
        <button
          key={q}
          type="button"
          disabled={disabled}
          onClick={() => onPick(q)}
          className="flex items-start gap-2 rounded-xl border border-border bg-card p-3 text-sm transition-colors hover:bg-accent hover:text-accent-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:opacity-50 disabled:pointer-events-none"
        >
          <Sparkles className="w-4 h-4 mt-0.5 flex-shrink-0 text-primary" />
          <span>{q}</span>
        </button>
      ))}
    </div>
  );
}
