'use client';

import { useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import {
  MessageSquare,
  User,
  Settings,
  LogOut,
  Menu,
  MessageCircle,
  Database,
  Plus,
  Sun,
  Moon,
  type LucideIcon,
} from 'lucide-react';
import { Sheet, SheetContent, SheetTitle } from '@/components/ui/sheet';
import { cn } from '@/lib/utils';
import { useAuth } from '@/hooks/useAuth';
import { ProfileModeBadge } from '@/components/chat/ProfileModeBadge';
import { useTheme } from '@/lib/themeProvider';

const clientNavItems: { href: string; label: string; icon: LucideIcon }[] = [
  { href: '/chat', label: 'Chat', icon: MessageSquare },
  { href: '/profile', label: 'Profile', icon: User },
  { href: '/settings', label: 'Settings', icon: Settings },
  { href: '/feedback', label: 'Feedback', icon: MessageCircle },
];

const adminNavItem = { href: '/admin', label: 'Admin', icon: Database };

const RAIL_SHEET =
  'p-0 w-[300px] max-w-[88vw] border-0 bg-sidebar [&>button]:p-2 [&>button]:text-sidebar-foreground [&>button]:opacity-100';

function Rail({
  activeRoute,
  onNavigate,
}: {
  activeRoute: string;
  onNavigate?: () => void;
}) {
  const { user, isAdmin, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const navItems = isAdmin ? [...clientNavItems, adminNavItem] : clientNavItems;

  return (
    <div
      data-surface="rail"
      className="flex h-full flex-col bg-sidebar text-sidebar-foreground"
    >
      <div className="space-y-4 px-5 pb-4 pt-6">
        <p className="font-display text-2xl font-bold leading-tight">Responsible RAG</p>
        <Link
          to="/chat"
          onClick={onNavigate}
          className="flex h-12 w-full items-center justify-center gap-2 rounded-md bg-ochre px-5 text-lg font-bold text-ink transition-colors hover:bg-[#E4B037] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sidebar-ring"
        >
          <Plus className="h-5 w-5" aria-hidden />
          New question
        </Link>
      </div>

      <nav aria-label="Main" className="min-h-0 flex-1 overflow-y-auto px-3 pb-3">
        <ul className="space-y-0.5">
          {navItems.map((item) => {
            const isActive = activeRoute.startsWith(item.href);
            return (
              <li key={item.href}>
                <Link
                  to={item.href}
                  onClick={onNavigate}
                  aria-current={isActive ? 'page' : undefined}
                  className={cn(
                    'flex min-h-11 items-center gap-2 rounded-md px-3 py-2 text-base transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sidebar-ring',
                    isActive
                      ? 'bg-sidebar-accent font-bold ring-1 ring-sidebar-foreground/40'
                      : 'hover:bg-sidebar-accent/60'
                  )}
                >
                  <span
                    className={cn(
                      'h-2 w-2 shrink-0 rounded-full',
                      isActive ? 'bg-ochre' : 'bg-transparent'
                    )}
                    aria-hidden
                  />
                  <item.icon className="h-4 w-4 shrink-0" aria-hidden />
                  {item.label}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      <div className="space-y-2 border-t border-sidebar-border px-4 pb-4 pt-3">
        <ProfileModeBadge variant="sidebar" />
        <p className="truncate px-2 text-base">{user?.displayName || 'Account'}</p>
        <div className="flex gap-1">
          <button
            type="button"
            onClick={toggleTheme}
            className="inline-flex min-h-11 flex-1 items-center gap-2 rounded-md px-2 text-base hover:bg-sidebar-accent"
          >
            {theme === 'dark' ? (
              <Sun className="h-4 w-4" aria-hidden />
            ) : (
              <Moon className="h-4 w-4" aria-hidden />
            )}
            {theme === 'dark' ? 'Light mode' : 'Dark mode'}
          </button>
          <button
            type="button"
            onClick={logout}
            className="inline-flex min-h-11 flex-1 items-center gap-2 rounded-md px-2 text-base hover:bg-sidebar-accent"
          >
            <LogOut className="h-4 w-4" aria-hidden />
            Log out
          </button>
        </div>
      </div>
    </div>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const { pathname } = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <div className="flex h-dvh overflow-hidden bg-background text-foreground">
      <aside aria-label="Site" className="hidden w-[280px] shrink-0 lg:block">
        <Rail activeRoute={pathname} />
      </aside>

      <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
        <SheetContent side="left" className={RAIL_SHEET}>
          <SheetTitle className="sr-only">Navigation</SheetTitle>
          <Rail activeRoute={pathname} onNavigate={() => setMobileOpen(false)} />
        </SheetContent>
      </Sheet>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex min-h-14 shrink-0 items-center gap-2 border-b border-border px-3 sm:px-6 lg:hidden">
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-md hover:bg-muted"
            aria-label="Open navigation"
          >
            <Menu className="h-5 w-5" aria-hidden />
          </button>
          <span className="font-display text-lg font-bold">Responsible RAG</span>
        </header>
        <main id="main" className="flex-1 overflow-auto">
          <div className="mx-auto w-full max-w-[720px] px-4 py-8 sm:px-6 sm:py-12">
            {children}
          </div>
        </main>
      </div>
    </div>
  );
}
