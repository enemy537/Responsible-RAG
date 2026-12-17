'use client';

import { UofCLogo } from '@/components/brand/UofCLogo';
import { useState, useMemo, useCallback } from 'react';
import { formatDistanceToNow } from 'date-fns';
import { Link } from 'react-router-dom';
import {
  Plus,
  Search,
  Trash2,
  Pencil,
  Check,
  X,
  ChevronsUpDown,
  User,
  Settings,
  LogOut,
  MessageCircle,
  Database,
  Sun,
  Moon,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { ScrollArea } from '@/components/ui/scroll-area';
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from '@/components/ui/alert-dialog';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { ProfileModeBadge } from '@/components/chat/ProfileModeBadge';
import { useAuth } from '@/hooks/useAuth';
import { useTheme } from '@/lib/themeProvider';
import {
  ContextMenu,
  ContextMenuContent,
  ContextMenuItem,
  ContextMenuTrigger,
} from '@/components/ui/context-menu';
import { useChatStore } from '@/stores/chatStore';
import { cn } from '@/lib/utils';
import { toast } from 'sonner';
import type { Conversation } from '@/types/chat';

interface ConversationSidebarProps {
  onNewConversation: () => void;
  onSelectConversation: (id: string) => void;
  /** Closes the rail sheet after a link inside it is followed. */
  onNavigate?: () => void;
}

function groupConversations(conversations: Conversation[]) {
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const yesterday = new Date(today);
  yesterday.setDate(yesterday.getDate() - 1);

  const groups: { label: string; conversations: Conversation[] }[] = [
    { label: 'Today', conversations: [] },
    { label: 'Yesterday', conversations: [] },
    { label: 'Older', conversations: [] },
  ];

  for (const conv of conversations) {
    const date = new Date(conv.lastMessageAt);
    if (date >= today) {
      groups[0].conversations.push(conv);
    } else if (date >= yesterday) {
      groups[1].conversations.push(conv);
    } else {
      groups[2].conversations.push(conv);
    }
  }

  return groups.filter((g) => g.conversations.length > 0);
}

function ConversationItem({
  conversation,
  isActive,
  onSelect,
  onDelete,
  onRename,
}: {
  conversation: Conversation;
  isActive: boolean;
  onSelect: () => void;
  onDelete: () => void;
  onRename: (title: string) => void;
}) {
  const [isEditing, setIsEditing] = useState(false);
  const [editValue, setEditValue] = useState(conversation.title);

  const handleSaveRename = useCallback(() => {
    const trimmed = editValue.trim();
    if (trimmed && trimmed !== conversation.title) {
      onRename(trimmed);
    }
    setIsEditing(false);
  }, [editValue, conversation.title, onRename]);

  const handleCancelRename = useCallback(() => {
    setEditValue(conversation.title);
    setIsEditing(false);
  }, [conversation.title]);

  const handleDoubleClick = useCallback(() => {
    setEditValue(conversation.title);
    setIsEditing(true);
  }, [conversation.title]);

  const relativeTime = formatDistanceToNow(new Date(conversation.lastMessageAt), {
    addSuffix: false,
  });

  const startRename = () => {
    setEditValue(conversation.title);
    setIsEditing(true);
  };

  return (
    <ContextMenu>
      <ContextMenuTrigger asChild>
        <div
          className={cn(
            'group relative flex items-start gap-1 rounded-md transition-colors',
            isActive
              ? 'bg-sidebar-accent ring-1 ring-sidebar-foreground/40'
              : 'hover:bg-sidebar-accent/60'
          )}
        >
          {isEditing ? (
            <div className="flex w-full items-center gap-1 p-1.5">
              <Input
                value={editValue}
                onChange={(e) => setEditValue(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') handleSaveRename();
                  if (e.key === 'Escape') handleCancelRename();
                }}
                className="h-8 text-base bg-panel text-foreground"
                aria-label="Conversation title"
                autoFocus
              />
              <button
                type="button"
                className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-md hover:bg-sidebar-accent"
                onClick={handleSaveRename}
                aria-label="Save rename"
              >
                <Check className="w-4 h-4" aria-hidden />
              </button>
              <button
                type="button"
                className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-md hover:bg-sidebar-accent"
                onClick={handleCancelRename}
                aria-label="Cancel rename"
              >
                <X className="w-4 h-4" aria-hidden />
              </button>
            </div>
          ) : (
            <>
              <button
                type="button"
                onClick={onSelect}
                onDoubleClick={startRename}
                aria-current={isActive ? 'page' : undefined}
                className="flex min-w-0 flex-1 items-start gap-2 px-3 py-2.5 text-left"
              >
                <span
                  className={cn(
                    'mt-[0.55rem] h-2 w-2 shrink-0 rounded-full',
                    isActive ? 'bg-ochre' : 'bg-transparent'
                  )}
                  aria-hidden
                />
                <span className="min-w-0 flex-1">
                  <span
                    className={cn(
                      'block text-base leading-snug line-clamp-2',
                      isActive && 'font-bold'
                    )}
                    title={conversation.title}
                  >
                    {conversation.title}
                  </span>
                  <span className="block text-sm text-sidebar-muted">{relativeTime}</span>
                </span>
              </button>
              <div className="flex shrink-0 items-center pr-1 pt-1.5 opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100 pointer-coarse:opacity-100">
                <button
                  type="button"
                  onClick={startRename}
                  className="inline-flex h-8 w-8 items-center justify-center rounded-md hover:bg-sidebar-accent"
                  aria-label={`Rename ${conversation.title}`}
                >
                  <Pencil className="w-4 h-4" aria-hidden />
                </button>
                <button
                  type="button"
                  onClick={onDelete}
                  className="inline-flex h-8 w-8 items-center justify-center rounded-md hover:bg-sidebar-accent"
                  aria-label={`Delete ${conversation.title}`}
                >
                  <Trash2 className="w-4 h-4" aria-hidden />
                </button>
              </div>
            </>
          )}
        </div>
      </ContextMenuTrigger>
      <ContextMenuContent>
        <ContextMenuItem onClick={startRename}>
          <Pencil className="w-4 h-4 mr-2" />
          Rename
        </ContextMenuItem>
        <ContextMenuItem onClick={onDelete} className="text-destructive focus:text-destructive">
          <Trash2 className="w-4 h-4 mr-2" />
          Delete
        </ContextMenuItem>
      </ContextMenuContent>
    </ContextMenu>
  );
}

function RailAccount({ onNavigate }: { onNavigate?: () => void }) {
  const { user, isAdmin, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  return (
    <div className="border-t border-sidebar-border px-4 pt-3 pb-4 space-y-3">
      <ProfileModeBadge variant="sidebar" />
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <button
            type="button"
            className="flex w-full min-h-11 items-center justify-between gap-2 rounded-md px-2 text-base hover:bg-sidebar-accent"
          >
            <span className="truncate">{user?.displayName || 'Account'}</span>
            <span className="inline-flex items-center gap-1 text-sm text-sidebar-muted">
              Settings
              <ChevronsUpDown className="w-4 h-4" aria-hidden />
            </span>
          </button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" side="top" className="w-56">
          <DropdownMenuItem asChild>
            <Link to="/profile" onClick={onNavigate}>
              <User className="w-4 h-4" /> Profile
            </Link>
          </DropdownMenuItem>
          <DropdownMenuItem asChild>
            <Link to="/settings" onClick={onNavigate}>
              <Settings className="w-4 h-4" /> Settings
            </Link>
          </DropdownMenuItem>
          <DropdownMenuItem asChild>
            <Link to="/feedback" onClick={onNavigate}>
              <MessageCircle className="w-4 h-4" /> Feedback
            </Link>
          </DropdownMenuItem>
          {isAdmin && (
            <DropdownMenuItem asChild>
              <Link to="/admin" onClick={onNavigate}>
                <Database className="w-4 h-4" /> Admin
              </Link>
            </DropdownMenuItem>
          )}
          <DropdownMenuItem onClick={toggleTheme}>
            {theme === 'dark' ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
            {theme === 'dark' ? 'Light mode' : 'Dark mode'}
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuItem onClick={logout} variant="destructive">
            <LogOut className="w-4 h-4" /> Log out
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <Link
        to="/about"
        onClick={onNavigate}
        aria-label="University of Calgary and AI2Lab: about the project"
        className="block w-fit rounded-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ochre"
      >
        <UofCLogo className="-ml-2 -my-3" />
      </Link>
    </div>
  );
}

export function ConversationSidebar({
  onNewConversation,
  onSelectConversation,
  onNavigate,
}: ConversationSidebarProps) {
  const {
    conversations,
    activeConversationId,
    removeConversation,
    renameConversation,
  } = useChatStore();

  const [searchQuery, setSearchQuery] = useState('');
  const [deleteTarget, setDeleteTarget] = useState<string | null>(null);

  const filteredConversations = useMemo(() => {
    if (!searchQuery.trim()) return conversations;
    const q = searchQuery.toLowerCase();
    return conversations.filter(
      (c) =>
        c.title.toLowerCase().includes(q) ||
        (c.lastMessage && c.lastMessage.toLowerCase().includes(q))
    );
  }, [conversations, searchQuery]);

  const grouped = useMemo(
    () => groupConversations(filteredConversations),
    [filteredConversations]
  );

  const handleDelete = useCallback(
    (id: string) => {
      const conv = conversations.find((c) => c.id === id);
      removeConversation(id);
      setDeleteTarget(null);
      if (conv) {
        toast(`Deleted "${conv.title}"`, {
          action: {
            label: 'Undo',
            onClick: () => {
              // Re-add the conversation optimistically
              useChatStore.getState().addConversation(conv);
            },
          },
          duration: 5000,
        });
      }
    },
    [conversations, removeConversation]
  );

  return (
    <div
      data-surface="rail"
      className="flex flex-col h-full bg-sidebar text-sidebar-foreground"
    >
      <div className="px-5 pt-6 pb-4 space-y-4">
        <p className="font-display text-2xl font-bold leading-tight">Responsible RAG</p>
        <button
          type="button"
          onClick={onNewConversation}
          className="flex h-12 w-full items-center justify-center gap-2 rounded-md bg-ochre px-5 text-lg font-bold text-ink hover:bg-[#E4B037] transition-colors"
        >
          <Plus className="w-5 h-5" aria-hidden />
          New question
        </button>
        <div className="relative">
          <Search
            className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-sidebar-muted"
            aria-hidden
          />
          <Input
            type="search"
            placeholder="Search past questions"
            aria-label="Search past questions"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="h-10 pl-9 text-base bg-transparent border-sidebar-foreground/50 text-sidebar-foreground placeholder:text-sidebar-muted"
          />
        </div>
      </div>

      <ScrollArea className="flex-1 min-h-0">
        <div className="px-3 pb-3 space-y-4">
          <h2 className="px-3 pt-1 text-lg font-bold">Past questions</h2>
          {grouped.length === 0 && (
            <p className="px-3 py-6 text-base text-sidebar-muted">
              {searchQuery ? 'No past question matches your search.' : 'No past questions yet. Ask your first one above.'}
            </p>
          )}

          {grouped.map((group) => (
            <section key={group.label} aria-label={group.label}>
              <h3 className="px-3 pb-1 text-base font-normal text-sidebar-muted">{group.label}</h3>
              <div className="space-y-0.5">
                {group.conversations.map((conv) => (
                  <ConversationItem
                    key={conv.id}
                    conversation={conv}
                    isActive={conv.id === activeConversationId}
                    onSelect={() => onSelectConversation(conv.id)}
                    onDelete={() => setDeleteTarget(conv.id)}
                    onRename={(title) => renameConversation(conv.id, title)}
                  />
                ))}
              </div>
            </section>
          ))}
        </div>
      </ScrollArea>

      <RailAccount onNavigate={onNavigate} />

      {/* Delete confirmation dialog */}
      <AlertDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null);
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete conversation?</AlertDialogTitle>
            <AlertDialogDescription>
              This conversation will be permanently deleted. You can undo this action for 5 seconds.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              onClick={() => {
                if (deleteTarget) handleDelete(deleteTarget);
              }}
              className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
            >
              Delete
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
