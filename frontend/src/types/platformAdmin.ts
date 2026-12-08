import type { AuditLogEntry, HotelDetail } from '@/types/hotel';

export interface PlatformPlan {
  id: string;
  code: string;
  name: string;
  description: string | null;
  monthly_price_paise: number;
  annual_price_paise: number;
  max_students: number;
  max_staff: number;
  max_meal_plans: number;
  features: string[];
  is_active: boolean;
  sort_order: number;
  created_at: string;
}

export interface PlatformPlanCreatePayload {
  code: string;
  name: string;
  description?: string;
  monthly_price_paise: number;
  annual_price_paise: number;
  max_students: number;
  max_staff: number;
  max_meal_plans: number;
  features: string[];
  is_active?: boolean;
  sort_order?: number;
}

export interface PlatformPlanUpdatePayload {
  name?: string;
  description?: string;
  monthly_price_paise?: number;
  annual_price_paise?: number;
  max_students?: number;
  max_staff?: number;
  max_meal_plans?: number;
  features?: string[];
  is_active?: boolean;
}

export type PlatformBillingCycle = 'MONTHLY' | 'ANNUAL';
export type HotelPlatformSubStatus = 'ACTIVE' | 'TRIALING' | 'PAST_DUE' | 'CANCELLED' | 'EXPIRED';

export interface HotelPlatformSubscription {
  id: string;
  hotel_id: string;
  hotel_name: string;
  platform_plan_id: string;
  plan_code: string;
  plan_name: string;
  billing_cycle: PlatformBillingCycle | string;
  status: HotelPlatformSubStatus | string;
  amount_paise: number;
  starts_at: string;
  ends_at: string;
  auto_renew: boolean;
  notes: string | null;
  created_at: string;
}

export interface HotelPlatformSubAssignPayload {
  platform_plan_id: string;
  billing_cycle: PlatformBillingCycle;
  record_payment?: boolean;
  payment_method?: string;
  payment_reference?: string;
  notes?: string;
}

export interface HotelPlatformSubUpdatePayload {
  status?: HotelPlatformSubStatus;
  auto_renew?: boolean;
  notes?: string;
  extend_days?: number;
}

export interface AdminHotelProfile {
  hotel: HotelDetail;
  staff_count: number;
  student_count: number;
  published_meal_plans_count: number;
  active_student_subscriptions_count: number;
  has_active_permanent_qr: boolean;
  platform_subscription: HotelPlatformSubscription | null;
  recent_audit_logs: AuditLogEntry[];
}

export interface FailedPaymentEvent {
  source: string;
  payment_id: string;
  hotel_id: string;
  hotel_name: string;
  amount_paise: number;
  reference: string;
  failure_reason: string | null;
  created_at: string;
}

export interface SecurityEvent {
  event_id: string;
  category: string;
  user_email: string | null;
  summary: string;
  ip_address: string | null;
  created_at: string;
}

export interface SuspendedAccount {
  account_type: 'USER' | 'HOTEL';
  id: string;
  name: string;
  email: string | null;
  status_label: string;
  reason: string | null;
  updated_at: string;
}

export interface SystemHealthSnapshot {
  api_status: string;
  version: string;
  database_connected: boolean;
  redis_connected: boolean;
  failed_jobs_count: number;
}

export interface AdminMonitoringResponse {
  platform_activity: AuditLogEntry[];
  hotel_onboarding_activity: AuditLogEntry[];
  security_events: SecurityEvent[];
  failed_payment_events: FailedPaymentEvent[];
  suspended_accounts: SuspendedAccount[];
  system_health: SystemHealthSnapshot;
}

export interface AdminAuditedCreditAdjustmentPayload {
  subscription_id: string;
  amount: number;
  reason: string;
}
