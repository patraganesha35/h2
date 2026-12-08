import { apiClient } from './api';
import type {
  BackgroundJobRunItem,
  NotificationItem,
  NotificationListData,
  PushConfigData,
  PushSubscriptionItem,
} from '@/types/notification';

export const notificationService = {
  async listNotifications(params?: {
    unread_only?: boolean;
    page?: number;
    page_size?: number;
  }): Promise<NotificationListData> {
    const { data } = await apiClient.get<NotificationListData>('/notifications', { params });
    return data;
  },

  async markRead(notificationId: string): Promise<NotificationItem> {
    const { data } = await apiClient.post<NotificationItem>(
      `/notifications/${notificationId}/read`
    );
    return data;
  },

  async markAllRead(): Promise<{ marked_read: number }> {
    const { data } = await apiClient.post<{ marked_read: number }>('/notifications/read-all');
    return data;
  },

  async getPushConfig(): Promise<PushConfigData> {
    const { data } = await apiClient.get<PushConfigData>('/notifications/push-config');
    return data;
  },

  async registerPushSubscription(payload: {
    endpoint: string;
    keys?: { p256dh: string; auth: string };
  }): Promise<PushSubscriptionItem> {
    const { data } = await apiClient.post<PushSubscriptionItem>(
      '/notifications/push-subscriptions',
      payload
    );
    return data;
  },

  async removePushSubscription(endpoint: string): Promise<{ deactivated: boolean }> {
    const { data } = await apiClient.delete<{ deactivated: boolean }>(
      '/notifications/push-subscriptions',
      { params: { endpoint } }
    );
    return data;
  },

  // Admin Automation Job Controls
  async listJobRuns(jobName?: string): Promise<BackgroundJobRunItem[]> {
    const { data } = await apiClient.get<BackgroundJobRunItem[]>('/admin/jobs/runs', {
      params: jobName ? { job_name: jobName } : undefined,
    });
    return data;
  },

  async triggerJob(
    jobName: string,
    options?: { allow_duplicate?: boolean; month?: string }
  ): Promise<BackgroundJobRunItem> {
    const { data } = await apiClient.post<BackgroundJobRunItem>(
      `/admin/jobs/run/${jobName}`,
      null,
      { params: options }
    );
    return data;
  },
};
