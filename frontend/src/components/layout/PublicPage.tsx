import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { UofCLogo } from '@/components/brand/UofCLogo';

/** Public, signed-out page: a forest band with the name, then one readable birch column. */
export function PublicPage({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="min-h-dvh bg-background text-foreground">
      <header className="bg-forest">
        <div className="mx-auto flex max-w-[760px] flex-wrap items-center justify-between gap-x-6 px-6 py-3">
          <Link
            to="/"
            className="font-display text-xl font-bold text-birch rounded-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ochre"
          >
            Responsible RAG
          </Link>
          <UofCLogo />
        </div>
      </header>
      <main className="mx-auto max-w-[760px] px-6 py-10">
        <h1 className="font-display text-[2rem] font-bold leading-tight text-balance">{title}</h1>
        <div className="mt-6">{children}</div>
      </main>
    </div>
  );
}
