import { Link, useLocation } from 'react-router-dom';
import { SignpostBig } from 'lucide-react';
import { PublicPage } from '@/components/layout/PublicPage';

/** Unknown address: say so plainly and offer the way back. */
export default function NotFoundPage() {
  const { pathname } = useLocation();
  return (
    <PublicPage title="This trail doesn't exist">
      <div className="flex items-start gap-3 text-lg leading-relaxed max-w-[70ch]">
        <SignpostBig className="mt-1 h-6 w-6 shrink-0 text-ochre-ink" aria-hidden />
        <p>
          There is no page at <code className="font-mono text-base break-all">{pathname}</code>. The link
          may be old or mistyped.
        </p>
      </div>
      <div className="mt-8 flex flex-wrap gap-3">
        <Link
          to="/chat"
          className="inline-flex h-11 items-center rounded-[10px] bg-ochre px-5 font-bold text-ink hover:bg-[#E4B037] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
        >
          Ask a question
        </Link>
        <Link
          to="/"
          className="inline-flex h-11 items-center rounded-[10px] border border-input bg-panel px-5 font-bold hover:bg-accent focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
        >
          Go to the start page
        </Link>
      </div>
    </PublicPage>
  );
}
