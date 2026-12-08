import type { AttendanceRecordView } from './attendance';
import type { CreditTransactionItem } from './credit';

export interface DailyAttendanceTrendPoint {
  service_date: string;
  expected_meals: number;
  checked_in: number;
  cancelled: number;
}

export interface ExpiringSubscriptionSummary {
  subscription_id: string;
  student_user_id: string;
  student_name: string;
  student_email: string;
  plan_name: string;
  meals_remaining: number;
  ends_at: string;
  days_remaining: number;
}

export interface DashboardOverviewMetrics {
  hotel_id: string;
  hotel_name: string;
  hotel_timezone: string;
  service_date: string;
  total_active_students: number;
  todays_expected_meals: number;
  todays_checked_in: number;
  cancelled_meals: number;
  pending_arrivals: number;
  monthly_revenue_paise: number | null;
  active_subscriptions: number;
  expiring_subscriptions: number;
  daily_trend: DailyAttendanceTrendPoint[];
  expiring_soon_items: ExpiringSubscriptionSummary[];
}

export interface HotelStudentRow {
  user_id: string;
  full_name: string;
  email: string;
  phone_number: string | null;
  is_active: boolean;
  active_subscriptions: number;
  total_subscriptions: number;
  available_credits: number;
  latest_subscription_status: string | null;
  latest_subscription_ends_at: string | null;
  last_attendance_at: string | null;
  joined_at: string;
}

export interface EnrichedHotelSubscription {
  id: string;
  hotel_id: string;
  student_user_id: string;
  student_name: string;
  student_email: string;
  meal_plan_id: string;
  plan_name: string;
  status: string;
  total_credits: number;
  meals_remaining: number;
  amount_paise: number;
  starts_at: string;
  ends_at: string;
  created_at: string;
}

export interface HotelStudentDetail {
  user_id: string;
  full_name: string;
  email: string;
  phone_number: string | null;
  is_active: boolean;
  joined_at: string;
  available_credits: number;
  total_checkins: number | null;
  subscriptions: EnrichedHotelSubscription[];
  attendance_history: AttendanceRecordView[];
  credit_history: CreditTransactionItem[];
}

export interface ComprehensiveReportsData {
  hotel_id: string;
  hotel_name: string;
  hotel_timezone: string;
  report_date: string;
  report_month: string;
  daily_attendance: Array<{
    meal_type: string;
    expected_meals: number;
    checked_in_count: number;
    cancelled_count: number;
    pending_arrivals: number;
    attendance_rate_pct: number;
  }>;
  monthly_attendance: Array<{
    service_date: string;
    checked_in_count: number;
    unique_students: number;
    cancelled_count: number;
  }>;
  meal_consumption: Array<{
    meal_type: string;
    consumed_credits: number;
    cancelled_meals: number;
    hotel_closed_credits: number;
  }>;
  weekly_meal_consumption?: Array<{
    week_date: string;
    meal_type: string;
    consumed_credits: number;
    cancelled_meals: number;
  }>;
  subscriptions: {
    total_subscriptions: number;
    active_count: number;
    pending_payment_count: number;
    expired_count: number;
    cancelled_count: number;
    refunded_count: number;
    expiring_within_7_days: number;
  };
  payments: {
    online_captured_paise: number;
    manual_offline_paise: number;
    gross_collected_paise: number;
    failed_attempts_count: number;
    refunded_paise: number;
    net_revenue_paise: number;
  };
  credits: {
    total_accounts: number;
    total_initial_issued: number;
    total_consumed: number;
    total_admin_adjusted: number;
    total_expired: number;
    total_rollover_preserved: number;
    total_outstanding_balance: number;
  };
  unused_meal_credits?: {
    total_active_accounts: number;
    total_unused_credits: number;
    total_reserved_credits: number;
    total_rollover_credits: number;
    expiring_unused_credits_7d: number;
  };
  cancellation_statistics?: {
    total_cancellations: number;
    total_credits_restored: number;
    cancellation_rate_pct: number;
    by_meal_type: Record<string, number>;
  };
}
