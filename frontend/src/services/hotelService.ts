import { apiClient } from './api';
import type { HotelStatus } from '@/types/auth';
import type {
  AdminOverview,
  AuditLogEntry,
  HotelDetail,
  HotelInvitation,
  HotelOnboardPayload,
  HotelOverview,
  HotelProfileUpdatePayload,
  HotelSettings,
  MealPlan,
  OperatingHoursMap,
  PaginatedResponse,
  PublicHotelDetail,
  PublicHotelSummary,
  StaffMembership,
} from '@/types/hotel';

export const hotelService = {
  // Student Discovery
  async browseHotels(params: {
    q?: string;
    city?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedResponse<PublicHotelSummary>> {
    const { data } = await apiClient.get<PaginatedResponse<PublicHotelSummary>>(
      '/discover/hotels',
      { params }
    );
    return data;
  },

  async listCities(): Promise<string[]> {
    const { data } = await apiClient.get<string[]>('/discover/hotels/cities');
    return data;
  },

  async getPublicHotelDetail(hotelId: string): Promise<PublicHotelDetail> {
    const { data } = await apiClient.get<PublicHotelDetail>(`/discover/hotels/${hotelId}`);
    return data;
  },

  // Hotel Onboarding
  async onboardHotel(payload: HotelOnboardPayload): Promise<HotelDetail> {
    const { data } = await apiClient.post<HotelDetail>('/hotels/onboard', payload);
    return data;
  },

  // Owner / Manager / Staff Dashboard
  async getOverview(hotelId: string): Promise<HotelOverview> {
    const { data } = await apiClient.get<HotelOverview>(`/hotels/${hotelId}/overview`);
    return data;
  },

  async updateProfile(hotelId: string, payload: HotelProfileUpdatePayload): Promise<HotelDetail> {
    const { data } = await apiClient.patch<HotelDetail>(`/hotels/${hotelId}/profile`, payload);
    return data;
  },

  async updateOperatingHours(
    hotelId: string,
    operating_hours: OperatingHoursMap
  ): Promise<HotelDetail> {
    const { data } = await apiClient.put<HotelDetail>(
      `/hotels/${hotelId}/operating-hours`,
      { operating_hours }
    );
    return data;
  },

  async getSettings(hotelId: string): Promise<HotelSettings> {
    const { data } = await apiClient.get<HotelSettings>(`/hotels/${hotelId}/settings`);
    return data;
  },

  async updateSettings(hotelId: string, payload: HotelSettings): Promise<HotelSettings> {
    const { data } = await apiClient.put<HotelSettings>(`/hotels/${hotelId}/settings`, payload);
    return data;
  },

  // Staff Management
  async listStaff(hotelId: string): Promise<StaffMembership[]> {
    const { data } = await apiClient.get<StaffMembership[]>(`/hotels/${hotelId}/staff`);
    return data;
  },

  async listInvitations(hotelId: string): Promise<HotelInvitation[]> {
    const { data } = await apiClient.get<HotelInvitation[]>(
      `/hotels/${hotelId}/staff/invitations`
    );
    return data;
  },

  async inviteStaff(
    hotelId: string,
    payload: { email: string; role: 'HOTEL_MANAGER' | 'HOTEL_STAFF' }
  ): Promise<HotelInvitation> {
    const { data } = await apiClient.post<HotelInvitation>(
      `/hotels/${hotelId}/staff/invite`,
      payload
    );
    return data;
  },

  async updateStaff(
    hotelId: string,
    membershipId: string,
    payload: { role?: 'HOTEL_MANAGER' | 'HOTEL_STAFF'; is_active?: boolean }
  ): Promise<StaffMembership> {
    const { data } = await apiClient.patch<StaffMembership>(
      `/hotels/${hotelId}/staff/${membershipId}`,
      payload
    );
    return data;
  },

  async listStaffActivity(
    hotelId: string,
    page = 1,
    pageSize = 10
  ): Promise<PaginatedResponse<AuditLogEntry>> {
    const { data } = await apiClient.get<PaginatedResponse<AuditLogEntry>>(
      `/hotels/${hotelId}/staff/activity`,
      { params: { page, page_size: pageSize } }
    );
    return data;
  },

  async listMealPlans(hotelId: string): Promise<PaginatedResponse<MealPlan>> {
    const { data } = await apiClient.get<PaginatedResponse<MealPlan>>(
      `/hotels/${hotelId}/meal-plans`
    );
    return data;
  },

  async createMealPlan(
    hotelId: string,
    payload: {
      name: string;
      description?: string;
      price_paise: number;
      duration_days: number;
      meals_per_day: number;
      is_published: boolean;
    }
  ): Promise<MealPlan> {
    const { data } = await apiClient.post<MealPlan>(`/hotels/${hotelId}/meal-plans`, payload);
    return data;
  },

  // Admin Governance
  async getAdminOverview(): Promise<AdminOverview> {
    const { data } = await apiClient.get<AdminOverview>('/admin/overview');
    return data;
  },

  async listAdminHotels(params: {
    status?: HotelStatus;
    city?: string;
    q?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedResponse<HotelDetail>> {
    const { data } = await apiClient.get<PaginatedResponse<HotelDetail>>('/admin/hotels', {
      params,
    });
    return data;
  },

  async approveHotel(hotelId: string): Promise<HotelDetail> {
    const { data } = await apiClient.post<HotelDetail>(`/admin/hotels/${hotelId}/approve`);
    return data;
  },

  async rejectHotel(hotelId: string, reason: string): Promise<HotelDetail> {
    const { data } = await apiClient.post<HotelDetail>(`/admin/hotels/${hotelId}/reject`, {
      reason,
    });
    return data;
  },

  async suspendHotel(hotelId: string, reason: string): Promise<HotelDetail> {
    const { data } = await apiClient.post<HotelDetail>(`/admin/hotels/${hotelId}/suspend`, {
      reason,
    });
    return data;
  },
};
