"""Authentication routes: register, verify, login, reset, Google OAuth."""

import math
import secrets
from datetime import UTC, datetime

from fastapi import APIRouter, Cookie, Depends
from fastapi.responses import RedirectResponse
from starlette.concurrency import run_in_threadpool

from responsible_rag.api.deps import get_user_repository
from responsible_rag.api.errors import (
    ConflictError,
    NotFoundError,
    TooManyRequestsError,
    UnauthorizedError,
    ValidationError,
)
from responsible_rag.api.schemas.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    RegisterRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    TokenResponse,
    VerifyEmailRequest,
    VerifyEmailResponse,
)
from responsible_rag.api.secrets import auth_settings
from responsible_rag.api.security import get_current_user
from responsible_rag.api.services.auth_service import (
    RESET_TOKEN_TTL_SECONDS,
    VerificationTokenError,
    build_verify_url,
    create_token,
    create_verification_token,
    decode_token,
    decode_verification_token,
    exchange_google_code,
    expose_dev_links,
    get_google_auth_url,
    get_google_user,
    hash_password,
    seed_admin,
    send_reset_email,
    send_verification_email,
    serialize_user,
    verify_password,
)
from responsible_rag.config import get_settings
from responsible_rag.data.users import UserRepository

router = APIRouter()

_ADMIN_USERNAME = "admin"
_ADMIN_TOKEN_TTL_SECONDS = 60 * 60
_RESET_SENT_MESSAGE = "If an account exists, a reset link has been sent."
_RESEND_COOLDOWN_SECONDS = 60
_RESEND_MESSAGE = "If an account with that email needs verification, a new link has been sent."


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _resend_cooldown_remaining(user: dict) -> int:
    """Seconds left before another verification email may be sent."""
    sent_at = user.get("verification_sent_at")
    if not sent_at:
        return 0
    try:
        elapsed = (datetime.now(UTC) - datetime.fromisoformat(sent_at)).total_seconds()
    except (TypeError, ValueError):
        return 0
    return max(0, math.ceil(_RESEND_COOLDOWN_SECONDS - elapsed))


async def _issue_verification(users: UserRepository, email: str) -> tuple[str, bool]:
    """Store a fresh single-use token on the user and email it.

    The new jti supersedes any earlier link. Sending runs in a worker thread so
    SMTP latency does not block the event loop, and failures are reported.
    """
    token, jti = create_verification_token(email)
    users.update_by_email(email, {"verification_jti": jti, "verification_sent_at": _now()})
    sent = await run_in_threadpool(send_verification_email, email, token)
    return token, sent


def _user_token(user: dict) -> tuple[str, bool]:
    """Access token for a regular user, plus whether onboarding is pending."""
    needs_onboarding = not user.get("onboarding_completed", False)
    role = user.get("role", "user")
    token = create_token(
        {"sub": user["user_id"], "role": role, "onboarding": needs_onboarding},
        expires_delta=_ADMIN_TOKEN_TTL_SECONDS if role == "admin" else None,
    )
    return token, needs_onboarding


def _login_email(email: str, users: UserRepository) -> str:
    """Resolve the ``admin`` shortcut and seed the admin user on first use."""
    admin_email = auth_settings().admin_email
    if email.lower() == _ADMIN_USERNAME:
        email = admin_email
    if email == admin_email:
        seed_admin(users)
    return email


@router.post("/register", status_code=201)
async def register(
    body: RegisterRequest,
    users: UserRepository = Depends(get_user_repository),
):
    """Create an account and send a verification email."""
    if users.get_by_email(body.email) is not None:
        raise ConflictError("Email already registered")

    users.insert(
        {
            "email": body.email,
            "name": body.name,
            "provider": "email",
            "role": "user",
            "hashed_password": hash_password(body.password),
            "verified": False,
            "onboarding_completed": False,
            "created_at": _now(),
            "google_id": None,
        }
    )

    token, sent = await _issue_verification(users, body.email)

    response: dict = {
        "message": "Registered. Check your email to verify your account.",
        "email": body.email,
        "email_sent": sent,
    }
    if expose_dev_links():
        response["dev_verify_url"] = build_verify_url(token)
    return response


@router.post("/verify-email", response_model=VerifyEmailResponse)
async def verify_email(
    body: VerifyEmailRequest,
    users: UserRepository = Depends(get_user_repository),
):
    """Consume a single-use verification token and sign the user in."""
    invalid = ValidationError(
        "This verification link is invalid or has already been used.",
        code="verification_invalid",
    )
    try:
        payload = decode_verification_token(body.token)
    except VerificationTokenError as exc:
        if exc.expired:
            raise ValidationError(
                "This verification link has expired.", code="verification_expired"
            ) from exc
        raise invalid from exc

    user = users.get_by_email(payload["sub"], provider="email")
    if user is None or user.get("verification_jti") != payload["jti"]:
        raise invalid
    if user.get("verified"):
        raise ConflictError("Email already verified. Please sign in.", code="already_verified")
    if not users.consume_verification(payload["sub"], payload["jti"]):
        raise invalid

    token, needs_onboarding = _user_token(user)
    return VerifyEmailResponse(access_token=token, onboarding=needs_onboarding)


@router.get("/verify-email")
async def verify_email_legacy(token: str):
    """Old emailed links hit the backend; hand them to the frontend page."""
    return RedirectResponse(build_verify_url(token))


@router.post("/resend-verification")
async def resend_verification(
    body: ResendVerificationRequest,
    users: UserRepository = Depends(get_user_repository),
):
    """Send a new verification link; the response never reveals whether the account exists."""
    response: dict = {"message": _RESEND_MESSAGE, "cooldown_seconds": _RESEND_COOLDOWN_SECONDS}
    user = users.get_by_email(body.email, provider="email")
    if user is None or user.get("verified"):
        return response

    remaining = _resend_cooldown_remaining(user)
    if remaining > 0:
        raise TooManyRequestsError(
            f"Please wait {remaining} seconds before requesting another email.",
            code="resend_cooldown",
        )

    token, _ = await _issue_verification(users, body.email)
    if expose_dev_links():
        response["dev_verify_url"] = build_verify_url(token)
    return response


@router.post("/login", response_model=TokenResponse)
async def login(
    body: LoginRequest,
    users: UserRepository = Depends(get_user_repository),
):
    """Authenticate with email and password (the admin is a ``role=admin`` user)."""
    email = _login_email(body.email, users)
    user = users.get_by_email(email, provider="email")
    if user is None or not verify_password(body.password, user.get("hashed_password") or ""):
        raise UnauthorizedError("Invalid credentials")
    # Checked only after the password so unverified accounts aren't revealed.
    if not user.get("verified"):
        raise UnauthorizedError("Email not verified. Check your inbox.", code="email_not_verified")

    token, _ = _user_token(user)
    return TokenResponse(access_token=token)


@router.post("/admin/login", response_model=TokenResponse)
async def admin_login(
    body: LoginRequest,
    users: UserRepository = Depends(get_user_repository),
):
    """Authenticate an admin user."""
    user = users.get_by_email(_login_email(body.email, users), provider="email")
    if (
        user is None
        or user.get("role") != "admin"
        or not verify_password(body.password, user.get("hashed_password") or "")
    ):
        raise UnauthorizedError("Invalid admin credentials")
    token, _ = _user_token(user)
    return TokenResponse(access_token=token)


@router.post("/forgot-password")
async def forgot_password(
    body: ForgotPasswordRequest,
    users: UserRepository = Depends(get_user_repository),
):
    """Email a reset link; always reports success to avoid enumeration."""
    if users.get_by_email(body.email, provider="email") is None:
        return {"message": _RESET_SENT_MESSAGE}

    reset_token = create_token(
        {"sub": body.email, "purpose": "reset"},
        expires_delta=RESET_TOKEN_TTL_SECONDS,
    )
    users.update_by_email(body.email, {"reset_token": reset_token})
    await run_in_threadpool(send_reset_email, body.email, reset_token)

    response = {"message": _RESET_SENT_MESSAGE}
    if expose_dev_links():
        response["dev_reset_url"] = (
            f"{get_settings().frontend_url}/auth/reset-password?token={reset_token}"
        )
    return response


@router.post("/reset-password")
async def reset_password(
    body: ResetPasswordRequest,
    users: UserRepository = Depends(get_user_repository),
):
    """Set a new password using a valid reset token (both in the JSON body)."""
    token, password = body.token, body.password
    payload = decode_token(token)
    if (
        payload is None
        or payload.get("purpose") != "reset"
        or users.get_by_email(payload["sub"], reset_token=token) is None
    ):
        raise ValidationError("Invalid or expired reset token")

    users.update_by_email(
        payload["sub"],
        {"hashed_password": hash_password(password), "reset_token": None},
    )
    return {"message": "Password reset successful. You can now sign in."}


# OAuth ``state``: a random value sent to Google and kept in a short-lived,
# HttpOnly cookie. The callback only proceeds when both match, so nobody can
# complete a sign-in the browser did not start (login CSRF).
_OAUTH_STATE_COOKIE = "oauth_state"
_OAUTH_STATE_PATH = "/api/v1/auth/google"
_OAUTH_STATE_TTL_SECONDS = 600


@router.get("/google")
async def google_login():
    """Redirect to Google's OAuth consent screen."""
    state = secrets.token_urlsafe(32)
    response = RedirectResponse(get_google_auth_url(state))
    response.set_cookie(
        _OAUTH_STATE_COOKIE,
        state,
        max_age=_OAUTH_STATE_TTL_SECONDS,
        path=_OAUTH_STATE_PATH,
        httponly=True,
        secure=get_settings().app_env == "aws",
        samesite="lax",  # sent on Google's top-level redirect back to us
    )
    return response


@router.get("/google/callback")
async def google_callback(
    code: str,
    state: str = "",
    oauth_state: str | None = Cookie(None),
    users: UserRepository = Depends(get_user_repository),
):
    """Check the OAuth state, exchange the code, upsert the user, redirect with a token."""
    if not state or not oauth_state or not secrets.compare_digest(state, oauth_state):
        response = RedirectResponse(f"{get_settings().frontend_url}/login?error=google_auth_failed")
        response.delete_cookie(_OAUTH_STATE_COOKIE, path=_OAUTH_STATE_PATH)
        return response
    try:
        token_data = await exchange_google_code(code)
        google_user = await get_google_user(token_data["access_token"])
    except Exception as exc:
        raise ValidationError(f"Google OAuth error: {exc}") from exc

    email = google_user["email"]
    existing = users.get_by_email(email)
    if existing:
        user_id = existing["user_id"]
        role = existing.get("role", "user")
        # Existing accounts that never finished onboarding are treated as new.
        is_new = not existing.get("onboarding_completed", False)
    else:
        created = users.insert(
            {
                "email": email,
                "name": google_user.get("name", ""),
                "provider": "google",
                "role": "user",
                "hashed_password": None,
                "verified": True,
                "onboarding_completed": False,
                "created_at": _now(),
                "google_id": google_user["id"],
            }
        )
        user_id, role, is_new = created["user_id"], "user", True

    token = create_token({"sub": user_id, "role": role, "onboarding": is_new})
    response = RedirectResponse(
        f"{get_settings().frontend_url}/auth/callback?token={token}&is_new={str(is_new).lower()}"
    )
    response.delete_cookie(_OAUTH_STATE_COOKIE, path=_OAUTH_STATE_PATH)
    return response


@router.post("/onboarding/complete")
async def complete_onboarding(
    users: UserRepository = Depends(get_user_repository),
    current_user: dict = Depends(get_current_user),
):
    """Mark the current user's onboarding as finished."""
    if not users.update_by_id(current_user["sub"], {"onboarding_completed": True}):
        raise NotFoundError("User not found")
    return {"status": "ok"}


@router.get("/me")
async def get_me(
    users: UserRepository = Depends(get_user_repository),
    current_user: dict = Depends(get_current_user),
):
    """Return the authenticated user's public profile."""
    user = users.get_by_id(current_user["sub"])
    if user is None:
        raise NotFoundError("User not found")
    return serialize_user(user)
