import { describe, it, expect, vi, beforeEach } from 'vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider } from '@/context/AuthContext';
import { AppRoutes } from '@/routes/AppRoutes';
import { authService } from '@/services/authService';
import { notificationService } from '@/services/notificationService';
import { hotelService } from '@/services/hotelService';
import { hotelDashboardService } from '@/services/hotelDashboardService';
import * as apiModule from '@/services/api';
import type { UserProfile } from '@/types/auth';
import type { ComprehensiveReportsData } from '@/types/hotelDashboard';

vi.mock('@/services/healthService', () => ({
  useHealthCheck: () => ({
    data: { status: 'healthy', database: 'connected', version: '0.10.0', environment: 'test' },
    isSuccess: true,
    isError: false,
    isLoading: false,
  }),
}));

function renderApp(initialEntries: string[]) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={initialEntries}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

const studentProfile: UserProfile = {
  id: 'u-p10-stud',
  full_name: 'Neha Student',
  email: 'neha.p10@campus.edu',
  phone_number: '+919800002001',
  is_active: true,
  is_superuser: false,
  platform_roles: [],
  memberships: [
    {
      id: 'm-p10-1',
      hotel_id: 'h-p10-1',
      hotel_name: 'Emerald Dining',
      hotel_slug: 'emerald-dining',
      hotel_status: 'APPROVED',
      role: 'STUDENT',
      is_active: true,
    },
  ],
  created_at: new Date().toISOString(),
};

const ownerProfile: UserProfile = {
  ...studentProfile,
  id: 'u-p10-owner',
  full_name: 'Owner P10',
  email: 'owner.p10@hotel.in',
  memberships: [
    {
      ...studentProfile.memberships[0],
      id: 'm-p10-owner',
      role: 'HOTEL_OWNER',
    },
  ],
};

const adminProfile: UserProfile = {
  ...studentProfile,
  id: 'u-p10-admin',
  full_name: 'Super Admin P10',
  email: 'admin.p10@mealpass.com',
  is_superuser: true,
  platform_roles: ['SUPER_ADMIN'],
  memberships: [],
};

function mockAuth(profile: UserProfile) {
  vi.spyOn(apiModule, 'getCsrfToken').mockReturnValue('csrf-p10');
  vi.spyOn(authService, 'refresh').mockResolvedValue({
    access_token: 'tok-p10',
    token_type: 'bearer',
    expires_in: 900,
    csrf_token: 'csrf-p10',
    user: profile,
  });
}

describe('MealPass Phase 10 Notifications, Reports Exports & Background Automation', () => {
  beforeEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('displays unread notification bell badge, notifications feed, mark read, and browser push opt-in', async () => {
    const user = userEvent.setup();
    mockAuth(studentProfile);

    vi.spyOn(notificationService, 'listNotifications').mockResolvedValue({
      items: [
        {
          id: 'notif-1',
          user_id: 'u-p10-stud',
          hotel_id: 'h-p10-1',
          event_type: 'PAYMENT_CONFIRMATION',
          title: 'Payment Confirmed — Monthly Flexi',
          body: '20 meal credits are now active in your wallet.',
          payload: {},
          is_read: false,
          read_at: null,
          created_at: '2026-12-01T10:00:00Z',
          deliveries: [
            {
              id: 'del-1',
              notification_id: 'notif-1',
              channel: 'IN_APP',
              recipient_address: 'u-p10-stud',
              status: 'SENT',
              attempt_count: 1,
              max_attempts: 3,
              scheduled_for: '2026-12-01T10:00:00Z',
              next_retry_at: null,
              sent_at: '2026-12-01T10:00:00Z',
              last_error: null,
              created_at: '2026-12-01T10:00:00Z',
            },
            {
              id: 'del-2',
              notification_id: 'notif-1',
              channel: 'EMAIL',
              recipient_address: 'neha.p10@campus.edu',
              status: 'SENT',
              attempt_count: 1,
              max_attempts: 3,
              scheduled_for: '2026-12-01T10:00:00Z',
              next_retry_at: null,
              sent_at: '2026-12-01T10:00:00Z',
              last_error: null,
              created_at: '2026-12-01T10:00:00Z',
            },
          ],
        },
      ],
      total: 1,
      unread_count: 1,
      page: 1,
      page_size: 15,
      pages: 1,
    });
    const markAllSpy = vi
      .spyOn(notificationService, 'markAllRead')
      .mockResolvedValue({ marked_read: 1 });
    const regPushSpy = vi.spyOn(notificationService, 'registerPushSubscription').mockResolvedValue({
      id: 'ps-1',
      user_id: 'u-p10-stud',
      endpoint: 'https://push.mealpass.local/browser/1',
      is_active: true,
      created_at: new Date().toISOString(),
    });

    Object.defineProperty(window, 'Notification', {
      configurable: true,
      value: {
        requestPermission: vi.fn().mockResolvedValue('granted'),
      },
    });

    renderApp(['/notifications']);
    expect(await screen.findByText(/Payment Confirmed — Monthly Flexi/i)).toBeInTheDocument();
    expect(screen.getByText('EMAIL: SENT')).toBeInTheDocument();
    expect(screen.getByLabelText('Notifications')).toHaveTextContent('1');

    await user.click(screen.getByRole('button', { name: /Mark All Read/i }));
    await waitFor(() => expect(markAllSpy).toHaveBeenCalledTimes(1));

    await user.click(screen.getByRole('button', { name: /Enable Browser Push/i }));
    expect(
      await screen.findByText(/Browser push notifications enabled for this device/i)
    ).toBeInTheDocument();
    expect(regPushSpy).toHaveBeenCalledTimes(1);
  });

  it('renders extended Weekly Consumption, Unused Credits, Cancellation Stats & CSV/Excel report exports on HotelReportsPage', async () => {
    const user = userEvent.setup();
    mockAuth(ownerProfile);

    const extReport: ComprehensiveReportsData = {
      hotel_id: 'h-p10-1',
      hotel_name: 'Emerald Dining',
      hotel_timezone: 'Asia/Kolkata',
      report_date: '2026-12-01',
      report_month: '2026-12',
      daily_attendance: [],
      monthly_attendance: [],
      meal_consumption: [],
      weekly_meal_consumption: [
        { week_date: '2026-12-01', meal_type: 'LUNCH', consumed_credits: 18, cancelled_meals: 2 },
      ],
      subscriptions: {
        total_subscriptions: 25,
        active_count: 20,
        pending_payment_count: 1,
        expired_count: 3,
        cancelled_count: 1,
        refunded_count: 0,
        expiring_within_7_days: 2,
      },
      payments: {
        online_captured_paise: 4000000,
        manual_offline_paise: 500000,
        gross_collected_paise: 4500000,
        failed_attempts_count: 0,
        refunded_paise: 0,
        net_revenue_paise: 4500000,
      },
      credits: {
        total_accounts: 20,
        total_initial_issued: 400,
        total_consumed: 160,
        total_admin_adjusted: 0,
        total_expired: 10,
        total_rollover_preserved: 5,
        total_outstanding_balance: 230,
      },
      unused_meal_credits: {
        total_active_accounts: 20,
        total_unused_credits: 215,
        total_reserved_credits: 15,
        total_rollover_credits: 5,
        expiring_unused_credits_7d: 14,
      },
      cancellation_statistics: {
        total_cancellations: 6,
        total_credits_restored: 6,
        cancellation_rate_pct: 3.6,
        by_meal_type: { LUNCH: 4, DINNER: 2 },
      },
    };

    vi.spyOn(hotelDashboardService, 'getComprehensiveReports').mockResolvedValue(extReport);
    const expSpy = vi
      .spyOn(hotelDashboardService, 'exportComprehensiveReports')
      .mockResolvedValue(new Blob(['report-data'], { type: 'text/csv' }));
    vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:rep');
    vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {});

    renderApp(['/hotel/reports']);
    expect(await screen.findByText(/Weekly Meal Consumption \(7d\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Unused Meal Credits/i)).toBeInTheDocument();
    expect(screen.getByText(/Cancellation Statistics/i)).toBeInTheDocument();
    expect(screen.getByText('215')).toBeInTheDocument();
    expect(screen.getByText('3.6%')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Export CSV/i }));
    await waitFor(() =>
      expect(expSpy).toHaveBeenCalledWith(
        'h-p10-1',
        expect.objectContaining({ format: 'csv' })
      )
    );

    await user.click(screen.getByRole('button', { name: /Export Excel/i }));
    await waitFor(() =>
      expect(expSpy).toHaveBeenCalledWith(
        'h-p10-1',
        expect.objectContaining({ format: 'excel' })
      )
    );
  });

  it('triggers background automation jobs and displays execution history on AdminDashboard', async () => {
    const user = userEvent.setup();
    mockAuth(adminProfile);

    vi.spyOn(hotelService, 'getAdminOverview').mockResolvedValue({
      total_users: 10,
      total_hotels: 2,
      pending_hotels: 0,
      approved_hotels: 2,
      total_memberships: 8,
    });
    vi.spyOn(hotelService, 'listAdminHotels').mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 10,
      pages: 1,
    });
    vi.spyOn(notificationService, 'listJobRuns').mockResolvedValue([
      {
        id: 'run-1',
        job_name: 'expiry_reminders',
        job_key: 'expiry_reminders:2026-12-01',
        hotel_id: null,
        status: 'SUCCEEDED',
        attempt_count: 1,
        max_attempts: 3,
        result_summary: { checked_expiring: 2, reminders_emitted: 2 },
        error_message: null,
        started_at: '2026-12-01T08:00:00Z',
        finished_at: '2026-12-01T08:00:01Z',
        created_at: '2026-12-01T08:00:00Z',
      },
    ]);
    const triggerSpy = vi.spyOn(notificationService, 'triggerJob').mockResolvedValue({
      id: 'run-2',
      job_name: 'monthly_report_generation',
      job_key: 'monthly_report_generation:2026-12',
      hotel_id: null,
      status: 'SUCCEEDED',
      attempt_count: 1,
      max_attempts: 3,
      result_summary: { hotels_generated: 2 },
      error_message: null,
      started_at: '2026-12-01T09:00:00Z',
      finished_at: '2026-12-01T09:00:02Z',
      created_at: '2026-12-01T09:00:00Z',
    });

    renderApp(['/admin']);
    expect(await screen.findByText(/Background Automation & Scheduled Jobs/i)).toBeInTheDocument();
    expect(await screen.findByText(/Attempts: 1\/3/i)).toBeInTheDocument();

    const runButtons = screen.getAllByRole('button', { name: /^Run$/i });
    expect(runButtons.length).toBe(6);
    await user.click(runButtons[4]); // monthly_report_generation
    await waitFor(() =>
      expect(triggerSpy).toHaveBeenCalledWith('monthly_report_generation', {
        allow_duplicate: true,
      })
    );
  });
});
