/** Auth + user endpoints. */

import { apiRequest } from '../client';
import type {
  AuthUserDTO,
  LoginRequestDTO,
  LoginResponseDTO,
  RegisterRequestDTO,
  RegisterResponseDTO,
  ResendVerificationResponseDTO,
  VerifyEmailResponseDTO,
} from '../types/auth';

export const authEndpoints = {
  /** Register a new user account. */
  register: (body: RegisterRequestDTO) =>
    apiRequest<RegisterResponseDTO>('POST', '/auth/register', body),

  /** Exchange a single-use email verification token for a session. */
  verifyEmail: (token: string) =>
    apiRequest<VerifyEmailResponseDTO>('POST', '/auth/verify-email', { token }),

  /** Send a fresh verification email (invalidates the previous link). */
  resendVerification: (email: string) =>
    apiRequest<ResendVerificationResponseDTO>('POST', '/auth/resend-verification', { email }),

  /** Log in with email + password. */
  login: (body: LoginRequestDTO) =>
    apiRequest<LoginResponseDTO>('POST', '/auth/login', body),

  /** Admin login via environment-configured credentials. */
  adminLogin: (body: LoginRequestDTO) =>
    apiRequest<LoginResponseDTO>('POST', '/auth/admin/login', body),

  /** Request a password reset email. */
  forgotPassword: (email: string) =>
    apiRequest<{ message: string }>('POST', '/auth/forgot-password', { email }),

  /** Reset a password using a token from the reset email. */
  resetPassword: (token: string, password: string) =>
    // Body, not query string: keeps the token and password out of access logs and history.
    apiRequest<{ message: string }>('POST', '/auth/reset-password', { token, password }),

  /** Mark the current user's onboarding as finished. */
  completeOnboarding: () =>
    apiRequest<{ status: string }>('POST', '/auth/onboarding/complete'),

  /** Get the current authenticated user. */
  me: () => apiRequest<AuthUserDTO>('GET', '/auth/me'),
};
