import { apiClient } from './api';
import type { PaginatedResponse } from '@/types/hotel';
import type {
  CheckInConfirmation,
  OwnerAttendanceSummary,
  PermanentQrInfo,
  QrScanResolution,
  ServiceControlInfo,
  StudentAttendanceHistoryItem,
} from '@/types/attendance';

export const attendanceService = {
  async listMyAttendanceHistory(
    page = 1,
    pageSize = 20
  ): Promise<PaginatedResponse<StudentAttendanceHistoryItem>> {
    const { data } = await apiClient.get<PaginatedResponse<StudentAttendanceHistoryItem>>(
      '/attendance/history',
      { params: { page, page_size: pageSize } }
    );
    return data;
  },
  async scanPermanentQr(qrInput: string): Promise<QrScanResolution> {
    const { data } = await apiClient.post<QrScanResolution>('/attendance/scan', {
      qr_input: qrInput,
    });
    return data;
  },

  async checkIn(payload: {
    qr_input: string;
    subscription_id: string;
    meal_type: string;
    idempotency_key: string;
  }): Promise<CheckInConfirmation> {
    const { data } = await apiClient.post<CheckInConfirmation>('/attendance/check-in', payload);
    return data;
  },

  // Owner-only QR & Attendance controls
  async getPermanentQr(hotelId: string): Promise<PermanentQrInfo> {
    const { data } = await apiClient.get<PermanentQrInfo>(`/hotels/${hotelId}/qr`);
    return data;
  },

  async revokeAndReplaceQr(hotelId: string, reason: string): Promise<PermanentQrInfo> {
    const { data } = await apiClient.post<PermanentQrInfo>(
      `/hotels/${hotelId}/qr/revoke-replace`,
      { reason }
    );
    return data;
  },

  async getOwnerAttendanceSummary(
    hotelId: string,
    targetDate?: string
  ): Promise<OwnerAttendanceSummary> {
    const { data } = await apiClient.get<OwnerAttendanceSummary>(
      `/hotels/${hotelId}/attendance/summary`,
      { params: targetDate ? { target_date: targetDate } : undefined }
    );
    return data;
  },

  async setServiceOpenState(
    hotelId: string,
    mealType: string,
    payload: { service_date?: string; is_open: boolean }
  ): Promise<ServiceControlInfo> {
    const { data } = await apiClient.put<ServiceControlInfo>(
      `/hotels/${hotelId}/attendance/services/${mealType}`,
      payload
    );
    return data;
  },
};
