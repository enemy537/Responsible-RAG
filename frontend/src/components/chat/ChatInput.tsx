'use client';

import { useState, useRef, useCallback, useEffect, type KeyboardEvent } from 'react';
import { Lock } from 'lucide-react';
import { cn } from '@/lib/utils';
import { useConsentStore } from '@/stores/consentStore';
import { Link } from 'react-router-dom';

interface ChatInputProps {
  onSend: (content: string) => void;
  disabled?: boolean;
  /** 'dock' sits at the foot of the reading column; 'centred' sits in the empty state. */
  variant?: 'dock' | 'centred';
}

const MAX_CHARS = 4000;
const SHOW_COUNT_THRESHOLD = 500;

export function ChatInput({ onSend, disabled = false, variant = 'dock' }: ChatInputProps) {
  const [value, setValue] = useState('');
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const { profileMode } = useConsentStore();

  // Auto-resize textarea
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    const lineHeight = parseFloat(getComputedStyle(el).lineHeight) || 28;
    const maxHeight = lineHeight * 5;
    el.style.height = `${Math.min(el.scrollHeight, maxHeight)}px`;
  }, [value]);

  const canSend = value.trim().length > 0 && !disabled && value.length <= MAX_CHARS;

  const handleSend = useCallback(() => {
    if (!canSend) return;
    onSend(value.trim());
    setValue('');
    // Return focus to input after send
    requestAnimationFrame(() => {
      textareaRef.current?.focus();
    });
  }, [canSend, onSend, value]);

  const handleKeyDown = useCallback(
    (e: KeyboardEvent<HTMLTextAreaElement>) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        handleSend();
      }
    },
    [handleSend]
  );

  const dock = variant === 'dock';

  return (
    <div className={cn(dock ? 'border-t border-border bg-background px-4 sm:px-8 lg:px-12 pt-4 pb-5' : 'w-full')}>
      <div className={cn(dock && 'max-w-[760px] mx-auto')}>
        <div className="flex items-end gap-3">
          <textarea
            ref={textareaRef}
            value={value}
            onChange={(e) => {
              if (e.target.value.length <= MAX_CHARS) setValue(e.target.value);
            }}
            onKeyDown={handleKeyDown}
            placeholder="Ask a question…"
            disabled={disabled}
            rows={1}
            className={cn(
              'flex-1 min-w-0 resize-none rounded-lg border-2 border-primary bg-panel px-4 py-3 text-lg leading-7',
              'placeholder:text-muted-foreground disabled:opacity-60',
              'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring',
              'max-h-[168px] overflow-y-auto custom-scrollbar',
            )}
            aria-label="Your question"
          />
          <button
            type="button"
            onClick={handleSend}
            disabled={!canSend}
            className="h-14 min-w-24 shrink-0 rounded-lg bg-ochre px-5 text-lg font-bold text-ink transition-colors hover:bg-[#E4B037] disabled:opacity-50 disabled:cursor-not-allowed"
          >
            Ask
          </button>
        </div>

        <div className="flex items-center justify-between gap-3 mt-2 px-1 text-sm text-muted-foreground">
          <p>
            {profileMode === 'general' ? (
              <span className="inline-flex items-center gap-1.5">
                <Lock className="w-3.5 h-3.5" aria-hidden />
                General mode: no personal data is stored or used.
              </span>
            ) : (
              <span>
                Answers are personalized to your profile.{' '}
                <Link to="/profile" className="text-primary underline">
                  Edit profile
                </Link>
              </span>
            )}
          </p>
          {value.length > SHOW_COUNT_THRESHOLD && (
            <span
              className={cn(
                'tabular-nums',
                value.length > MAX_CHARS * 0.9 ? 'text-rust font-bold' : 'text-muted-foreground'
              )}
            >
              {value.length}/{MAX_CHARS}
            </span>
          )}
        </div>
      </div>
    </div>
  );
}
