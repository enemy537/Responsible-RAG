/** Authentication DTOs. */

export interface LoginRequestDTO {
  email: string;
  password: string;
}

export interface RegisterRequestDTO {
  email: string;
  password: string;
  name: string;
}

export interface AuthUserDTO {
  id: string;
  email: string;
  name: string;
  provider: string;
  role: 'user' | 'admin';
  verified: boolean;
  created_at: string;
}

export interface LoginResponseDTO {
  access_token: string;
  token_type: string;
}

export interface RegisterResponseDTO {
  message: string;
  email: string;
  /** False when the account was created but the verification email failed to send. */
  email_sent: boolean;
  /** Only present when email delivery is disabled (dev). Points at the frontend verify page. */
  dev_verify_url?: string;
}

export interface VerifyEmailResponseDTO {
  access_token: string;
  token_type: string;
  /** True when the user still has to complete onboarding. */
  onboarding: boolean;
}

export interface ResendVerificationResponseDTO {
  message: string;
  /** Seconds until another resend is allowed. */
  cooldown_seconds: number;
  dev_verify_url?: string;
}
