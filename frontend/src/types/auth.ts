export type PlatformRole = 'SUPER_ADMIN';

export type HotelRole = 'HOTEL_OWNER' | 'HOTEL_MANAGER' | 'HOTEL_STAFF' | 'STUDENT';

export type HotelStatus = 'PENDING' | 'APPROVED' | 'REJECTED' | 'SUSPENDED';

export type AppRole = PlatformRole | HotelRole;

export interface MembershipSummary {
  id: string;
  hotel_id: string;
  hotel_name: string;
  hotel_slug: string;
  hotel_status?: HotelStatus;
  role: HotelRole;
  is_active: boolean;
}

export type AccountType = 'STUDENT' | 'HOTEL_OWNER';

export interface UserProfile {
  id: string;
  full_name: string | null;
  email: string;
  phone_number: string | null;
  account_type?: AccountType;
  is_active: boolean;
  email_verified?: boolean;
  is_superuser: boolean;
  platform_roles: PlatformRole[];
  memberships: MembershipSummary[];
  created_at: string;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  csrf_token: string;
  user: UserProfile;
}

export interface RegisterPayload {
  full_name: string;
  email: string;
  phone_number: string;
  password: string;
  password_confirmation: string;
  account_type?: AccountType;
  accept_terms?: boolean;
}

export interface RegistrationOtpInitResponse {
  status: string;
  email_masked: string;
  expires_in_seconds: number;
  resend_cooldown_seconds: number;
  otp_length: number;
  message: string;
}

export type PasswordResetOtpInitResponse = RegistrationOtpInitResponse;

export interface PasswordResetConfirmPayload {
  email: string;
  otp: string;
  new_password: string;
  new_password_confirmation: string;
}

export interface VerifyRegistrationOtpPayload {
  email: string;
  otp: string;
}

export interface ResendRegistrationOtpPayload {
  email: string;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface SessionInfo {
  id: string;
  user_agent: string | null;
  ip_address: string | null;
  created_at: string;
  last_used_at: string | null;
  expires_at: string;
  is_current: boolean;
}

export interface MessageResponse {
  status: string;
  message: string;
}
