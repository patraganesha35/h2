import type { HotelRole, HotelStatus } from './auth';

export interface OperatingDayHours {
  open: string;
  close: string;
  is_closed: boolean;
}

export type OperatingHoursMap = Record<string, OperatingDayHours>;

export const WEEKDAYS = [
  'monday',
  'tuesday',
  'wednesday',
  'thursday',
  'friday',
  'saturday',
  'sunday',
] as const;

export function createDefaultOperatingHours(): OperatingHoursMap {
  const hours: OperatingHoursMap = {};
  for (const day of WEEKDAYS) {
    hours[day] = { open: '07:30', close: '22:00', is_closed: false };
  }
  return hours;
}

export interface HotelDetail {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  owner_user_id: string | null;
  owner_name: string | null;
  owner_email: string | null;
  owner_phone: string | null;
  phone_number: string | null;
  email: string | null;
  address_line: string | null;
  city: string | null;
  state: string | null;
  pin_code: string | null;
  logo_url: string | null;
  images: string[];
  operating_hours: OperatingHoursMap;
  status: HotelStatus;
  rejection_reason: string | null;
  approved_at: string | null;
  is_active: boolean;
  is_publicly_bookable: boolean;
  created_at: string;
}

export interface HotelOverview {
  hotel: HotelDetail;
  your_role: HotelRole;
  active_staff_count: number;
  active_student_count: number;
  published_meal_plans_count: number;
  active_subscriptions_count: number;
}

export interface MealServiceWindow {
  service_start: string;
  service_end: string;
  deadline_hours_before: number;
  deadline_time?: string | null;
}

export interface HotelSettings {
  auto_accept_subscribers: boolean;
  payout_account_label: string;
  payout_upi_or_bank: string;
  notifications_enabled: boolean;
  timezone?: string;
  meal_service_windows?: Record<string, MealServiceWindow>;
  default_credit_expiry_policy?: 'EXPIRE_ON_END' | 'EXPIRE_AFTER_GRACE_DAYS' | 'CARRY_FORWARD_LIMITED';
  default_credit_grace_days?: number;
  default_rollover_policy?: 'NO_ROLLOVER' | 'PARTIAL_ROLLOVER' | 'FULL_ROLLOVER';
  default_max_rollover_credits?: number;
  service_days?: string[];
  min_subscription_validity_days?: number;
  max_subscription_validity_days?: number;
}

export function createDefaultHotelSettings(): HotelSettings {
  return {
    auto_accept_subscribers: true,
    payout_account_label: '',
    payout_upi_or_bank: '',
    notifications_enabled: true,
    timezone: 'Asia/Kolkata',
    meal_service_windows: {
      BREAKFAST: { service_start: '08:00', service_end: '10:00', deadline_hours_before: 3 },
      LUNCH: { service_start: '13:00', service_end: '14:30', deadline_hours_before: 3 },
      EVENING_SNACKS: { service_start: '17:00', service_end: '18:30', deadline_hours_before: 2 },
      DINNER: { service_start: '20:00', service_end: '22:00', deadline_hours_before: 3 },
    },
    default_credit_expiry_policy: 'EXPIRE_ON_END',
    default_credit_grace_days: 0,
    default_rollover_policy: 'NO_ROLLOVER',
    default_max_rollover_credits: 0,
    service_days: [...WEEKDAYS],
    min_subscription_validity_days: 1,
    max_subscription_validity_days: 365,
  };
}

export interface HotelOnboardPayload {
  name: string;
  slug?: string;
  owner_name: string;
  owner_email: string;
  owner_phone: string;
  phone_number: string;
  email: string;
  address_line: string;
  city: string;
  state: string;
  pin_code: string;
  description: string;
  logo_url?: string | null;
  images: string[];
  operating_hours: OperatingHoursMap;
}

export interface HotelProfileUpdatePayload {
  name?: string;
  description?: string;
  phone_number?: string;
  email?: string;
  address_line?: string;
  city?: string;
  state?: string;
  pin_code?: string;
  logo_url?: string | null;
  images?: string[];
}

export interface StaffMembership {
  id: string;
  user_id: string;
  user_email: string;
  user_full_name: string | null;
  hotel_id: string;
  role: HotelRole;
  is_active: boolean;
  created_at: string;
}

export interface HotelInvitation {
  id: string;
  hotel_id: string;
  email: string;
  role: HotelRole;
  status: 'PENDING' | 'ACCEPTED' | 'REVOKED';
  created_at: string;
}

export interface AuditLogEntry {
  id: string;
  hotel_id: string | null;
  actor_user_id: string | null;
  actor_email: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  details: Record<string, unknown>;
  created_at: string;
}

export interface MealPlan {
  id: string;
  hotel_id: string;
  name: string;
  description: string | null;
  price_paise: number;
  duration_days: number;
  meals_per_day: number;
  is_published: boolean;
  is_active: boolean;
  created_at: string;
}

export interface PublicFoodOptionSummary {
  id: string;
  name: string;
  description: string | null;
  price_paise: number;
  is_vegetarian: boolean;
  image_url: string | null;
  is_available: boolean;
}

export interface PublicHotelSummary {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  city: string | null;
  state: string | null;
  pin_code: string | null;
  address_line: string | null;
  phone_number: string | null;
  logo_url: string | null;
  images: string[];
  operating_hours: OperatingHoursMap;
  published_meal_plans_count: number;
  min_plan_price_paise?: number | null;
}

export interface PublicHotelDetail extends PublicHotelSummary {
  email: string | null;
  meal_plans: MealPlan[];
  food_options?: PublicFoodOptionSummary[];
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface MonthlyGrowthPoint {
  month: string;
  new_hotels: number;
  new_users: number;
  platform_revenue_paise: number;
}

export interface AdminOverview {
  total_users: number;
  total_hotels: number;
  pending_hotels: number;
  approved_hotels: number;
  total_memberships: number;
  rejected_hotels?: number;
  suspended_hotels?: number;
  active_subscriptions?: number;
  active_hotel_platform_subscriptions?: number;
  platform_revenue_paise?: number;
  student_food_gmv_paise?: number;
  hotel_growth_pct?: number;
  user_growth_pct?: number;
  monthly_growth?: MonthlyGrowthPoint[];
}
