'use client';

import { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { ThumbsUp, ThumbsDown, X, Check } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group';
import { Label } from '@/components/ui/label';
import { Separator } from '@/components/ui/separator';
import { cn } from '@/lib/utils';

interface ClarityFeedbackFormProps {
  conversationId?: string;
  onDismiss?: () => void;
  onSubmit?: (feedback: ClarityFeedbackData) => void;
}

interface ClarityFeedbackData {
  thumbDirection: 'up' | 'down' | null;
  clarityRating: number | null;
  languageAppropriate: 'yes' | 'somewhat' | 'no' | null;
  unclearText: string;
  feelingRating: number | null;
}

const CLARITY_LABELS: Record<number, string> = {
  1: 'Not at all clear',
  2: 'Slightly clear',
  3: 'Moderately clear',
  4: 'Very clear',
  5: 'Completely clear',
};

const FEELING_OPTIONS = [
  { value: 1, label: 'Confused' },
  { value: 2, label: 'Neutral' },
  { value: 3, label: 'Pleased' },
  { value: 4, label: 'Very satisfied' },
];

/** A row of numbered trail posts. Native radios, so arrow keys and labels work. */
function PostScale({
  name,
  values,
  selected,
  onSelect,
  labels,
  legendId,
}: {
  name: string;
  values: number[];
  selected: number | null;
  onSelect: (v: number) => void;
  labels: Record<number, string>;
  legendId: string;
}) {
  return (
    <div>
      <div role="radiogroup" aria-labelledby={legendId} className="flex flex-wrap gap-2">
        {values.map((n) => (
          <label key={n} className="cursor-pointer">
            <input
              type="radio"
              name={name}
              value={n}
              checked={selected === n}
              onChange={() => onSelect(n)}
              className="peer sr-only"
              aria-label={`${n}, ${labels[n]}`}
            />
            <span
              aria-hidden
              className="flex h-14 w-12 items-center justify-center rounded-t-full rounded-b-md border border-input bg-panel text-lg font-bold tabular-nums transition-colors duration-150 hover:bg-accent peer-checked:border-ochre peer-checked:bg-ochre peer-checked:text-ink peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-ring motion-reduce:transition-none"
            >
              {n}
            </span>
          </label>
        ))}
      </div>
      <p className="mt-2 min-h-6 text-base text-muted-foreground" aria-live="polite">
        {selected ? labels[selected] : ''}
      </p>
    </div>
  );
}

export function ClarityFeedbackForm({
  conversationId,
  onDismiss,
  onSubmit,
}: ClarityFeedbackFormProps) {
  const [thumbDirection, setThumbDirection] = useState<'up' | 'down' | null>(
    null
  );
  const [clarityRating, setClarityRating] = useState<number | null>(null);
  const [languageAppropriate, setLanguageAppropriate] = useState<
    'yes' | 'somewhat' | 'no' | null
  >(null);
  const [unclearText, setUnclearText] = useState('');
  const [feelingRating, setFeelingRating] = useState<number | null>(null);
  const [isSubmitted, setIsSubmitted] = useState(false);
  const [isDismissed, setIsDismissed] = useState(false);

  const handleDismiss = () => {
    setIsDismissed(true);
    onDismiss?.();
  };

  const handleSubmit = () => {
    const feedback: ClarityFeedbackData = {
      thumbDirection,
      clarityRating,
      languageAppropriate,
      unclearText: unclearText.trim() || '',
      feelingRating,
    };

    console.log('Clarity feedback submitted:', {
      conversationId,
      ...feedback,
    });

    onSubmit?.(feedback);
    setIsSubmitted(true);
  };

  if (isDismissed) return null;

  return (
    <AnimatePresence>
      <motion.div
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        exit={{ opacity: 0 }}
        transition={{ duration: 0.16 }}
        className="rounded-lg border border-border bg-panel p-5 sm:p-6"
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="font-display text-xl font-bold">Help us improve</h2>
            <p className="mt-1 text-base text-muted-foreground">
              These questions are optional and take about 30 seconds. No
              identifying information is collected.
            </p>
          </div>
          <button
            type="button"
            onClick={handleDismiss}
            className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-md text-muted-foreground hover:bg-muted hover:text-foreground"
            aria-label="Dismiss feedback form"
          >
            <X className="h-5 w-5" aria-hidden />
          </button>
        </div>

        <div className="mt-6">
          {isSubmitted ? (
            <div role="status" className="flex items-start gap-3 py-2">
              <Check className="mt-1 h-5 w-5 shrink-0 text-ochre-ink" aria-hidden />
              <div>
                <p className="text-lg font-bold">Thank you for your feedback</p>
                <p className="text-base text-muted-foreground">
                  Your input helps us make this tool better for everyone.
                </p>
              </div>
            </div>
          ) : (
            <div className="space-y-6">
              <div className="space-y-2">
                <p id="overall-label" className="text-lg font-bold">Overall impression</p>
                <div className="flex flex-wrap items-center gap-2" role="group" aria-labelledby="overall-label">
                  <Button
                    type="button"
                    variant="outline"
                    className={cn('gap-2', thumbDirection === 'up' && 'border-ochre bg-accent')}
                    onClick={() => setThumbDirection('up')}
                    aria-pressed={thumbDirection === 'up'}
                    aria-label="Positive response"
                  >
                    <ThumbsUp className="h-4 w-4" aria-hidden />
                    Helpful
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    className={cn('gap-2', thumbDirection === 'down' && 'border-ochre bg-accent')}
                    onClick={() => setThumbDirection('down')}
                    aria-pressed={thumbDirection === 'down'}
                    aria-label="Negative response"
                  >
                    <ThumbsDown className="h-4 w-4" aria-hidden />
                    Not helpful
                  </Button>
                </div>
              </div>

              <Separator />

              <div className="space-y-2">
                <p id="clarity-label" className="text-lg font-bold">
                  Did the response clearly address your concern?
                </p>
                <PostScale
                  name="clarity"
                  legendId="clarity-label"
                  values={[1, 2, 3, 4, 5]}
                  labels={CLARITY_LABELS}
                  selected={clarityRating}
                  onSelect={setClarityRating}
                />
              </div>

              <Separator />

              <div className="space-y-3">
                <p id="lang-label" className="text-lg font-bold">
                  Did the language feel appropriate for you?
                </p>
                <RadioGroup
                  aria-labelledby="lang-label"
                  value={languageAppropriate ?? ''}
                  onValueChange={(val) =>
                    setLanguageAppropriate(val as 'yes' | 'somewhat' | 'no')
                  }
                  className="space-y-2"
                >
                  {[
                    { value: 'yes', label: 'Yes, it was clear and natural' },
                    { value: 'somewhat', label: 'Somewhat: it was okay but could be better' },
                    { value: 'no', label: 'No, it felt off or confusing' },
                  ].map((opt) => (
                    <div key={opt.value} className="flex items-center gap-3">
                      <RadioGroupItem value={opt.value} id={`lang-${opt.value}`} />
                      <Label htmlFor={`lang-${opt.value}`} className="cursor-pointer text-base font-normal">
                        {opt.label}
                      </Label>
                    </div>
                  ))}
                </RadioGroup>
              </div>

              <Separator />

              <div className="space-y-2">
                <Label className="text-lg font-bold" htmlFor="unclear-text">
                  Was anything unclear or confusing?{' '}
                  <span className="font-normal text-muted-foreground">(optional)</span>
                </Label>
                <Textarea
                  id="unclear-text"
                  value={unclearText}
                  onChange={(e) => setUnclearText(e.target.value)}
                  placeholder="Tell us what could be clearer..."
                  className="min-h-[96px] resize-y text-lg"
                  rows={3}
                />
              </div>

              <Separator />

              <div className="space-y-2">
                <p id="feeling-label" className="text-lg font-bold">
                  How did you feel during this conversation?{' '}
                  <span className="font-normal text-muted-foreground">(optional)</span>
                </p>
                <PostScale
                  name="feeling"
                  legendId="feeling-label"
                  values={FEELING_OPTIONS.map((f) => f.value)}
                  labels={Object.fromEntries(FEELING_OPTIONS.map((f) => [f.value, f.label]))}
                  selected={feelingRating}
                  onSelect={setFeelingRating}
                />
              </div>

              <div className="flex justify-end pt-1">
                <Button
                  type="button"
                  onClick={handleSubmit}
                  className="bg-ochre text-ink hover:bg-[#E4B037]"
                >
                  Submit feedback
                </Button>
              </div>
            </div>
          )}
        </div>
      </motion.div>
    </AnimatePresence>
  );
}
