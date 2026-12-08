import { apiClient } from './api';
import type { UserProfile } from '@/types/auth';
import type { HotelDetail } from '@/types/hotel';
import type {
  AdminAuditedCreditAdjustmentPayload,
  AdminHotelProfile,
  AdminMonitoringResponse,
  HotelPlatformSubAssignPayload,
  HotelPlatformSubscription,
  HotelPlatformSubUpdatePayload,
  PlatformPlan,
  PlatformPlanCreatePayload,
  PlatformPlanUpdatePayload,
} from '@/types/platformAdmin';

export const platformAdminService = {
  async listUsers(): Promise<UserProfile[]> {
    const res = await apiClient.get<UserProfile[]>('/admin/users');
    return res.data;
  },

  async updateUserStatus(
    userId: string,
    payload: { is_active: boolean; reason: string }
  ): Promise<UserProfile> {
    const res = await apiClient.post<UserProfile>(`/admin/users/${userId}/status`, payload);
    return res.data;
  },

  async getHotelProfile(hotelId: string): Promise<AdminHotelProfile> {
    const res = await apiClient.get<AdminHotelProfile>(`/admin/hotels/${hotelId}/profile`);
    return res.data;
  },

  async reactivateHotel(hotelId: string, reason?: string): Promise<HotelDetail> {
    const res = await apiClient.post<HotelDetail>(`/admin/hotels/${hotelId}/reactivate`, {
      reason: reason || 'Reactivated by platform admin',
    });
    return res.data;
  },

  async listPlatformPlans(): Promise<PlatformPlan[]> {
    const res = await apiClient.get<PlatformPlan[]>('/admin/platform-plans');
    return res.data;
  },

  async createPlatformPlan(payload: PlatformPlanCreatePayload): Promise<PlatformPlan> {
    const res = await apiClient.post<PlatformPlan>('/admin/platform-plans', payload);
    return res.data;
  },

  async updatePlatformPlan(
    planId: string,
    payload: PlatformPlanUpdatePayload
  ): Promise<PlatformPlan> {
    const res = await apiClient.patch<PlatformPlan>(`/admin/platform-plans/${planId}`, payload);
    return res.data;
  },

  async listHotelSubscriptions(params?: {
    hotel_id?: string;
    status?: string;
  }): Promise<HotelPlatformSubscription[]> {
    const res = await apiClient.get<HotelPlatformSubscription[]>('/admin/hotel-subscriptions', {
      params,
    });
    return res.data;
  },

  async assignHotelSubscription(
    hotelId: string,
    payload: HotelPlatformSubAssignPayload
  ): Promise<HotelPlatformSubscription> {
    const res = await apiClient.post<HotelPlatformSubscription>(
      `/admin/hotels/${hotelId}/platform-subscription`,
      payload
    );
    return res.data;
  },

  async updateHotelSubscription(
    subId: string,
    payload: HotelPlatformSubUpdatePayload
  ): Promise<HotelPlatformSubscription> {
    const res = await apiClient.patch<HotelPlatformSubscription>(
      `/admin/hotel-subscriptions/${subId}`,
      payload
    );
    return res.data;
  },

  async auditedCreditAdjustment(
    hotelId: string,
    payload: AdminAuditedCreditAdjustmentPayload
  ): Promise<{
    subscription_id: string;
    account_id: string;
    amount: number;
    new_balance: number;
    reason: string;
  }> {
    const res = await apiClient.post(
      `/admin/hotels/${hotelId}/audited-credit-adjustment`,
      payload
    );
    return res.data;
  },

  async getMonitoring(): Promise<AdminMonitoringResponse> {
    const res = await apiClient.get<AdminMonitoringResponse>('/admin/monitoring');
    return res.data;
  },
};
