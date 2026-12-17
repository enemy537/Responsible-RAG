'use client';

import { useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import {
  LayoutDashboard,
  ListChecks,
  Database,
  User,
  Settings,
  LogOut,
  Menu,
  ShieldAlert,
  MessageCircle,
  Sun,
  Moon,
} from 'lucide-react';
import { Sheet, SheetContent, SheetTitle } from '@/components/ui/sheet';
import { cn } from '@/lib/utils';
import { useAuth } from '@/hooks/useAuth';
import { useTheme } from '@/lib/themeProvider';

const adminNavItems = [
  { href: '/admin', label: 'Dashboard', icon: LayoutDashboard, exact: true },
  { href: '/admin/turns', label: 'Turns', icon: ListChecks },
  { href: '/admin/sources', label: 'Sources', icon: Database },
  { href: '/admin/users', label: 'Users', icon: User },
  { href: '/admin/alerts', label: 'Alerts', icon: ShieldAlert },
];

const railLink =
  'flex min-h-11 w-full items-center gap-3 rounded-md px-3 text-base text-sidebar-foreground hover:bg-sidebar-accent transition-colors';

function AdminRail({
  activeRoute,
  onNavigate,
}: {
  activeRoute: string;
  onNavigate?: () => void;
}) {
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  return (
    <div className="flex h-full flex-col bg-sidebar text-sidebar-foreground">
      <div className="px-5 pt-6 pb-4">
        <p className="font-display text-2xl font-bold leading-tight">Responsible RAG</p>
        <p className="text-base text-sidebar-muted">Admin</p>
      </div>
      <nav aria-label="Admin" className="flex-1 space-y-1 px-3">
        {adminNavItems.map((item) => {
          const isActive = item.exact
            ? activeRoute === item.href
            : activeRoute.startsWith(item.href);
          return (
            <Link
              key={item.href}
              to={item.href}
              onClick={onNavigate}
              aria-current={isActive ? 'page' : undefined}
              className={cn(railLink, isActive && 'bg-sidebar-accent font-bold')}
            >
              <item.icon className="h-5 w-5 shrink-0" aria-hidden />
              <span>{item.label}</span>
            </Link>
          );
        })}
      </nav>
      <div className="space-y-1 border-t border-sidebar-border px-3 pt-3 pb-4">
        <Link to="/chat" onClick={onNavigate} className={railLink}>
          <MessageCircle className="h-5 w-5 shrink-0" aria-hidden />
          <span>Back to chat</span>
        </Link>
        <Link to="/settings" onClick={onNavigate} className={railLink}>
          <Settings className="h-5 w-5 shrink-0" aria-hidden />
          <span>Settings</span>
        </Link>
        <button type="button" onClick={toggleTheme} className={railLink}>
          {theme === 'dark' ? (
            <Sun className="h-5 w-5 shrink-0" aria-hidden />
          ) : (
            <Moon className="h-5 w-5 shrink-0" aria-hidden />
          )}
          <span>{theme === 'dark' ? 'Light mode' : 'Dark mode'}</span>
        </button>
        <button type="button" onClick={logout} className={railLink}>
          <LogOut className="h-5 w-5 shrink-0" aria-hidden />
          <span className="truncate">Log out{user?.displayName ? ` (${user.displayName})` : ''}</span>
        </button>
      </div>
    </div>
  );
}

export function AdminShell({ children }: { children: React.ReactNode }) {
  const { pathname } = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <div className="flex min-h-screen bg-background">
      <aside className="hidden md:block w-[280px] shrink-0 sticky top-0 h-screen">
        <AdminRail activeRoute={pathname} />
      </aside>

      <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
        <SheetContent side="left" className="w-[280px] p-0 bg-sidebar text-sidebar-foreground">
          <SheetTitle className="sr-only">Admin navigation</SheetTitle>
          <AdminRail activeRoute={pathname} onNavigate={() => setMobileOpen(false)} />
        </SheetContent>
      </Sheet>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="md:hidden flex h-14 items-center gap-2 border-b bg-card px-3">
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            aria-label="Open navigation"
            className="inline-flex h-11 w-11 items-center justify-center rounded-md hover:bg-accent"
          >
            <Menu className="h-5 w-5" aria-hidden />
          </button>
          <span className="font-display text-lg font-bold">Admin</span>
        </header>
        <main className="flex-1 min-w-0 px-4 py-6 sm:px-6 lg:px-8">{children}</main>
      </div>
    </div>
  );
}
