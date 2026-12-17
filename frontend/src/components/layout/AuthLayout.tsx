import { Link } from 'react-router-dom';
'use client';

/** Upright, round-topped ochre post with a tabular numeral (the chat citation badge, scaled up). */
function Post({ n }: { n: number }) {
  return (
    <span
      aria-hidden="true"
      className="inline-flex h-11 w-9 items-start justify-center rounded-t-[1.1rem] rounded-b-[0.2rem] bg-ochre pt-2 font-display text-lg font-bold leading-none text-ink tabular-nums"
    >
      {n}
    </span>
  );
}

function PostRow() {
  return (
    <div className="flex items-end gap-5" aria-hidden="true">
      <Post n={1} />
      <span className="mb-1 h-0.5 w-8 bg-sidebar-muted/60" />
      <Post n={2} />
      <span className="mb-1 h-0.5 w-8 bg-sidebar-muted/60" />
      <Post n={3} />
    </div>
  );
}

export function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen flex flex-col lg:flex-row bg-background text-foreground">
      <aside
        data-surface="rail"
        className="bg-forest text-birch px-6 py-6 lg:w-[40%] lg:max-w-xl lg:px-12 lg:py-14 lg:flex lg:flex-col lg:justify-between lg:sticky lg:top-0 lg:h-screen"
      >
        <p className="font-display text-2xl font-bold lg:text-4xl">Responsible RAG</p>
        <div className="hidden lg:block space-y-8">
          <p className="max-w-[22ch] text-2xl leading-snug">
            Answers about responsible AI, each one traced to a named source.
          </p>
          <PostRow />
        </div>
        <p className="mt-2 text-base text-sidebar-muted lg:hidden">
          Answers about responsible AI, each one traced to a named source.
        </p>
      </aside>
      <main className="flex-1 flex items-center justify-center px-5 py-10 lg:px-12">
        <div className="w-full max-w-md">
          {children}
          <p className="mt-8 text-sm text-muted-foreground">
            By signing in, you agree to our{' '}
            <Link to="/privacy" className="text-foreground font-bold underline underline-offset-[3px]">
              Privacy Policy
            </Link>
          </p>
        </div>
      </main>
    </div>
  );
}
