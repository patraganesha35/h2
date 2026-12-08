export interface NotificationDeliveryItem {
  id: string;
  notification_id: string;
  channel: 'IN_APP' | 'EMAIL' | 'PUSH' | 'WHATSAPP' | string;
  recipient_address: string | null;
  status: 'PENDING' | 'RETRYING' | 'SENT' | 'FAILED' | 'SKIPPED' | string;
  attempt_count: number;
  max_attempts: number;
  scheduled_for: string;
  next_retry_at: string | null;
  sent_at: string | null;
  last_error: string | null;
  created_at: string;
}

export interface NotificationItem {
  id: string;
  user_id: string;
  hotel_id: string | null;
  event_type: string;
  title: string;
  body: string;
  payload: Record<string, unknown>;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
  deliveries: NotificationDeliveryItem[];
}

export interface NotificationListData {
  items: NotificationItem[];
  total: number;
  unread_count: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface PushConfigData {
  vapid_public_key: string;
  whatsapp_enabled: boolean;
}

export interface PushSubscriptionItem {
  id: string;
  user_id: string;
  endpoint: string;
  is_active: boolean;
  created_at: string;
}

export interface BackgroundJobRunItem {
  id: string;
  job_name: string;
  job_key: string | null;
  hotel_id: string | null;
  status: 'RUNNING' | 'SUCCEEDED' | 'RETRYING' | 'FAILED' | string;
  attempt_count: number;
  max_attempts: number;
  result_summary: Record<string, unknown>;
  error_message: string | null;
  started_at: string;
  finished_at: string | null;
  created_at: string;
}
