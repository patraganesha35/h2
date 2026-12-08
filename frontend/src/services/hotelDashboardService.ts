import { apiClient } from './api';
import type { PaginatedResponse } from '@/types/hotel';
import type { AttendanceRecordView } from '@/types/attendance';
import type {
  ComprehensiveReportsData,
  DashboardOverviewMetrics,
  EnrichedHotelSubscription,
  HotelStudentDetail,
  HotelStudentRow,
} from '@/types/hotelDashboard';

export const hotelDashboardService = {
  async getOverviewMetrics(hotelId: string): Promise<DashboardOverviewMetrics> {
    const { data } = await apiClient.get<DashboardOverviewMetrics>(
      `/hotels/${hotelId}/dashboard/overview`
    );
    return data;
  },

  async listStudents(
    hotelId: string,
    params?: {
      q?: string;
      status_filter?: 'all' | 'active' | 'expiring' | 'inactive';
      page?: number;
      page_size?: number;
    }
  ): Promise<PaginatedResponse<HotelStudentRow>> {
    const { data } = await apiClient.get<PaginatedResponse<HotelStudentRow>>(
      `/hotels/${hotelId}/dashboard/students`,
      { params }
    );
    return data;
  },

  async getStudentDetail(hotelId: string, studentUserId: string): Promise<HotelStudentDetail> {
    const { data } = await apiClient.get<HotelStudentDetail>(
      `/hotels/${hotelId}/dashboard/students/${studentUserId}`
    );
    return data;
  },

  async listSubscriptions(
    hotelId: string,
    params?: { q?: string; status_filter?: string; page?: number; page_size?: number }
  ): Promise<PaginatedResponse<EnrichedHotelSubscription>> {
    const { data } = await apiClient.get<PaginatedResponse<EnrichedHotelSubscription>>(
      `/hotels/${hotelId}/dashboard/subscriptions`,
      { params }
    );
    return data;
  },

  async listAttendanceHistory(
    hotelId: string,
    params?: {
      date_from?: string;
      date_to?: string;
      meal_type?: string;
      q?: string;
      page?: number;
      page_size?: number;
    }
  ): Promise<PaginatedResponse<AttendanceRecordView>> {
    const { data } = await apiClient.get<PaginatedResponse<AttendanceRecordView>>(
      `/hotels/${hotelId}/dashboard/attendance/history`,
      { params }
    );
    return data;
  },

  async exportAttendance(
    hotelId: string,
    params: {
      date_from?: string;
      date_to?: string;
      meal_type?: string;
      q?: string;
      format: 'csv' | 'excel';
    }
  ): Promise<Blob> {
    const { data } = await apiClient.get<Blob>(`/hotels/${hotelId}/dashboard/attendance/export`, {
      params,
      responseType: 'blob',
    });
    return data;
  },

  async getComprehensiveReports(
    hotelId: string,
    params?: { target_date?: string; month?: string }
  ): Promise<ComprehensiveReportsData> {
    const { data } = await apiClient.get<ComprehensiveReportsData>(
      `/hotels/${hotelId}/dashboard/reports`,
      { params }
    );
    return data;
  },

  async exportComprehensiveReports(
    hotelId: string,
    params: { target_date?: string; month?: string; format: 'csv' | 'excel' }
  ): Promise<Blob> {
    const { data } = await apiClient.get<Blob>(`/hotels/${hotelId}/dashboard/reports/export`, {
      params,
      responseType: 'blob',
    });
    return data;
  },
};
