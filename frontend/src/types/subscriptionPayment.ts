export type SubscriptionStatus =
  | 'PENDING_PAYMENT'
  | 'ACTIVE'
  | 'EXPIRED'
  | 'CANCELLED'
  | 'SUSPENDED'
  | 'REFUNDED';

export interface PaymentOrderInfo {
  id: string;
  hotel_id: string;
  subscription_id: string;
  student_user_id: string;
  provider: string;
  provider_order_id: string;
  amount_paise: number;
  currency: string;
  status: string;
  receipt: string;
  created_at: string;
}

export interface PaymentLedgerItem {
  id: string;
  hotel_id: string;
  subscription_id: string | null;
  payment_order_id: string | null;
  student_user_id: string | null;
  student_email: string | null;
  provider: string;
  provider_order_id: string | null;
  provider_payment_id: string | null;
  amount_paise: number;
  currency: string;
  status: string;
  payment_method: string;
  is_manual: boolean;
  recorded_by_user_id: string | null;
  recorded_by_email: string | null;
  reference: string;
  failure_reason: string | null;
  created_at: string;
}

export interface SubscriptionDetail {
  id: string;
  hotel_id: string;
  hotel_name: string | null;
  student_user_id: string;
  meal_plan_id: string;
  status: SubscriptionStatus;
  total_credits: number;
  meals_remaining: number;
  credits_issued: boolean;
  credits_issued_at: string | null;
  amount_paise: number;
  currency: string;
  plan_snapshot: Record<string, unknown>;
  starts_at: string;
  ends_at: string;
  activated_at: string | null;
  cancelled_at: string | null;
  cancellation_reason: string | null;
  is_currently_usable: boolean;
  latest_order: PaymentOrderInfo | null;
  payments: PaymentLedgerItem[];
  created_at: string;
}

export interface CheckoutOrderResponse {
  subscription: SubscriptionDetail;
  payment_order: PaymentOrderInfo;
  razorpay_key_id: string;
  razorpay_mode: string;
}

export interface RefundItem {
  id: string;
  hotel_id: string;
  payment_id: string;
  subscription_id: string | null;
  provider: string;
  provider_refund_id: string | null;
  amount_paise: number;
  currency: string;
  status: string;
  reason: string;
  initiated_by_user_id: string | null;
  created_at: string;
}

export interface ReconciliationResult {
  checked: number;
  reconciled_paid: number;
  reconciled_failed: number;
  unchanged: number;
}

export interface StudentPaymentHistoryItem {
  id: string;
  hotel_id: string;
  hotel_name: string;
  subscription_id: string | null;
  plan_name: string | null;
  provider: string;
  provider_order_id: string | null;
  provider_payment_id: string | null;
  payment_method: string;
  amount_paise: number;
  currency: string;
  status: string;
  is_manual: boolean;
  reference: string;
  failure_reason: string | null;
  refunds: RefundItem[];
  created_at: string;
}
