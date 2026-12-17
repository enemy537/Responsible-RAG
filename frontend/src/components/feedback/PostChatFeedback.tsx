'use client';

import { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { ThumbsUp, ThumbsDown, X, Check } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import { cn } from '@/lib/utils';

interface PostChatFeedbackProps {
  conversationId?: string;
  onDismiss?: () => void;
}

type FeedbackState = 'idle' | 'selected' | 'submitted';

export function PostChatFeedback({
  conversationId,
  onDismiss,
}: PostChatFeedbackProps) {
  const [feedbackState, setFeedbackState] = useState<FeedbackState>('idle');
  const [thumbSelection, setThumbSelection] = useState<
    'up' | 'down' | null
  >(null);
  const [comment, setComment] = useState('');
  const [isDismissed, setIsDismissed] = useState(false);

  const handleThumbClick = (direction: 'up' | 'down') => {
    setThumbSelection(direction);
    setFeedbackState('selected');
  };

  const handleSubmit = () => {
    // In a real app, this would send feedback to the backend
    console.log('Feedback submitted:', {
      conversationId,
      thumb: thumbSelection,
      comment: comment.trim() || undefined,
    });
    setFeedbackState('submitted');
  };

  const handleDismiss = () => {
    setIsDismissed(true);
    onDismiss?.();
  };

  if (isDismissed) return null;

  return (
    <AnimatePresence>
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        exit={{ opacity: 0, y: -10 }}
        transition={{ duration: 0.16 }}
      >
        <div className="rounded-lg border border-border bg-panel p-4">
          <div>
            {feedbackState === 'submitted' ? (
              /* ── Thank you state ── */
              <motion.div
                initial={{ opacity: 0, scale: 0.95 }}
                animate={{ opacity: 1, scale: 1 }}
                role="status"
                className="flex items-center gap-2 text-base text-muted-foreground"
              >
                <Check className="w-4 h-4 text-ochre-ink" aria-hidden />
                <span>Thank you for your feedback. It helps us improve.</span>
              </motion.div>
            ) : (
              /* ── Feedback form ── */
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <p className="text-base font-bold">
                    Was this response helpful?
                  </p>
                  <button
                    type="button"
                    onClick={handleDismiss}
                    className="text-muted-foreground hover:text-foreground transition-colors inline-flex h-11 w-11 items-center justify-center rounded-md hover:bg-muted"
                    aria-label="Dismiss feedback"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>

                <div className="flex items-center gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    className={cn(
                      'gap-2',
                      thumbSelection === 'up' &&
                        'border-ochre bg-accent'
                    )}
                    onClick={() => handleThumbClick('up')}
                    aria-label="Thumbs up"
                    aria-pressed={thumbSelection === 'up'}
                  >
                    <ThumbsUp
                      className={cn(
                        'w-4 h-4',
                        thumbSelection === 'up' && 'fill-current'
                      )}
                    />
                    Helpful
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    className={cn(
                      'gap-2',
                      thumbSelection === 'down' &&
                        'border-ochre bg-accent'
                    )}
                    onClick={() => handleThumbClick('down')}
                    aria-label="Thumbs down"
                    aria-pressed={thumbSelection === 'down'}
                  >
                    <ThumbsDown
                      className={cn(
                        'w-4 h-4',
                        thumbSelection === 'down' && 'fill-current'
                      )}
                    />
                    Not helpful
                  </Button>
                </div>

                {thumbSelection && (
                  <motion.div
                    initial={{ opacity: 0, height: 0 }}
                    animate={{ opacity: 1, height: 'auto' }}
                    exit={{ opacity: 0, height: 0 }}
                    transition={{ duration: 0.2 }}
                    className="space-y-2"
                  >
                    <Textarea
                      value={comment}
                      onChange={(e) => setComment(e.target.value)}
                      placeholder="Tell us more... (optional)"
                      className="text-lg min-h-[72px] resize-y"
                      aria-label="Tell us more (optional)"
                      rows={2}
                    />
                    <div className="flex justify-end">
                      <Button
                        type="button"
                        onClick={handleSubmit}
                        className="bg-ochre text-ink hover:bg-[#E4B037]"
                      >
                        Submit
                      </Button>
                    </div>
                  </motion.div>
                )}
              </div>
            )}
          </div>
        </div>
      </motion.div>
    </AnimatePresence>
  );
}
