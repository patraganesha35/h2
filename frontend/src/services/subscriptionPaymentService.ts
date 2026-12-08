import { apiClient } from './api';
import type { PaginatedResponse } from '@/types/hotel';
import type {
  CheckoutOrderResponse,
  PaymentLedgerItem,
  ReconciliationResult,
  RefundItem,
  StudentPaymentHistoryItem,
  SubscriptionDetail,
} from '@/types/subscriptionPayment';

export interface HotelSubscriptionRow {
  id: string;
  hotel_id: string;
  student_user_id: string;
  meal_plan_id: string;
  status: string;
  meals_remaining: number;
  starts_at: string;
  ends_at: string;
}

export const subscriptionPaymentService = {
  async createSubscriptionOrder(payload: {
    hotel_id: string;
    meal_plan_id: string;
    start_date: string;
    confirm_terms: boolean;
  }): Promise<CheckoutOrderResponse> {
    const { data } = await apiClient.post<CheckoutOrderResponse>('/subscriptions/orders', payload);
    return data;
  },

  async verifyCheckoutPayment(
    subscriptionId: string,
    payload: {
      razorpay_order_id: string;
      razorpay_payment_id: string;
      razorpay_signature: string;
      payment_method?: string;
    }
  ): Promise<SubscriptionDetail> {
    const { data } = await apiClient.post<SubscriptionDetail>(
      `/subscriptions/${subscriptionId}/verify-payment`,
      payload
    );
    return data;
  },

  async sandboxSimulatePayment(subscriptionId: string): Promise<SubscriptionDetail> {
    const { data } = await apiClient.post<SubscriptionDetail>(
      `/subscriptions/${subscriptionId}/sandbox-simulate-payment`
    );
    return data;
  },

  async listMySubscriptions(): Promise<SubscriptionDetail[]> {
    const { data } = await apiClient.get<SubscriptionDetail[]>('/subscriptions/my');
    return data;
  },

  async listMyPayments(): Promise<StudentPaymentHistoryItem[]> {
    const { data } = await apiClient.get<StudentPaymentHistoryItem[]>(
      '/subscriptions/my-payments'
    );
    return data;
  },

  async getSubscriptionDetail(subscriptionId: string): Promise<SubscriptionDetail> {
    const { data } = await apiClient.get<SubscriptionDetail>(`/subscriptions/${subscriptionId}`);
    return data;
  },

  async cancelSubscription(
    subscriptionId: string,
    reason: string
  ): Promise<SubscriptionDetail> {
    const { data } = await apiClient.post<SubscriptionDetail>(
      `/subscriptions/${subscriptionId}/cancel`,
      { reason }
    );
    return data;
  },

  // Hotel Owner Payment Management
  async listHotelPayments(
    hotelId: string,
    page = 1,
    pageSize = 20
  ): Promise<PaginatedResponse<PaymentLedgerItem>> {
    const { data } = await apiClient.get<PaginatedResponse<PaymentLedgerItem>>(
      `/hotels/${hotelId}/payments`,
      { params: { page, page_size: pageSize } }
    );
    return data;
  },

  async listHotelSubscriptions(
    hotelId: string,
    page = 1,
    pageSize = 50
  ): Promise<PaginatedResponse<HotelSubscriptionRow>> {
    const { data } = await apiClient.get<PaginatedResponse<HotelSubscriptionRow>>(
      `/hotels/${hotelId}/subscriptions`,
      { params: { page, page_size: pageSize } }
    );
    return data;
  },

  async recordManualPayment(
    hotelId: string,
    payload: {
      subscription_id?: string;
      student_user_id?: string;
      amount_paise: number;
      payment_method: 'CASH' | 'UPI_OFFLINE' | 'BANK_TRANSFER' | 'CHEQUE' | 'CARD_POS';
      reference: string;
      notes?: string;
    }
  ): Promise<PaymentLedgerItem> {
    const { data } = await apiClient.post<PaymentLedgerItem>(
      `/hotels/${hotelId}/payments/manual`,
      payload
    );
    return data;
  },

  async issueRefund(
    hotelId: string,
    paymentId: string,
    payload: { amount_paise?: number; reason: string }
  ): Promise<RefundItem> {
    const { data } = await apiClient.post<RefundItem>(
      `/hotels/${hotelId}/payments/${paymentId}/refund`,
      payload
    );
    return data;
  },

  async listRefunds(hotelId: string): Promise<RefundItem[]> {
    const { data } = await apiClient.get<RefundItem[]>(`/hotels/${hotelId}/refunds`);
    return data;
  },

  async reconcilePayments(hotelId: string): Promise<ReconciliationResult> {
    const { data } = await apiClient.post<ReconciliationResult>(
      `/hotels/${hotelId}/payments/reconcile`
    );
    return data;
  },
};
