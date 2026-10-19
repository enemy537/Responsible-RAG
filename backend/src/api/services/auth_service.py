"""Simple auth service — direct MongoDB ops, no classes. Matches fastapi_auth."""

import logging
import secrets
import smtplib
from dataclasses import dataclass
from datetime import UTC, datetime
from email.message import Message
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from urllib.parse import quote, urlencode

import bcrypt as _bcrypt
import httpx
import jwt as pyjwt

from src.core.config import get_settings

logger = logging.getLogger(__name__)

_SMTP_TIMEOUT_SECONDS = 15

# ── Password ──────────────────────────────────────────────────────────────────

def hash_password(password: str) -> str:
    return _bcrypt.hashpw(password.encode(), _bcrypt.gensalt()).decode()

def verify_password(plain: str, hashed: str) -> bool:
    return _bcrypt.checkpw(plain.encode(), hashed.encode())

# ── JWT ───────────────────────────────────────────────────────────────────────

def _now() -> int:
    return int(datetime.now(UTC).timestamp())

def create_token(data: dict, expires_delta: int | None = None) -> str:
    settings = get_settings()
    to_encode = data.copy()
    expire = _now() + (expires_delta if expires_delta is not None else settings.auth_token_expire_minutes * 60)
    to_encode["exp"] = expire
    return pyjwt.encode(to_encode, settings.auth_secret_key, algorithm=settings.auth_algorithm)

def decode_token(token: str) -> dict | None:
    settings = get_settings()
    try:
        return pyjwt.decode(token, settings.auth_secret_key, algorithms=[settings.auth_algorithm])
    except pyjwt.PyJWTError:
        return None

# ── Google OAuth ──────────────────────────────────────────────────────────────

_GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
_GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
_GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"

def get_google_auth_url() -> str:
    settings = get_settings()
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "access_type": "offline",
        "prompt": "consent",
    }
    return f"{_GOOGLE_AUTH_URL}?{urlencode(params)}"

async def exchange_google_code(code: str) -> dict:
    settings = get_settings()
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            _GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": settings.google_redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        resp.raise_for_status()
        return resp.json()

async def get_google_user(access_token: str) -> dict:
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            _GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        resp.raise_for_status()
        return resp.json()

# ── Email verification ────────────────────────────────────────────────────────

VERIFY_TOKEN_TTL_SECONDS = 60 * 60


class VerificationTokenError(Exception):
    """A verification token was rejected; ``expired`` separates the two cases."""

    def __init__(self, expired: bool) -> None:
        self.expired = expired
        super().__init__("expired" if expired else "invalid")


def create_verification_token(email: str) -> tuple[str, str]:
    """Return ``(token, jti)``; the jti is stored on the user to make it single-use."""
    jti = secrets.token_urlsafe(16)
    token = create_token(
        {"sub": email, "purpose": "verify", "jti": jti},
        expires_delta=VERIFY_TOKEN_TTL_SECONDS,
    )
    return token, jti


def decode_verification_token(token: str) -> dict:
    """Decode a verification token, raising :class:`VerificationTokenError`."""
    settings = get_settings()
    try:
        payload = pyjwt.decode(
            token, settings.auth_secret_key, algorithms=[settings.auth_algorithm]
        )
    except pyjwt.ExpiredSignatureError as exc:
        raise VerificationTokenError(expired=True) from exc
    except pyjwt.PyJWTError as exc:
        raise VerificationTokenError(expired=False) from exc
    if payload.get("purpose") != "verify" or not payload.get("sub") or not payload.get("jti"):
        raise VerificationTokenError(expired=False)
    return payload


def build_verify_url(token: str) -> str:
    """Frontend page that consumes the token via ``POST /auth/verify-email``."""
    return f"{get_settings().frontend_url}/auth/verify-email?token={quote(token)}"


def send_verification_email(to_email: str, token: str) -> bool:
    """Send the verification link; returns whether the email was delivered."""
    verify_url = build_verify_url(token)
    if not email_delivery_enabled():
        logger.info("SMTP not configured — verification URL for %s: %s", to_email, verify_url)
        return False

    html = f"""
    <div style="font-family:sans-serif;max-width:520px;margin:0 auto;padding:32px">
      <h2 style="margin:0 0 16px">Verify your email</h2>
      <p style="color:#444;margin:0 0 24px">
        Click below to activate your account. Link expires in 1 hour.
      </p>
      <a href="{verify_url}"
         style="display:inline-block;padding:12px 28px;background:#000;color:#fff;
                text-decoration:none;border-radius:6px;font-weight:600">
        Verify Email
      </a>
      <p style="color:#999;font-size:13px;margin-top:32px">
        If you didn't register, ignore this email.
      </p>
    </div>
    """
    msg = MIMEMultipart("alternative")
    msg.attach(MIMEText(html, "html"))
    return _send_mail(msg, to_email, "Verify your email — Responsible RAG", "verification")


# ── Password reset email ──────────────────────────────────────────────────────

def send_reset_email(to_email: str, token: str) -> bool:
    """Send the password-reset link; returns whether the email was delivered."""
    reset_url = f"{get_settings().frontend_url}/auth/reset-password?token={token}"
    if not email_delivery_enabled():
        logger.info("SMTP not configured — reset URL for %s: %s", to_email, reset_url)
        return False

    msg = MIMEText(
        f"Click this link to reset your password: {reset_url}\n\nLink expires in 1 hour.",
        "plain",
    )
    return _send_mail(msg, to_email, "Reset your password — Responsible RAG", "reset")


# ── SMTP ──────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class _SmtpTarget:
    host: str
    port: int
    starttls: bool
    user: str = ""
    password: str = ""


def _smtp_target() -> _SmtpTarget | None:
    """Pick the mail server: real SMTP if credentialed, else the dev catcher, else none."""
    s = get_settings()
    if s.smtp_user and s.smtp_password and s.smtp_host:
        return _SmtpTarget(s.smtp_host, s.smtp_port, s.smtp_starttls, s.smtp_user, s.smtp_password)
    if s.smtp_dev_host:
        return _SmtpTarget(s.smtp_dev_host, s.smtp_dev_port, starttls=False)
    return None


def email_delivery_enabled() -> bool:
    """True when emails are actually sent (otherwise links are only logged)."""
    return _smtp_target() is not None


def _send_mail(msg: Message, to_email: str, subject: str, kind: str) -> bool:
    """Deliver ``msg`` over SMTP (blocking); logs and returns False on failure."""
    target = _smtp_target()
    if target is None:
        return False
    msg["Subject"] = subject
    msg["From"] = get_settings().smtp_from or "noreply@responsiblerag.com"
    msg["To"] = to_email
    try:
        with smtplib.SMTP(target.host, target.port, timeout=_SMTP_TIMEOUT_SECONDS) as server:
            server.ehlo()
            if target.starttls:
                server.starttls()
                server.ehlo()
            if target.user:
                server.login(target.user, target.password)
            server.sendmail(msg["From"], to_email, msg.as_string())
    except Exception as exc:
        logger.error("Failed to send %s email to %s via %s: %s", kind, to_email, target.host, exc)
        return False
    logger.info("%s email sent to %s via %s", kind.capitalize(), to_email, target.host)
    return True


# ── Serialize ─────────────────────────────────────────────────────────────────

def serialize_user(doc: dict) -> dict:
    doc = dict(doc)
    doc["id"] = str(doc.pop("_id"))
    doc.pop("hashed_password", None)
    return doc
