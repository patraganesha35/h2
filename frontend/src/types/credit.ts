export type CreditTransactionType =
  | 'INITIAL_CREDIT'
  | 'MEAL_CONSUMED'
  | 'MEAL_CANCELLED'
  | 'HOTEL_CLOSED'
  | 'ADMIN_ADJUSTMENT'
  | 'REFUND_ADJUSTMENT'
  | 'EXPIRY';

export interface CreditTransactionItem {
  id: string;
  hotel_id: string;
  account_id: string;
  amount: number;
  balance_after: number;
  transaction_type: CreditTransactionType;
  reference_id: string | null;
  description: string;
  created_by_user_id: string | null;
  created_by_email: string | null;
  created_at: string;
}

export interface CreditAccountSummary {
  id: string;
  hotel_id: string;
  hotel_name: string | null;
  hotel_timezone: string;
  subscription_id: string;
  student_user_id: string;
  plan_name: string;
  initial_credits: number;
  current_balance: number;
  reserved_credits: number;
  available_credits: number;
  rollover_credits: number;
  status: string;
  expires_at: string;
  grace_ends_at: string | null;
  last_reconciled_at: string | null;
  ledger_sum: number;
  is_reconciled: boolean;
  created_at: string;
}

export interface CreditAccountDetail {
  account: CreditAccountSummary;
  transactions: CreditTransactionItem[];
}

export interface UpcomingMealSlot {
  subscription_id: string;
  hotel_id: string;
  hotel_name: string;
  hotel_timezone: string;
  meal_date: string;
  meal_type: string;
  service_start: string;
  service_end: string;
  deadline_at: string;
  deadline_local_display: string;
  status: 'AVAILABLE' | 'RESERVED' | 'CANCELLED' | 'CONSUMED' | 'HOTEL_CLOSED' | string;
  reservation_id: string | null;
  can_book: boolean;
  can_cancel: boolean;
  block_reason: string | null;
  expected_meal_count: number;
}

export interface MealWalletData {
  total_available_credits: number;
  total_reserved_credits: number;
  total_rollover_credits: number;
  total_consumed_credits?: number;
  total_restored_credits?: number;
  total_expired_credits?: number;
  accounts: CreditAccountSummary[];
  recent_transactions: CreditTransactionItem[];
}

export interface MealCancellationConfirmation {
  cancellation_id: string;
  subscription_id: string;
  hotel_id: string;
  meal_date: string;
  meal_type: string;
  status: string;
  credits_restored: number;
  credit_transaction_id: string | null;
  new_current_balance: number;
  new_available_balance: number;
  expected_meal_count: number;
  deadline_at: string;
  cancelled_at: string;
  message: string;
}

export interface ExpectedMealCountItem {
  meal_date: string;
  meal_type: string;
  active_subscribers: number;
  reserved_count: number;
  cancelled_count: number;
  consumed_count: number;
  is_hotel_closed: boolean;
  expected_meal_count: number;
}

export interface HotelClosureItem {
  id: string;
  hotel_id: string;
  closure_date: string;
  meal_type: string;
  reason: string;
  compensated_accounts: number;
  created_at: string;
}
