'use client';

import { useState } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { AlertTriangle, ExternalLink, Loader2, MailCheck } from 'lucide-react';
import { toast } from 'sonner';

import { Button } from '@/components/ui/button';
import { AuthLayout } from '@/components/layout/AuthLayout';
import { GuestGuard } from '@/components/AuthGuard';
import {
  RESEND_COOLDOWN_SECONDS,
  ResendVerificationForm,
  checkEmailPath,
  resendLabel,
  stateFromResend,
  useResendVerification,
  type CheckEmailState,
} from '@/components/auth/ResendVerification';

function DevVerifyLink({ url }: { url: string }) {
  return (
    <div className="bg-muted/50 rounded-lg p-4 text-sm space-y-2">
      <p className="text-muted-foreground">Email delivery is disabled in this environment.</p>
      <a
        href={url}
        className="inline-flex items-center gap-1.5 text-primary font-medium hover:underline"
      >
        <ExternalLink className="size-4" />
        Click here to verify your email
      </a>
      <p className="text-xs text-muted-foreground">(This link appears only in dev mode)</p>
    </div>
  );
}

function CheckInbox({ email, state }: { email: string; state: CheckEmailState }) {
  const emailSent = state.emailSent !== false;
  const [devVerifyUrl, setDevVerifyUrl] = useState(state.devVerifyUrl);
  const [sendFailed, setSendFailed] = useState(!emailSent);
  // An email was just sent when we arrive from register / a resend, so the
  // cooldown is already running server-side.
  const initialCooldown =
    state.cooldownSeconds ?? (state.emailSent === true ? RESEND_COOLDOWN_SECONDS : 0);
  const { resend, pending, remaining, canResend } = useResendVerification(initialCooldown);

  async function handleResend() {
    const res = await resend(email);
    if (!res) return;
    setSendFailed(false);
    if (res.dev_verify_url) setDevVerifyUrl(res.dev_verify_url);
    toast.success('Verification email sent. Check your inbox.');
  }

  return (
    <div className="space-y-6 text-center">
      <div className="mx-auto w-12 h-12 rounded-full bg-teal-600/10 flex items-center justify-center">
        <MailCheck className="w-6 h-6 text-teal-600" />
      </div>
      <div className="space-y-1.5">
        <h1 className="text-2xl font-display font-semibold">Check your email</h1>
        <p className="text-sm text-muted-foreground">
          We sent a verification link to{' '}
          <span className="font-medium text-foreground break-all">{email}</span>. Click the link to
          activate your account. It expires in 1 hour.
        </p>
      </div>

      {sendFailed && (
        <div
          role="alert"
          className="flex items-start gap-2 text-left text-sm bg-amber-500/10 text-amber-700 dark:text-amber-400 rounded-lg p-3"
        >
          <AlertTriangle className="size-4 mt-0.5 shrink-0" />
          <span>
            Your account was created, but we couldn&apos;t send the verification email. Use
            &ldquo;Resend email&rdquo; below to try again.
          </span>
        </div>
      )}

      {devVerifyUrl && <DevVerifyLink url={devVerifyUrl} />}

      <div className="space-y-2">
        <Button className="w-full" size="lg" onClick={handleResend} disabled={!canResend}>
          {pending && <Loader2 className="size-4 animate-spin" />}
          {resendLabel(pending, remaining)}
        </Button>
        <p className="text-xs text-muted-foreground" aria-live="polite">
          {remaining > 0
            ? `You can request another email in ${remaining} seconds.`
            : "Didn't get it? Check your spam folder, or resend the email."}
        </p>
      </div>

      <div className="flex flex-col items-center gap-2 text-sm">
        <Link
          to="/register"
          className="text-muted-foreground hover:text-foreground transition-colors"
        >
          Wrong email? Start over
        </Link>
        <Link to="/login" className="text-muted-foreground hover:text-foreground transition-colors">
          Back to sign in
        </Link>
      </div>
    </div>
  );
}

function AskForEmail() {
  const navigate = useNavigate();
  return (
    <div className="space-y-6 text-center">
      <div className="mx-auto w-12 h-12 rounded-full bg-teal-600/10 flex items-center justify-center">
        <MailCheck className="w-6 h-6 text-teal-600" />
      </div>
      <div className="space-y-1.5">
        <h1 className="text-2xl font-display font-semibold">Verify your email</h1>
        <p className="text-sm text-muted-foreground">
          Enter the address you registered with and we&apos;ll send you a new verification link.
        </p>
      </div>
      <ResendVerificationForm
        onSent={(email, res) =>
          navigate(checkEmailPath(email), { replace: true, state: stateFromResend(res) })
        }
      />
      <Link
        to="/login"
        className="inline-flex text-sm text-muted-foreground hover:text-foreground transition-colors"
      >
        Back to sign in
      </Link>
    </div>
  );
}

export default function CheckEmailPage() {
  const [searchParams] = useSearchParams();
  const location = useLocation();
  const email = searchParams.get('email')?.trim() ?? '';
  const state = (location.state as CheckEmailState | null) ?? {};

  return (
    <GuestGuard>
      <AuthLayout>
        {email ? (
          // Remount when the address or navigation changes so timers/state reset.
          <CheckInbox key={`${email}:${location.key}`} email={email} state={state} />
        ) : (
          <AskForEmail />
        )}
      </AuthLayout>
    </GuestGuard>
  );
}
