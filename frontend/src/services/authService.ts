import { apiClient, attemptTokenRefresh, setAuthTokens } from './api';
import type {
  AuthTokenResponse,
  LoginPayload,
  MessageResponse,
  PasswordResetConfirmPayload,
  PasswordResetOtpInitResponse,
  RegisterPayload,
  RegistrationOtpInitResponse,
  ResendRegistrationOtpPayload,
  SessionInfo,
  UserProfile,
  VerifyRegistrationOtpPayload,
} from '@/types/auth';

export const authService = {
  async register(payload: RegisterPayload): Promise<RegistrationOtpInitResponse> {
    const { data } = await apiClient.post<RegistrationOtpInitResponse>('/auth/register', payload);
    return data;
  },

  async verifyRegistrationOtp(payload: VerifyRegistrationOtpPayload): Promise<UserProfile> {
    const { data } = await apiClient.post<UserProfile>('/auth/register/verify-otp', payload);
    return data;
  },

  async resendRegistrationOtp(
    payload: ResendRegistrationOtpPayload
  ): Promise<RegistrationOtpInitResponse> {
    const { data } = await apiClient.post<RegistrationOtpInitResponse>(
      '/auth/register/resend-otp',
      payload
    );
    return data;
  },

  async login(payload: LoginPayload): Promise<AuthTokenResponse> {
    const { data } = await apiClient.post<AuthTokenResponse>('/auth/login', payload);
    setAuthTokens(data.access_token, data.csrf_token);
    return data;
  },

  async refresh(): Promise<AuthTokenResponse | null> {
    return attemptTokenRefresh();
  },

  async logout(): Promise<void> {
    try {
      await apiClient.post<MessageResponse>('/auth/logout');
    } finally {
      setAuthTokens(null, null);
    }
  },

  async logoutAll(): Promise<MessageResponse> {
    try {
      const { data } = await apiClient.post<MessageResponse>('/auth/logout-all');
      return data;
    } finally {
      setAuthTokens(null, null);
    }
  },

  async getCurrentUser(): Promise<UserProfile> {
    const { data } = await apiClient.get<UserProfile>('/auth/me');
    return data;
  },

  async listSessions(): Promise<SessionInfo[]> {
    const { data } = await apiClient.get<SessionInfo[]>('/auth/sessions');
    return data;
  },

  async revokeSession(sessionId: string): Promise<MessageResponse> {
    const { data } = await apiClient.delete<MessageResponse>(`/auth/sessions/${sessionId}`);
    return data;
  },

  async requestPasswordReset(email: string): Promise<PasswordResetOtpInitResponse> {
    const { data } = await apiClient.post<PasswordResetOtpInitResponse>(
      '/auth/password-reset/request',
      { email }
    );
    return data;
  },

  async confirmPasswordReset(payload: PasswordResetConfirmPayload): Promise<MessageResponse> {
    const { data } = await apiClient.post<MessageResponse>(
      '/auth/password-reset/confirm',
      payload
    );
    return data;
  },
};
