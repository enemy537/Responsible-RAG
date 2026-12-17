"""Authentication request and response schemas."""

from typing import Annotated

from pydantic import AfterValidator, BaseModel, EmailStr, Field


def _check_password(value: str) -> str:
    # bcrypt only uses the first 72 bytes; longer input would be silently truncated.
    if len(value.encode()) > 72:
        raise ValueError("Password must be at most 72 bytes")
    return value


#: Shared by registration and reset so both enforce the same rule server-side.
NewPassword = Annotated[str, Field(min_length=8), AfterValidator(_check_password)]


class RegisterRequest(BaseModel):
    """Register a new account."""

    email: EmailStr = Field(..., description="User's email address.")
    password: NewPassword = Field(..., description="Account password (8+ characters).")
    name: str = Field(..., min_length=1, max_length=50, description="Display name.")


class LoginRequest(BaseModel):
    """Authenticate with an email address (or the literal ``admin``)."""

    email: str = Field(..., description="Registered email or admin username.")
    password: str = Field(..., description="Account password.")


class ForgotPasswordRequest(BaseModel):
    """Request a password-reset email."""

    email: EmailStr = Field(..., description="Email of the account to reset.")


class ResetPasswordRequest(BaseModel):
    """Set a new password with a reset token. Sent in the body, never the URL,
    so neither value lands in access logs or browser history."""

    token: str = Field(..., min_length=1, description="Token from the reset email.")
    password: NewPassword = Field(..., description="New password (8+ characters).")


class TokenResponse(BaseModel):
    """JWT access token returned after authentication."""

    access_token: str = Field(..., description="JWT access token.")
    token_type: str = Field("bearer", description="Token type.")


class VerifyEmailRequest(BaseModel):
    """Consume an email-verification token."""

    token: str = Field(..., min_length=1, description="Token from the verification link.")


class ResendVerificationRequest(BaseModel):
    """Request a fresh verification email."""

    email: EmailStr = Field(..., description="Email the account was registered with.")


class VerifyEmailResponse(TokenResponse):
    """Access token issued after a successful verification."""

    onboarding: bool = Field(..., description="Whether the user still needs onboarding.")
