import { Link } from 'react-router-dom';
import { UofCLogo } from '@/components/brand/UofCLogo';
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

const railLink =
  'font-bold text-birch underline underline-offset-[3px] decoration-sidebar-muted hover:decoration-birch rounded-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ochre';

/** Who stands behind the answers: AI2Lab, University of Calgary, funding, team (source: /about). */
function ProjectCredits() {
  const rows: [string, string][] = [
    ['Led by', 'Dr. Mariana Bento, Schulich School of Engineering'],
    ['Funded by', 'New Frontiers in Research Fund, Exploration'],
    ['Team', 'Seven researchers across five faculties'],
  ];
  return (
    <section aria-labelledby="project-credits" className="space-y-4">
      <UofCLogo className="-ml-4 -mt-4 -mb-1" />
      <h2 id="project-credits" className="font-display text-xl font-bold leading-snug text-balance">
        Built by the AI2Lab at the University of Calgary
      </h2>
      <p className="max-w-[42ch] text-base leading-relaxed text-sidebar-muted [@media(max-height:760px)]:hidden">
        Engineering, computer science, education, law and philosophy, working together on AI that is
        fair, trustworthy and open about where its answers come from.
      </p>
      <dl className="divide-y divide-sidebar-border border-y border-sidebar-border text-base">
        {rows.map(([term, detail]) => (
          <div key={term} className="grid grid-cols-[6.5rem_1fr] gap-4 py-2.5">
            <dt className="text-sidebar-muted">{term}</dt>
            <dd>{detail}</dd>
          </div>
        ))}
      </dl>
      <Link to="/about" className={railLink}>
        Meet the team and the project
      </Link>
    </section>
  );
}

export function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen flex flex-col lg:flex-row bg-background text-foreground">
      <aside
        data-surface="rail"
        className="bg-forest text-birch px-6 py-6 lg:w-[40%] lg:max-w-xl lg:px-12 lg:py-12 lg:flex lg:flex-col lg:justify-between lg:gap-10 [@media(max-height:760px)]:lg:py-8 [@media(max-height:760px)]:lg:gap-6 lg:sticky lg:top-0 lg:h-screen lg:overflow-y-auto"
      >
        <p className="font-display text-2xl font-bold lg:text-4xl">Responsible RAG</p>
        <div className="hidden lg:block space-y-8">
          <p className="max-w-[22ch] text-2xl leading-snug">
            Answers about responsible AI, each one traced to a named source.
          </p>
          <div className="[@media(max-height:820px)]:hidden">
            <PostRow />
          </div>
        </div>
        <div className="hidden lg:block">
          <ProjectCredits />
        </div>
        <p className="mt-2 text-base text-sidebar-muted lg:hidden">
          Answers about responsible AI, each one traced to a named source. An{' '}
          <Link to="/about" className={railLink}>
            AI2Lab and University of Calgary research project
          </Link>
          .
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
            . Learn{' '}
            <Link to="/about" className="text-foreground font-bold underline underline-offset-[3px]">
              about the project and team
            </Link>
            .
          </p>
        </div>
      </main>
    </div>
  );
}
