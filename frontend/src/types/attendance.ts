export interface PermanentQrInfo {
  id: string;
  hotel_id: string;
  hotel_name: string;
  qr_token: string;
  scan_url: string;
  svg_markup: string;
  version: number;
  is_active: boolean;
  created_at: string;
}

export interface ScannedServiceOption {
  meal_type: string;
  service_start: string;
  service_end: string;
  is_open: boolean;
  within_service_window: boolean;
  is_hotel_closed: boolean;
  eligible_to_check_in: boolean;
  already_checked_in: boolean;
  is_cancelled: boolean;
  block_reason: string | null;
}

export interface ScannedSubscriptionOption {
  subscription_id: string;
  plan_name: string;
  status: string;
  available_credits: number;
  current_balance: number;
  starts_at: string;
  ends_at: string;
  eligible_services: ScannedServiceOption[];
}

export interface QrScanResolution {
  hotel_id: string;
  hotel_name: string;
  hotel_city: string | null;
  hotel_timezone: string;
  service_date: string;
  qr_version: number;
  subscriptions: ScannedSubscriptionOption[];
}

export interface CheckInConfirmation {
  attendance_id: string;
  status: string;
  hotel_id: string;
  hotel_name: string;
  subscription_id: string;
  student_name: string;
  service_date: string;
  meal_type: string;
  scanned_at: string;
  credits_remaining: number;
  available_credits: number;
  credit_transaction_id: string | null;
  idempotent_replay: boolean;
  message: string;
}

export interface ServiceControlInfo {
  hotel_id: string;
  service_date: string;
  meal_type: string;
  is_open: boolean;
  updated_at: string;
}

export interface MealServiceSummaryItem {
  meal_type: string;
  service_start: string;
  service_end: string;
  is_open: boolean;
  expected_meals: number;
  checked_in_count: number;
  cancelled_count: number;
  pending_arrivals: number;
}

export interface AttendanceRecordView {
  id: string;
  hotel_id: string;
  subscription_id: string;
  student_user_id: string;
  student_name: string;
  student_email: string | null;
  service_date: string;
  meal_type: string;
  status: string;
  scanned_at: string;
}

export interface OwnerAttendanceSummary {
  hotel_id: string;
  hotel_name: string;
  hotel_timezone: string;
  service_date: string;
  expected_meals: number;
  total_checked_in: number;
  cancelled_meals: number;
  pending_arrivals: number;
  meal_breakdown: MealServiceSummaryItem[];
  recent_attendance: AttendanceRecordView[];
}

export interface StudentAttendanceHistoryItem {
  id: string;
  hotel_id: string;
  hotel_name: string;
  subscription_id: string;
  service_date: string;
  meal_type: string;
  status: string;
  scanned_at: string;
  food_served: string[];
}
