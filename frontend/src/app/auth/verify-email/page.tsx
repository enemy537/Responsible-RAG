'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom';
import { AlertTriangle, CheckCircle2, Clock, Loader2, MailX } from 'lucide-react';
import { toast } from 'sonner';

import { Button } from '@/components/ui/button';
import { AuthLayout } from '@/components/layout/AuthLayout';
import {
  ResendVerificationForm,
  checkEmailPath,
  stateFromResend,
} from '@/components/auth/ResendVerification';
import { useAuthStore, type AuthUser } from '@/hooks/useAuth';
import { useConsentStore } from '@/stores/consentStore';
import { api, ApiError } from '@/lib/api';

/** Decode a JWT payload without verifying the signature. */
function decodeJwt(token: string): Record<string, unknown> {
  return JSON.parse(atob(token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')));
}

type Status =
  | { kind: 'verifying' }
  | { kind: 'expired' }
  | { kind: 'invalid' }
  | { kind: 'already_verified' }
  | { kind: 'error'; message: string; requestId?: string };

function IconBadge({ tone, children }: { tone: 'teal' | 'amber' | 'rose'; children: React.ReactNode }) {
  const tones = {
    teal: 'bg-teal-600/10 text-teal-600',
    amber: 'bg-amber-500/10 text-amber-600',
    rose: 'bg-rose-500/10 text-rose-600',
  } as const;
  return (
    <div
      className={`mx-auto w-12 h-12 rounded-full flex items-center justify-center ${tones[tone]}`}
      aria-hidden="true"
    >
      {children}
    </div>
  );
}

function BackToSignIn() {
  return (
    <Link
      to="/login"
      className="inline-flex text-sm text-muted-foreground hover:text-foreground transition-colors"
    >
      Back to sign in
    </Link>
  );
}

export default function VerifyEmailPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const token = searchParams.get('token');
  const login = useAuthStore((s) => s.login);
  const loginAsNewUser = useAuthStore((s) => s.loginAsNewUser);
  const resetConsent = useConsentStore((s) => s.reset);
  const [status, setStatus] = useState<Status>({ kind: 'verifying' });
  const calledRef = useRef(false);

  const verify = useCallback(
    async (verificationToken: string) => {
      setStatus({ kind: 'verifying' });
      let res;
      try {
        res = await api.auth.verifyEmail(verificationToken);
      } catch (err) {
        if (err instanceof ApiError) {
          if (err.code === 'verification_expired') return setStatus({ kind: 'expired' });
          if (err.code === 'verification_invalid') return setStatus({ kind: 'invalid' });
          if (err.code === 'already_verified') return setStatus({ kind: 'already_verified' });
          return setStatus({ kind: 'error', message: err.message, requestId: err.requestId });
        }
        return setStatus({
          kind: 'error',
          message: err instanceof Error ? err.message : 'Something went wrong.',
        });
      }

      const onboarding = res.onboarding === true;
      let role: AuthUser['role'] = 'user';
      let email = '';
      try {
        const payload = decodeJwt(res.access_token);
        role = payload.role === 'admin' ? 'admin' : 'user';
        email = typeof payload.sub === 'string' ? payload.sub : '';
      } catch {
        // Malformed token payload: fall back to /me below.
      }

      const buildUser = (displayName: string): AuthUser => ({
        id: email,
        email,
        displayName,
        role,
        emailVerified: true,
      });
      const signIn = (user: AuthUser) =>
        onboarding ? loginAsNewUser(user, res.access_token) : login(user, res.access_token);

      if (onboarding) resetConsent();
      // Store the token first so the /me call is authenticated.
      signIn(buildUser(email.split('@')[0]));
      try {
        const profile = await api.auth.me();
        email = email || profile.email;
        signIn(buildUser(profile.name || email.split('@')[0]));
      } catch {
        // Keep the provisional name; the profile can be refreshed later.
      }

      toast.success('Email verified! Welcome aboard.');
      if (onboarding) navigate('/onboarding/welcome', { replace: true });
      else navigate(role === 'admin' ? '/admin' : '/chat', { replace: true });
    },
    [login, loginAsNewUser, resetConsent, navigate],
  );

  useEffect(() => {
    // Tokens are single-use: guard against StrictMode's double effect run.
    if (!token || calledRef.current) return;
    calledRef.current = true;
    void verify(token);
  }, [token, verify]);

  if (!token) return <Navigate to="/auth/check-email" replace />;

  const onResent = (email: string, res: Parameters<typeof stateFromResend>[0]) =>
    navigate(checkEmailPath(email), { replace: true, state: stateFromResend(res) });

  let content: React.ReactNode;
  switch (status.kind) {
    case 'verifying':
      content = (
        <div className="space-y-6 text-center" role="status" aria-live="polite">
          <IconBadge tone="teal">
            <Loader2 className="w-6 h-6 animate-spin" />
          </IconBadge>
          <div className="space-y-1.5">
            <h1 className="text-2xl font-display font-semibold">Verifying your email…</h1>
            <p className="text-sm text-muted-foreground">This only takes a moment.</p>
          </div>
        </div>
      );
      break;

    case 'expired':
    case 'invalid': {
      const expired = status.kind === 'expired';
      content = (
        <div className="space-y-6 text-center">
          <IconBadge tone="amber">
            {expired ? <Clock className="w-6 h-6" /> : <MailX className="w-6 h-6" />}
          </IconBadge>
          <div className="space-y-1.5" role="alert">
            <h1 className="text-2xl font-display font-semibold">
              {expired ? 'Link expired' : 'Link invalid or already used'}
            </h1>
            <p className="text-sm text-muted-foreground">
              {expired
                ? 'Verification links are valid for 1 hour. Enter your email and we’ll send you a new one.'
                : 'This link can’t be used, possibly because a newer link was sent. Enter your email to get a fresh one.'}
            </p>
          </div>
          <ResendVerificationForm submitLabel="Send a new link" onSent={onResent} />
          <BackToSignIn />
        </div>
      );
      break;
    }

    case 'already_verified':
      content = (
        <div className="space-y-6 text-center">
          <IconBadge tone="teal">
            <CheckCircle2 className="w-6 h-6" />
          </IconBadge>
          <div className="space-y-1.5" role="status">
            <h1 className="text-2xl font-display font-semibold">Already verified</h1>
            <p className="text-sm text-muted-foreground">
              Your email address is already verified. Sign in to continue.
            </p>
          </div>
          <Button className="w-full" size="lg" onClick={() => navigate('/login', { replace: true })}>
            Go to sign in
          </Button>
        </div>
      );
      break;

    case 'error':
      content = (
        <div className="space-y-6 text-center">
          <IconBadge tone="rose">
            <AlertTriangle className="w-6 h-6" />
          </IconBadge>
          <div className="space-y-1.5" role="alert">
            <h1 className="text-2xl font-display font-semibold">We couldn&apos;t verify your email</h1>
            <p className="text-sm text-muted-foreground">{status.message}</p>
            {status.requestId && (
              <p className="text-xs text-muted-foreground">
                Reference: <code className="font-mono">{status.requestId}</code>
              </p>
            )}
          </div>
          <Button className="w-full" size="lg" onClick={() => void verify(token)}>
            Try again
          </Button>
          <BackToSignIn />
        </div>
      );
      break;
  }

  return <AuthLayout>{content}</AuthLayout>;
}
