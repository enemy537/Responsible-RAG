'use client';

import { useEffect, useRef, useCallback, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Menu, ListTree } from 'lucide-react';
import { Sheet, SheetContent, SheetTitle } from '@/components/ui/sheet';
import { ProfileModeBadge } from '@/components/chat/ProfileModeBadge';
import { MessageBubble, messageKind } from '@/components/chat/MessageBubble';
import { ChatInput } from '@/components/chat/ChatInput';
import { StreamingIndicator } from '@/components/chat/StreamingIndicator';
import { StarterQuestions } from '@/components/chat/StarterQuestions';
import { ConversationSidebar } from '@/components/chat/ConversationSidebar';
import { CitationList } from '@/components/chat/CitationCard';
import {
  TrailContext,
  cardDomId,
  postKey,
  type TrailContextValue,
  type TrailPostRef,
} from '@/components/chat/trail';
import { useMediaQuery } from '@/hooks/useMediaQuery';
import { useChat } from '@/hooks/useChat';
import { useChatStore } from '@/stores/chatStore';

const reducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;

/** Rail sheets and the sources sheet need a light close button on the green rail. */
const RAIL_SHEET = 'p-0 w-[300px] max-w-[88vw] border-0 bg-sidebar [&>button]:p-2 [&>button]:text-sidebar-foreground [&>button]:opacity-100';

// ── Empty state ─────────────────────────────────────────────
function EmptyState({
  onSend,
  disabled,
}: {
  onSend: (q: string) => void;
  disabled: boolean;
}) {
  return (
    <div className="mx-auto flex min-h-full w-full max-w-[760px] flex-col justify-center gap-8 px-4 py-10 sm:px-8">
      <div className="space-y-2">
        <h1 className="text-[2rem] leading-tight">What would you like to ask?</h1>
        <p className="max-w-[60ch] text-lg text-muted-foreground">
          Every answer rests on named sources in this knowledge base. If no source covers your
          question, you will be told so.
        </p>
      </div>
      <ChatInput onSend={onSend} disabled={disabled} variant="centred" />
      <div className="space-y-1">
        <p className="text-lg font-bold">Or follow one of these</p>
        <StarterQuestions onPick={onSend} disabled={disabled} />
      </div>
    </div>
  );
}

// ── Main ChatContainer ──────────────────────────────────────
export function ChatContainer() {
  const navigate = useNavigate();
  const isDesktop = useMediaQuery('(min-width: 1280px)');
  const isMobile = useMediaQuery('(max-width: 767px)');

  const {
    conversations,
    activeConversationId,
    messages,
    isStreaming,
    setMessages,
    setActiveConversationId,
    sendMessage,
    loadConversations,
    loadMessages,
  } = useChat();

  const initializedRef = useRef(false);
  const [railOpen, setRailOpen] = useState(false);
  const [sourcesOpen, setSourcesOpen] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [highlight, setHighlight] = useState<TrailPostRef | null>(null);
  const [visited, setVisited] = useState<ReadonlySet<string>>(new Set());
  const messagesEndRef = useRef<HTMLDivElement>(null);

  // Load conversations from the API on first mount
  useEffect(() => {
    if (!initializedRef.current) {
      initializedRef.current = true;
      loadConversations();
    }
  }, [loadConversations]);

  // Open an existing conversation: fetch its history once if nothing is in memory
  const fetchedRef = useRef<Set<string>>(new Set());
  useEffect(() => {
    if (!activeConversationId || isStreaming || fetchedRef.current.has(activeConversationId)) return;
    fetchedRef.current.add(activeConversationId);
    if (!messages.some((m) => m.conversationId === activeConversationId)) {
      void loadMessages(activeConversationId);
    }
  }, [activeConversationId, isStreaming, messages, loadMessages]);

  // Scroll to bottom on new messages
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: reducedMotion() ? 'auto' : 'smooth' });
  }, [messages, isStreaming]);

  // Filter messages for active conversation
  const activeMessages = useMemo(
    () => (activeConversationId ? messages.filter((m) => m.conversationId === activeConversationId) : []),
    [activeConversationId, messages],
  );

  const activeConversation = activeConversationId
    ? conversations.find((c) => c.id === activeConversationId)
    : null;

  // The answer whose sources the trail column shows: the picked one, else the latest with sources.
  const trailMessage = useMemo(() => {
    const withSources = activeMessages.filter((m) => m.role === 'assistant' && m.citations.length > 0);
    return withSources.find((m) => m.id === selectedId) ?? withSources[withSources.length - 1] ?? null;
  }, [activeMessages, selectedId]);

  const isEmpty = activeMessages.length === 0 && !isStreaming;

  // ── Trail interaction ───────────────────────────────────
  const markVisited = useCallback((ref: TrailPostRef) => {
    setVisited((prev) => {
      const key = postKey(ref.messageId, ref.n);
      if (prev.has(key)) return prev;
      return new Set(prev).add(key);
    });
  }, []);

  const showSourcesFor = useCallback(
    (messageId: string) => {
      setSelectedId(messageId);
      if (!isDesktop && !isMobile) setSourcesOpen(true);
    },
    [isDesktop, isMobile],
  );

  const activate = useCallback(
    (ref: TrailPostRef) => {
      markVisited(ref);
      showSourcesFor(ref.messageId);
      // Wait a frame (a beat on tablet, where the panel is mounting) so the card exists.
      window.setTimeout(() => {
        document.getElementById(cardDomId(ref.messageId, ref.n))?.scrollIntoView({
          block: 'nearest',
          behavior: reducedMotion() ? 'auto' : 'smooth',
        });
      }, 80);
    },
    [markVisited, showSourcesFor],
  );

  const trail = useMemo<TrailContextValue>(
    () => ({ highlight, visited, setHighlight, activate, markVisited }),
    [highlight, visited, activate, markVisited],
  );

  // ── Handlers ────────────────────────────────────────────
  const handleNewConversation = useCallback(() => {
    // No placeholder conversation: sendMessage creates a real one on first send.
    setActiveConversationId(null);
    setMessages([]);
    setSelectedId(null);
    navigate('/chat');
    setRailOpen(false);
  }, [setActiveConversationId, setMessages, navigate]);

  const handleSelectConversation = useCallback(
    (id: string) => {
      setActiveConversationId(id);
      setSelectedId(null);
      navigate(`/chat/${id}`);
      setRailOpen(false);
    },
    [setActiveConversationId, navigate]
  );

  const handleSendMessage = useCallback(
    async (content: string) => {
      setSelectedId(null); // follow the newest answer
      // sendMessage from useChat auto-creates a conversation if none is active
      await sendMessage(content);
      // If a new conversation was created, navigate to it
      const store = useChatStore.getState();
      if (store.activeConversationId && store.activeConversationId !== activeConversationId) {
        navigate(`/chat/${store.activeConversationId}`);
      }
    },
    [sendMessage, activeConversationId, navigate]
  );

  // Announce the outcome of each question to screen readers.
  const lastMessage = activeMessages[activeMessages.length - 1];
  let announcement = '';
  if (isStreaming) {
    announcement = 'Looking for sources.';
  } else if (lastMessage?.role === 'assistant') {
    const kind = messageKind(lastMessage);
    announcement =
      kind === 'decline'
        ? 'No source in the knowledge base covers this question.'
        : kind === 'error'
          ? 'Something went wrong. Your question was not answered.'
          : kind === 'unverified'
            ? 'Answer ready. It cites no source, so treat it with caution.'
            : `Answer ready with ${lastMessage.citations.length} ${lastMessage.citations.length === 1 ? 'source' : 'sources'}.`;
  }

  const rail = (
    <ConversationSidebar
      onNewConversation={handleNewConversation}
      onSelectConversation={handleSelectConversation}
      onNavigate={() => setRailOpen(false)}
    />
  );

  const sourcesBody = trailMessage ? (
    <CitationList messageId={trailMessage.id} citations={trailMessage.citations} />
  ) : (
    <div>
      <h2 className="text-[1.375rem] leading-tight mb-3">Trail of sources</h2>
      <p className="text-base text-muted-foreground">
        Sources for an answer appear here. Select a numbered post in an answer to jump to its source.
      </p>
    </div>
  );

  return (
    <TrailContext.Provider value={trail}>
      <div className="h-dvh flex overflow-hidden bg-background text-foreground">
        <div role="status" aria-live="polite" className="sr-only">
          {announcement}
        </div>

        {/* Rail: fixed on desktop, a sheet below 1280px */}
        {isDesktop ? (
          <nav aria-label="Conversations" className="w-[280px] shrink-0">
            {rail}
          </nav>
        ) : (
          <Sheet open={railOpen} onOpenChange={setRailOpen}>
            <SheetContent side="left" className={RAIL_SHEET}>
              <SheetTitle className="sr-only">Conversations</SheetTitle>
              <nav aria-label="Conversations" className="h-full">
                {rail}
              </nav>
            </SheetContent>
          </Sheet>
        )}

        {/* Reading column */}
        <div className="flex min-w-0 flex-1 flex-col">
          {(!isDesktop || !isEmpty) && (
            <header className="flex min-h-14 shrink-0 items-center gap-2 border-b border-border px-3 sm:px-6">
              {!isDesktop && (
                <button
                  type="button"
                  onClick={() => setRailOpen(true)}
                  className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-md hover:bg-muted"
                  aria-label="Open conversations"
                >
                  <Menu className="w-5 h-5" aria-hidden />
                </button>
              )}
              {!isEmpty && (
                <h1 className="min-w-0 flex-1 truncate text-lg">
                  {activeConversation?.title ?? 'Conversation'}
                </h1>
              )}
              {isEmpty && <div className="flex-1" />}
              <div className="shrink-0 [&>div]:border-0 [&>div]:bg-transparent [&>div]:p-0 hidden sm:block">
                <ProfileModeBadge variant="chat" />
              </div>
              {!isDesktop && !isMobile && (
                <button
                  type="button"
                  onClick={() => setSourcesOpen(true)}
                  disabled={!trailMessage}
                  className="inline-flex h-11 shrink-0 items-center gap-2 rounded-md border border-border bg-panel px-3 text-base font-bold hover:bg-muted disabled:opacity-50"
                >
                  <ListTree className="w-5 h-5" aria-hidden />
                  Sources{trailMessage ? ` (${trailMessage.citations.length})` : ''}
                </button>
              )}
            </header>
          )}

          <main className="flex min-h-0 flex-1 flex-col" aria-label="Chat">
            <div className="chat-messages-scrollbar min-h-0 flex-1 overflow-y-auto overflow-x-hidden">
              {isEmpty ? (
                <EmptyState onSend={handleSendMessage} disabled={isStreaming} />
              ) : (
                <div className="mx-auto w-full max-w-[760px] space-y-6 px-4 py-8 sm:px-8 lg:px-12 xl:px-8">
                  {activeMessages.map((msg) => (
                    <MessageBubble
                      key={msg.id}
                      message={msg}
                      selected={trailMessage?.id === msg.id}
                      onShowSources={() => showSourcesFor(msg.id)}
                    >
                      {isMobile && msg.role === 'assistant' && msg.citations.length > 0 && (
                        <div className="mt-4 border-t border-border pt-4">
                          <CitationList messageId={msg.id} citations={msg.citations} headingLevel={3} />
                        </div>
                      )}
                    </MessageBubble>
                  ))}

                  {isStreaming && !activeMessages.some((m) => m.isStreaming) && (
                    <StreamingIndicator text="Looking for sources…" />
                  )}
                  <div ref={messagesEndRef} />
                </div>
              )}
            </div>

            {!isEmpty && <ChatInput onSend={handleSendMessage} disabled={isStreaming} />}
          </main>
        </div>

        {/* Trail of sources: a column on desktop, a toggled sheet on tablet, inline under each answer on mobile */}
        {isDesktop && (
          <aside
            aria-label="Trail of sources"
            className="chat-messages-scrollbar w-[340px] shrink-0 overflow-y-auto border-l border-border bg-trail px-6 py-8"
          >
            {sourcesBody}
          </aside>
        )}
        {!isDesktop && !isMobile && (
          <Sheet open={sourcesOpen} onOpenChange={setSourcesOpen}>
            <SheetContent
              side="right"
              className="w-[360px] max-w-[92vw] overflow-y-auto border-l border-border bg-trail px-5 py-8 [&>button]:p-2"
            >
              <SheetTitle className="sr-only">Trail of sources</SheetTitle>
              {sourcesBody}
            </SheetContent>
          </Sheet>
        )}
      </div>
    </TrailContext.Provider>
  );
}
