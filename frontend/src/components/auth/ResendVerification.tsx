'use client';

import { useCallback, useEffect, useId, useState } from 'react';
import { Loader2 } from 'lucide-react';
import { toast } from 'sonner';

import { api, ApiError, type ResendVerificationResponseDTO } from '@/lib/api';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';

/** Default resend cooldown, mirrors the backend's per-user limit. */
export const RESEND_COOLDOWN_SECONDS = 60;

/** Router state handed to `/auth/check-email`. */
export interface CheckEmailState {
  /** Direct verification link, only returned when email delivery is disabled (dev). */
  devVerifyUrl?: string;
  /** False when the account exists but the verification email failed to send. */
  emailSent?: boolean;
  /** Seconds left before another resend is allowed (an email was just sent). */
  cooldownSeconds?: number;
}

/** Build the check-email URL for an address. */
export function checkEmailPath(email: string): string {
  return `/auth/check-email?email=${encodeURIComponent(email)}`;
}

/** Router state describing a resend that just succeeded. */
export function stateFromResend(res: ResendVerificationResponseDTO): CheckEmailState {
  return {
    devVerifyUrl: res.dev_verify_url,
    emailSent: true,
    cooldownSeconds: res.cooldown_seconds > 0 ? res.cooldown_seconds : RESEND_COOLDOWN_SECONDS,
  };
}

/** A countdown in whole seconds that can be (re)started. */
export function useCooldown(initialSeconds = 0) {
  const [deadline, setDeadline] = useState(() =>
    initialSeconds > 0 ? Date.now() + initialSeconds * 1000 : 0,
  );
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    if (deadline === 0) return;
    const id = window.setInterval(() => {
      const t = Date.now();
      setNow(t);
      if (t >= deadline) window.clearInterval(id);
    }, 250);
    return () => window.clearInterval(id);
  }, [deadline]);

  const start = useCallback((seconds: number) => {
    const t = Date.now();
    setNow(t);
    setDeadline(t + seconds * 1000);
  }, []);

  const remaining = deadline === 0 ? 0 : Math.max(0, Math.ceil((deadline - now) / 1000));
  return { remaining, start };
}

/** Pull "N seconds" out of a 429 detail, falling back to the default cooldown. */
function cooldownFromError(err: ApiError): number {
  const match = /(\d+)\s*s(?:ec|econds?)?\b/i.exec(err.message);
  const seconds = match ? Number(match[1]) : NaN;
  return Number.isFinite(seconds) && seconds > 0 ? seconds : RESEND_COOLDOWN_SECONDS;
}

/**
 * Resend-verification action with cooldown handling.
 *
 * Returns the response on success, or `null` when the request failed (the
 * failure is already surfaced via toast and, for 429s, the cooldown).
 */
export function useResendVerification(initialCooldown = 0) {
  const { remaining, start } = useCooldown(initialCooldown);
  const [pending, setPending] = useState(false);

  const resend = useCallback(
    async (email: string): Promise<ResendVerificationResponseDTO | null> => {
      setPending(true);
      try {
        const res = await api.auth.resendVerification(email);
        start(res.cooldown_seconds > 0 ? res.cooldown_seconds : RESEND_COOLDOWN_SECONDS);
        return res;
      } catch (err) {
        if (err instanceof ApiError && err.code === 'resend_cooldown') {
          const seconds = cooldownFromError(err);
          start(seconds);
          toast.error(`Please wait ${seconds} seconds before requesting another email.`);
        } else {
          toast.error(err instanceof Error ? err.message : 'Could not resend the email.');
        }
        return null;
      } finally {
        setPending(false);
      }
    },
    [start],
  );

  return { resend, pending, remaining, canResend: !pending && remaining === 0 };
}

/** Button label shared by every resend control. */
export function resendLabel(pending: boolean, remaining: number, idle = 'Resend email') {
  if (pending) return 'Sending…';
  if (remaining > 0) return `Resend in ${remaining}s`;
  return idle;
}

interface ResendVerificationFormProps {
  /** Pre-filled address. */
  defaultEmail?: string;
  /** Submit button label when idle. */
  submitLabel?: string;
  /** Called after a successful resend. */
  onSent: (email: string, res: ResendVerificationResponseDTO) => void;
}

/** Email input + resend button, for screens that don't already know the address. */
export function ResendVerificationForm({
  defaultEmail = '',
  submitLabel = 'Send verification email',
  onSent,
}: ResendVerificationFormProps) {
  const inputId = useId();
  const [email, setEmail] = useState(defaultEmail);
  const [error, setError] = useState<string | null>(null);
  const { resend, pending, remaining, canResend } = useResendVerification();

  async function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const value = email.trim();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value)) {
      setError('Enter a valid email address.');
      return;
    }
    setError(null);
    const res = await resend(value);
    if (res) onSent(value, res);
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-4 text-left" noValidate>
      <div className="space-y-2">
        <Label htmlFor={inputId}>Email address</Label>
        <Input
          id={inputId}
          type="email"
          placeholder="you@example.com"
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? `${inputId}-error` : undefined}
        />
        {error && (
          <p id={`${inputId}-error`} className="text-base text-destructive">
            {error}
          </p>
        )}
      </div>
      <Button type="submit" className="w-full" size="lg" disabled={!canResend}>
        {pending && <Loader2 className="size-5 animate-spin" />}
        <span aria-live="polite">{resendLabel(pending, remaining, submitLabel)}</span>
      </Button>
    </form>
  );
}
