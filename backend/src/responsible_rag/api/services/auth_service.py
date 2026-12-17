"""Simple auth service — passwords, JWTs, Google OAuth, verification emails."""

import logging
import secrets
from datetime import UTC, datetime
from urllib.parse import quote, urlencode

import bcrypt as _bcrypt
import httpx
import jwt as pyjwt

from responsible_rag.adapters.factory import get_mailer
from responsible_rag.api.secrets import auth_settings
from responsible_rag.config import get_settings

logger = logging.getLogger(__name__)

RESET_TOKEN_TTL_SECONDS = 60 * 60

# ── Password ──────────────────────────────────────────────────────────────────

def hash_password(password: str) -> str:
    return _bcrypt.hashpw(password.encode(), _bcrypt.gensalt()).decode()

def verify_password(plain: str, hashed: str) -> bool:
    return _bcrypt.checkpw(plain.encode(), hashed.encode())

# ── JWT ───────────────────────────────────────────────────────────────────────

def _now() -> int:
    return int(datetime.now(UTC).timestamp())

def create_token(data: dict, expires_delta: int | None = None) -> str:
    auth = auth_settings()
    to_encode = data.copy()
    expire = _now() + (expires_delta if expires_delta is not None else auth.token_expire_minutes * 60)
    to_encode["exp"] = expire
    return pyjwt.encode(to_encode, auth.jwt_secret, algorithm=auth.jwt_algorithm)

def decode_token(token: str) -> dict | None:
    auth = auth_settings()
    try:
        return pyjwt.decode(token, auth.jwt_secret, algorithms=[auth.jwt_algorithm])
    except pyjwt.PyJWTError:
        return None

# ── Google OAuth ──────────────────────────────────────────────────────────────

_GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
_GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
_GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"

def get_google_auth_url(state: str) -> str:
    """Google's consent URL; ``state`` is echoed back to the callback (CSRF check)."""
    auth = auth_settings()
    params = {
        "state": state,
        "client_id": auth.google_client_id,
        "redirect_uri": auth.google_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "access_type": "offline",
        # Always show Google's account chooser: without it Google silently reuses
        # the account the browser is signed into, so a second person on the same
        # browser lands in the first person's account.
        "prompt": "select_account consent",
    }
    return f"{_GOOGLE_AUTH_URL}?{urlencode(params)}"

async def exchange_google_code(code: str) -> dict:
    auth = auth_settings()
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            _GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": auth.google_client_id,
                "client_secret": auth.google_client_secret,
                "redirect_uri": auth.google_redirect_uri,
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
    auth = auth_settings()
    try:
        payload = pyjwt.decode(token, auth.jwt_secret, algorithms=[auth.jwt_algorithm])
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


def expose_dev_links() -> bool:
    """Local mode also returns verify/reset links in API responses (no real inbox needed)."""
    return get_settings().app_env == "local"


def _deliver(to_email: str, subject: str, text: str, html: str | None, kind: str) -> bool:
    """Send through the configured Mailer (blocking); logs and returns False on failure."""
    try:
        get_mailer().send(to_email, subject, text, html)
    except Exception as exc:
        logger.error("Failed to send %s email to %s: %s", kind, to_email, exc)
        return False
    logger.info("%s email sent to %s", kind.capitalize(), to_email)
    return True


def send_verification_email(to_email: str, token: str) -> bool:
    """Send the verification link; returns whether the email was delivered."""
    verify_url = build_verify_url(token)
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
    text = f"Verify your email to activate your account: {verify_url}\n\nLink expires in 1 hour."
    return _deliver(to_email, "Verify your email — Responsible RAG", text, html, "verification")


def send_reset_email(to_email: str, token: str) -> bool:
    """Send the password-reset link; returns whether the email was delivered."""
    reset_url = f"{get_settings().frontend_url}/auth/reset-password?token={token}"
    hours = RESET_TOKEN_TTL_SECONDS // 3600
    text = f"Click this link to reset your password: {reset_url}\n\nLink expires in {hours} hour."
    return _deliver(to_email, "Reset your password — Responsible RAG", text, None, "reset")


# ── Admin account ─────────────────────────────────────────────────────────────

def seed_admin(users) -> None:
    """Create the ``role=admin`` user from ``auth.admin_*`` once (bcrypt; never overwritten)."""
    auth = auth_settings()
    if not auth.admin_password or users.get_by_email(auth.admin_email, provider="email"):
        return
    users.insert(
        {
            "email": auth.admin_email,
            "name": "Admin",
            "provider": "email",
            "role": "admin",
            "hashed_password": hash_password(auth.admin_password),
            "verified": True,
            "onboarding_completed": True,
            "created_at": datetime.now(UTC).isoformat(),
            "google_id": None,
        }
    )
    logger.info("Seeded admin user %s", auth.admin_email)


# ── Serialize ─────────────────────────────────────────────────────────────────

def serialize_user(doc: dict) -> dict:
    """Public view of a user item: ``id`` is the ``user_id``; secrets and inline maps are dropped."""
    doc = dict(doc)
    doc["id"] = doc["user_id"]
    for private in ("hashed_password", "profile", "consent", "profile_prompt"):
        doc.pop(private, None)
    return doc
