'use client';

import { Children, Fragment, useMemo, useState, useCallback, type ReactNode } from 'react';
import ReactMarkdown from 'react-markdown';
import rehypeHighlight from 'rehype-highlight';
import { Copy, Check, ThumbsUp, ThumbsDown, SignpostBig, TriangleAlert, ListTree } from 'lucide-react';
import { cn } from '@/lib/utils';
import type { Citation, Message } from '@/types/chat';
import { TrailPost } from '@/components/chat/TrailPost';

/**
 * The backend answers with a fixed sentence when retrieval finds nothing
 * (guardrails.DECLINE_TEMPLATE) and never attaches sources to it. The chat DTO
 * carries no `declined` flag, so a decline is an assistant reply with no
 * citations that opens with that sentence. Failed requests are added locally
 * with a `msg-error-` id.
 */
const DECLINE_PREFIX = 'I could not find verified sources';

export type MessageKind = 'answer' | 'unverified' | 'decline' | 'error';

export function messageKind(message: Message): MessageKind {
  if (message.role !== 'assistant') return 'answer';
  if (message.id.startsWith('msg-error-')) return 'error';
  if (message.citations.length === 0 && message.content.trimStart().startsWith(DECLINE_PREFIX)) {
    return 'decline';
  }
  if (message.unverified && message.citations.length === 0) return 'unverified';
  return 'answer';
}

interface MessageBubbleProps {
  message: Message;
  /** True when this answer's sources are the ones shown in the trail column. */
  selected?: boolean;
  onShowSources?: () => void;
  /** Rendered under the answer (mobile: the source list lives here). */
  children?: ReactNode;
}

export function MessageBubble({ message, selected, onShowSources, children }: MessageBubbleProps) {
  if (message.role === 'user') {
    return <UserBubble content={message.content} />;
  }
  return (
    <AssistantPanel
      message={message}
      selected={selected ?? false}
      onShowSources={onShowSources}
    >
      {children}
    </AssistantPanel>
  );
}

/** Style inline [n] / [n, m] citation markers as trail posts (display only; [n] = nth retrieved chunk).
 *  Adjacent posts and the punctuation right after them stay on one line, so a full stop never wraps alone. */
const POST_GROUP = /(\S*(?:\s*\[\d+(?:\s*,\s*\d+)*\])+[.,;:!?)]*)/g;

function withPosts(children: ReactNode, messageId: string, citations: Citation[]): ReactNode {
  return Children.map(children, (child) => {
    if (typeof child !== 'string') return child;
    return child.split(POST_GROUP).map((part, i) => {
      if (i % 2 === 0) return <Fragment key={i}>{part}</Fragment>;
      const word = part.match(/^\S*?(?=\s*\[)/)?.[0] ?? '';
      const numbers = [...part.slice(word.length).matchAll(/\d+/g)].map((m) => Number(m[0]));
      const trailing = part.match(/[.,;:!?)]*$/)?.[0] ?? '';
      return (
        <span key={i} className="whitespace-nowrap">
          {word}
          {numbers.map((n) => (
            <TrailPost key={n} messageId={messageId} n={n} citation={citations.find((c) => c.number === n)} />
          ))}
          {trailing}
        </span>
      );
    });
  });
}

function UserBubble({ content }: { content: string }) {
  return (
    <div className="flex justify-end">
      <p className="max-w-[85%] sm:max-w-[520px] bg-secondary text-secondary-foreground px-[18px] py-3 rounded-[16px_16px_4px_16px] text-lg leading-snug whitespace-pre-wrap break-words">
        <span className="sr-only">Your question: </span>
        {content}
      </p>
    </div>
  );
}

function AssistantPanel({
  message,
  selected,
  onShowSources,
  children,
}: {
  message: Message;
  selected: boolean;
  onShowSources?: () => void;
  children?: ReactNode;
}) {
  const { content, citations, isStreaming = false } = message;
  const kind = messageKind(message);
  const [copied, setCopied] = useState(false);
  const [reaction, setReaction] = useState<'up' | 'down' | null>(null);

  const handleCopy = useCallback(() => {
    navigator.clipboard.writeText(content).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    });
  }, [content]);

  const markdownComponents = useMemo(
    () => ({
      p: ({ children }: { children?: ReactNode }) => <p>{withPosts(children, message.id, citations)}</p>,
      li: ({ children }: { children?: ReactNode }) => <li>{withPosts(children, message.id, citations)}</li>,
    }),
    [message.id, citations],
  );

  const frame =
    kind === 'answer' || kind === 'unverified'
      ? 'border border-border'
      : 'border-2 border-rust';

  return (
    <article
      className={cn('rounded-[10px] bg-panel px-5 sm:px-7 pt-6 pb-3 w-full', frame)}
      aria-live={isStreaming ? 'polite' : undefined}
      aria-label={
        kind === 'decline'
          ? 'Answer: no source found'
          : kind === 'unverified'
            ? 'Answer without cited sources'
            : kind === 'error'
              ? 'Error'
              : 'Answer'
      }
    >
      {kind === 'unverified' && (
        <div className="flex items-start gap-3 mb-3 text-ochre-ink">
          <SignpostBig className="w-6 h-6 shrink-0 mt-0.5" aria-hidden />
          <p className="font-sans font-bold text-lg leading-snug">
            Off the trail. This answer cites no source from the knowledge base, so treat it with caution.
          </p>
        </div>
      )}
      {(kind === 'decline' || kind === 'error') && (
        <div className="flex items-start gap-3 mb-3 text-rust">
          {kind === 'decline' ? (
            <SignpostBig className="w-6 h-6 shrink-0 mt-0.5" aria-hidden />
          ) : (
            <TriangleAlert className="w-6 h-6 shrink-0 mt-0.5" aria-hidden />
          )}
          <p className="font-sans font-bold text-lg leading-snug">
            {kind === 'decline'
              ? 'Trail closed. No source in the knowledge base covers this.'
              : 'Something went wrong. Your question was not answered.'}
          </p>
        </div>
      )}

      <div className="chat-prose">
        <ReactMarkdown rehypePlugins={[rehypeHighlight]} components={markdownComponents}>
          {content}
        </ReactMarkdown>
        {isStreaming && <StreamingCursor />}
      </div>

      {!isStreaming && (
        <div className="flex flex-wrap items-center justify-between gap-2 mt-4 pt-2 border-t border-border">
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex items-center gap-1.5 rounded-md px-2 min-h-8 text-sm text-muted-foreground hover:text-foreground hover:bg-muted transition-colors"
              aria-label="Copy message"
            >
              {copied ? <Check className="w-4 h-4" aria-hidden /> : <Copy className="w-4 h-4" aria-hidden />}
              {copied ? 'Copied' : 'Copy'}
            </button>
            {citations.length > 0 && onShowSources && (
              <button
                type="button"
                onClick={onShowSources}
                aria-pressed={selected}
                className={cn(
                  'inline-flex items-center gap-1.5 rounded-md px-2 min-h-8 text-sm hover:bg-muted transition-colors',
                  selected ? 'text-foreground font-bold' : 'text-muted-foreground hover:text-foreground',
                )}
              >
                <ListTree className="w-4 h-4" aria-hidden />
                Sources ({citations.length})
              </button>
            )}
          </div>

          {kind === 'answer' && (
            <div className="flex items-center gap-1">
              <button
                type="button"
                className={cn(
                  'inline-flex items-center justify-center w-8 h-8 rounded-md transition-colors hover:bg-muted',
                  reaction === 'up' ? 'text-primary bg-secondary' : 'text-muted-foreground',
                )}
                onClick={() => setReaction(reaction === 'up' ? null : 'up')}
                aria-pressed={reaction === 'up'}
                aria-label="Thumbs up"
              >
                <ThumbsUp className="w-4 h-4" aria-hidden />
              </button>
              <button
                type="button"
                className={cn(
                  'inline-flex items-center justify-center w-8 h-8 rounded-md transition-colors hover:bg-muted',
                  reaction === 'down' ? 'text-rust bg-secondary' : 'text-muted-foreground',
                )}
                onClick={() => setReaction(reaction === 'down' ? null : 'down')}
                aria-pressed={reaction === 'down'}
                aria-label="Thumbs down"
              >
                <ThumbsDown className="w-4 h-4" aria-hidden />
              </button>
            </div>
          )}
        </div>
      )}

      {!isStreaming && children}
    </article>
  );
}

function StreamingCursor() {
  return (
    <span
      className="inline-block w-0.5 h-5 bg-foreground ml-0.5 align-text-bottom animate-blink"
      aria-hidden
    />
  );
}
