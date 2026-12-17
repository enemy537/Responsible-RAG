'use client';

import { useState } from 'react';
import { CheckCircle2 } from 'lucide-react';
import { AppShell } from '@/components/layout/AppShell';
import { AuthGuard } from '@/components/AuthGuard';
import { ClarityFeedbackForm } from '@/components/feedback/ClarityFeedbackForm';
import { Button } from '@/components/ui/button';

export default function FeedbackPage() {
  const [showForm, setShowForm] = useState(false);
  const [submitted, setSubmitted] = useState(false);

  return (
    <AuthGuard>
      <AppShell>
        <div className="space-y-8">
          <div className="space-y-2">
            <h1 className="font-display text-3xl font-bold">Feedback</h1>
            <p className="text-lg text-muted-foreground">
              Help us improve this tool. Your feedback is anonymous and voluntary.
            </p>
          </div>

          {submitted ? (
            <div role="status" className="space-y-4">
              <div className="flex items-start gap-3">
                <CheckCircle2 className="mt-1 h-5 w-5 shrink-0 text-ochre-ink" aria-hidden />
                <div className="space-y-1">
                  <h2 className="font-display text-xl font-bold">Thank you</h2>
                  <p className="text-lg">
                    Your feedback has been recorded. It helps us make this tool better
                    for everyone, especially communities that are often underserved by
                    technology.
                  </p>
                </div>
              </div>
              <Button
                variant="outline"
                onClick={() => {
                  setSubmitted(false);
                  setShowForm(false);
                }}
              >
                Submit more feedback
              </Button>
            </div>
          ) : showForm ? (
            <ClarityFeedbackForm
              onSubmit={() => setSubmitted(true)}
              onDismiss={() => setShowForm(false)}
            />
          ) : (
            <div className="space-y-8">
              <section className="space-y-3">
                <h2 className="font-display text-xl font-bold">Share your experience</h2>
                <p className="text-lg">
                  Tell us how the AI responses have been working for you. Was the
                  language clear? Did the response address your concern?
                </p>
                <Button
                  onClick={() => setShowForm(true)}
                  className="bg-ochre text-ink hover:bg-[#E4B037]"
                >
                  Start feedback form
                </Button>
              </section>

              <hr className="border-border" />

              <section className="space-y-3">
                <h2 className="font-display text-xl font-bold">Why feedback matters</h2>
                <p className="text-lg">
                  This system is designed to serve diverse communities, including
                  people who are often underserved by technology. Your feedback helps
                  us understand whether the AI is communicating clearly and
                  respectfully for people of different backgrounds, abilities, and
                  comfort levels with technology.
                </p>
                <p className="text-lg">
                  Even brief feedback, such as a thumbs up or down or a short comment,
                  makes a real difference. All feedback is anonymized and never linked
                  to your identity unless you choose to share it.
                </p>
              </section>
            </div>
          )}
        </div>
      </AppShell>
    </AuthGuard>
  );
}
