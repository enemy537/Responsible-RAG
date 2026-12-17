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
    <div className="bg-muted rounded-[10px] p-4 text-base space-y-2">
      <p className="text-muted-foreground">Email delivery is disabled in this environment.</p>
      <a
        href={url}
        className="inline-flex items-center gap-1.5 text-foreground font-bold underline"
      >
        <ExternalLink className="size-4" />
        Click here to verify your email
      </a>
      <p className="text-sm text-muted-foreground">(This link appears only in dev mode)</p>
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
    <div className="space-y-6">
      <MailCheck className="size-8 text-primary" aria-hidden="true" />
      <div className="space-y-1.5">
        <h1 className="text-3xl font-display font-bold">Check your email</h1>
        <p className="text-base text-muted-foreground">
          We sent a verification link to{' '}
          <span className="font-bold text-foreground break-all">{email}</span>. Click the link to
          activate your account. It expires in 1 hour.
        </p>
      </div>

      {sendFailed && (
        <div
          role="alert"
          className="flex items-start gap-2 text-left text-base border border-ochre-ink text-foreground rounded-[10px] p-3"
        >
          <AlertTriangle className="size-5 mt-0.5 shrink-0 text-ochre-ink" />
          <span>
            Your account was created, but we couldn&apos;t send the verification email. Use
            &ldquo;Resend email&rdquo; below to try again.
          </span>
        </div>
      )}

      {devVerifyUrl && <DevVerifyLink url={devVerifyUrl} />}

      <div className="space-y-2">
        <Button className="w-full" size="lg" onClick={handleResend} disabled={!canResend}>
          {pending && <Loader2 className="size-5 animate-spin" />}
          {resendLabel(pending, remaining)}
        </Button>
        <p className="text-sm text-muted-foreground" aria-live="polite">
          {remaining > 0
            ? `You can request another email in ${remaining} seconds.`
            : "Didn't get it? Check your spam folder, or resend the email."}
        </p>
      </div>

      <div className="flex flex-col items-start gap-2 text-base">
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
    <div className="space-y-6">
      <MailCheck className="size-8 text-primary" aria-hidden="true" />
      <div className="space-y-1.5">
        <h1 className="text-3xl font-display font-bold">Verify your email</h1>
        <p className="text-base text-muted-foreground">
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
        className="inline-flex text-base text-muted-foreground hover:text-foreground transition-colors"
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
