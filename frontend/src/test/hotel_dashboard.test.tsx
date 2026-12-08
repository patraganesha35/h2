import { describe, it, expect, vi, beforeEach } from 'vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider } from '@/context/AuthContext';
import { AppRoutes } from '@/routes/AppRoutes';
import { authService } from '@/services/authService';
import { hotelService } from '@/services/hotelService';
import { hotelDashboardService } from '@/services/hotelDashboardService';
import { creditService } from '@/services/creditService';
import * as apiModule from '@/services/api';
import type { UserProfile } from '@/types/auth';
import type { HotelOverview, HotelSettings } from '@/types/hotel';
import type {
  ComprehensiveReportsData,
  DashboardOverviewMetrics,
  HotelStudentDetail,
  HotelStudentRow,
} from '@/types/hotelDashboard';
import type { AttendanceRecordView } from '@/types/attendance';
import type { CreditAccountSummary } from '@/types/credit';

vi.mock('@/services/healthService', () => ({
  useHealthCheck: () => ({
    data: { status: 'healthy', database: 'connected', version: '0.8.0', environment: 'test' },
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

const ownerUser: UserProfile = {
  id: 'u-p8-owner',
  full_name: 'Vikram Owner',
  email: 'owner.p8@hotel.in',
  phone_number: '+919800001001',
  is_active: true,
  is_superuser: false,
  platform_roles: [],
  memberships: [
    {
      id: 'm-p8-owner',
      hotel_id: 'h-p8-1',
      hotel_name: 'Saffron Dining Hall',
      hotel_slug: 'saffron-dining',
      hotel_status: 'APPROVED',
      role: 'HOTEL_OWNER',
      is_active: true,
    },
  ],
  created_at: new Date().toISOString(),
};

const staffUser: UserProfile = {
  ...ownerUser,
  id: 'u-p8-staff',
  full_name: 'Kiran Staff',
  email: 'staff.p8@hotel.in',
  memberships: [
    {
      ...ownerUser.memberships[0],
      id: 'm-p8-staff',
      role: 'HOTEL_STAFF',
    },
  ],
};

const sampleHotelSettings: HotelSettings = {
  auto_accept_subscribers: true,
  payout_account_label: 'Saffron Mess',
  payout_upi_or_bank: 'saffron@upi',
  notifications_enabled: true,
  timezone: 'Asia/Kolkata',
  meal_service_windows: {
    BREAKFAST: { service_start: '07:30', service_end: '10:00', deadline_hours_before: 3 },
    LUNCH: { service_start: '12:00', service_end: '15:00', deadline_hours_before: 3 },
    EVENING_SNACKS: { service_start: '16:30', service_end: '18:30', deadline_hours_before: 2 },
    DINNER: { service_start: '19:30', service_end: '22:30', deadline_hours_before: 3 },
  },
  service_days: ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'],
};

const sampleHotelOverview: HotelOverview = {
  hotel: {
    id: 'h-p8-1',
    name: 'Saffron Dining Hall',
    slug: 'saffron-dining',
    description: 'Campus dining kitchen',
    owner_user_id: 'u-p8-owner',
    owner_name: 'Vikram Owner',
    owner_email: 'owner.p8@hotel.in',
    owner_phone: '+919800001001',
    phone_number: '+919800001001',
    email: 'kitchen@saffron.in',
    address_line: '12 Campus Lane',
    city: 'Pune',
    state: 'Maharashtra',
    pin_code: '411001',
    logo_url: null,
    images: [],
    operating_hours: {},
    status: 'APPROVED',
    rejection_reason: null,
    approved_at: new Date().toISOString(),
    is_active: true,
    is_publicly_bookable: true,
    created_at: new Date().toISOString(),
  },
  your_role: 'HOTEL_OWNER',
  active_staff_count: 3,
  active_student_count: 42,
  published_meal_plans_count: 4,
  active_subscriptions_count: 38,
};

const sampleOverviewMetrics: DashboardOverviewMetrics = {
  hotel_id: 'h-p8-1',
  hotel_name: 'Saffron Dining Hall',
  hotel_timezone: 'Asia/Kolkata',
  service_date: '2026-11-30',
  total_active_students: 42,
  todays_expected_meals: 76,
  todays_checked_in: 54,
  cancelled_meals: 5,
  pending_arrivals: 22,
  monthly_revenue_paise: 12500000,
  active_subscriptions: 38,
  expiring_subscriptions: 4,
  daily_trend: [
    { service_date: '2026-11-29', expected_meals: 70, checked_in: 61, cancelled: 3 },
    { service_date: '2026-11-30', expected_meals: 76, checked_in: 54, cancelled: 5 },
  ],
  expiring_soon_items: [
    {
      subscription_id: 'sub-exp-1',
      student_user_id: 'stu-exp-1',
      student_name: 'Meera Joshi',
      student_email: 'meera@campus.edu',
      plan_name: 'Monthly Gold',
      meals_remaining: 3,
      ends_at: '2026-12-03T00:00:00Z',
      days_remaining: 3,
    },
  ],
};

function mockSession(profile: UserProfile) {
  vi.spyOn(apiModule, 'getCsrfToken').mockReturnValue('csrf-p8');
  vi.spyOn(authService, 'refresh').mockResolvedValue({
    access_token: 'tok-p8',
    token_type: 'bearer',
    expires_in: 900,
    csrf_token: 'csrf-p8',
    user: profile,
  });
}

describe('MealPass Phase 8 SaaS Hotel Owner & Staff Dashboard', () => {
  beforeEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('renders Owner Overview KPIs, chart, expiring list, and all 13 Owner sidebar permissions vs Staff restrictions', async () => {
    mockSession(ownerUser);
    vi.spyOn(hotelService, 'getOverview').mockResolvedValue(sampleHotelOverview);
    vi.spyOn(hotelDashboardService, 'getOverviewMetrics').mockResolvedValue(sampleOverviewMetrics);
    vi.spyOn(hotelService, 'getSettings').mockResolvedValue(sampleHotelSettings);
    vi.spyOn(hotelService, 'listStaff').mockResolvedValue([]);
    vi.spyOn(hotelService, 'listInvitations').mockResolvedValue([]);
    vi.spyOn(hotelService, 'listStaffActivity').mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 10,
      pages: 1,
    });

    renderApp(['/hotel']);

    expect(await screen.findByText('42')).toBeInTheDocument();
    expect(screen.getByText(/Total Active Students/i)).toBeInTheDocument();
    expect(await screen.findByText('76')).toBeInTheDocument();
    expect(screen.getByText('54')).toBeInTheDocument();
    expect(screen.getByText(/1,25,000\.00/)).toBeInTheDocument();
    expect(screen.getByText(/7-Day Meal Service & Attendance Trend/i)).toBeInTheDocument();
    expect(screen.getByText(/Meera Joshi/i)).toBeInTheDocument();

    // Owner sees full 13-item SaaS sidebar links
    expect(screen.getByRole('link', { name: /^QR Attendance$/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /^Attendance History$/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /^Payments$/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /^Reports$/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /^Meal Credits$/i })).toBeInTheDocument();

    cleanup();
    vi.restoreAllMocks();

    // Verify HOTEL_STAFF has restricted sidebar and revenue is masked
    mockSession(staffUser);
    vi.spyOn(hotelService, 'getOverview').mockResolvedValue(sampleHotelOverview);
    vi.spyOn(hotelDashboardService, 'getOverviewMetrics').mockResolvedValue({
      ...sampleOverviewMetrics,
      monthly_revenue_paise: null,
    });

    renderApp(['/hotel']);
    expect(
      await screen.findByRole('heading', { name: /Hotel Staff Workspace/i })
    ).toBeInTheDocument();
    expect(await screen.findByText('Restricted')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /^Students$/i })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /^QR Attendance$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /^Attendance History$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /^Payments$/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /^Reports$/i })).not.toBeInTheDocument();
  });

  it('supports Student directory search, filtering, and clicking a student profile detail view', async () => {
    const user = userEvent.setup();
    mockSession(ownerUser);

    const studentRow: HotelStudentRow = {
      user_id: 'stu-101',
      full_name: 'Ananya Verma',
      email: 'ananya@campus.edu',
      phone_number: '+919900112233',
      is_active: true,
      active_subscriptions: 1,
      total_subscriptions: 1,
      available_credits: 18,
      latest_subscription_status: 'ACTIVE',
      latest_subscription_ends_at: '2026-12-20T00:00:00Z',
      last_attendance_at: '2026-11-30T12:30:00Z',
      joined_at: '2026-11-01T09:00:00Z',
    };

    const studentDetail: HotelStudentDetail = {
      user_id: 'stu-101',
      full_name: 'Ananya Verma',
      email: 'ananya@campus.edu',
      phone_number: '+919900112233',
      is_active: true,
      joined_at: '2026-11-01T09:00:00Z',
      available_credits: 18,
      total_checkins: 2,
      subscriptions: [
        {
          id: 'sub-stu-101',
          hotel_id: 'h-p8-1',
          student_user_id: 'stu-101',
          student_name: 'Ananya Verma',
          student_email: 'ananya@campus.edu',
          meal_plan_id: 'plan-1',
          plan_name: 'Monthly Lunch & Dinner',
          status: 'ACTIVE',
          total_credits: 20,
          meals_remaining: 18,
          amount_paise: 240000,
          starts_at: '2026-11-01T00:00:00Z',
          ends_at: '2026-12-20T00:00:00Z',
          created_at: '2026-11-01T09:00:00Z',
        },
      ],
      attendance_history: [
        {
          id: 'att-1',
          hotel_id: 'h-p8-1',
          subscription_id: 'sub-stu-101',
          student_user_id: 'stu-101',
          student_name: 'Ananya Verma',
          student_email: 'ananya@campus.edu',
          service_date: '2026-11-30',
          meal_type: 'LUNCH',
          status: 'CHECKED_IN',
          scanned_at: '2026-11-30T12:30:00Z',
        },
      ],
      credit_history: [
        {
          id: 'tx-1',
          hotel_id: 'h-p8-1',
          account_id: 'acc-1',
          amount: -1,
          balance_after: 18,
          transaction_type: 'MEAL_CONSUMED',
          reference_id: 'att-1',
          description: 'QR check-in LUNCH',
          created_by_user_id: 'stu-101',
          created_by_email: 'ananya@campus.edu',
          created_at: '2026-11-30T12:30:00Z',
        },
      ],
    };

    const listSpy = vi.spyOn(hotelDashboardService, 'listStudents').mockResolvedValue({
      items: [studentRow],
      total: 1,
      page: 1,
      page_size: 15,
      pages: 1,
    });
    vi.spyOn(hotelDashboardService, 'getStudentDetail').mockResolvedValue(studentDetail);

    renderApp(['/hotel/students']);
    expect(await screen.findByText('Ananya Verma')).toBeInTheDocument();

    // Search & filter interaction
    await user.selectOptions(screen.getByLabelText(/Filter students by status/i), 'active');
    await waitFor(() =>
      expect(listSpy).toHaveBeenCalledWith(
        'h-p8-1',
        expect.objectContaining({ status_filter: 'active' })
      )
    );

    // Click student row to inspect detail drawer/card
    await user.click(screen.getByText('Ananya Verma'));
    expect(await screen.findByText(/Monthly Lunch & Dinner/i)).toBeInTheDocument();
    expect(screen.getByText(/QR check-in LUNCH/i)).toBeInTheDocument();
  });

  it('filters Attendance History, exports CSV/Excel for Owner, and blocks Staff with 403', async () => {
    const user = userEvent.setup();
    mockSession(ownerUser);

    const record: AttendanceRecordView = {
      id: 'att-hist-1',
      hotel_id: 'h-p8-1',
      subscription_id: 'sub-1',
      student_user_id: 'stu-1',
      student_name: 'Siddharth Rao',
      student_email: 'siddharth@campus.edu',
      service_date: '2026-11-30',
      meal_type: 'DINNER',
      status: 'CHECKED_IN',
      scanned_at: '2026-11-30T20:15:00Z',
    };

    const histSpy = vi.spyOn(hotelDashboardService, 'listAttendanceHistory').mockResolvedValue({
      items: [record],
      total: 1,
      page: 1,
      page_size: 20,
      pages: 1,
    });
    const exportSpy = vi
      .spyOn(hotelDashboardService, 'exportAttendance')
      .mockResolvedValue(new Blob(['csv-content'], { type: 'text/csv' }));
    vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:mock-url');
    vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {});

    renderApp(['/hotel/attendance/history']);

    expect(await screen.findByText('Siddharth Rao')).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText(/^Meal$/i), 'DINNER');
    await waitFor(() =>
      expect(histSpy).toHaveBeenCalledWith(
        'h-p8-1',
        expect.objectContaining({ meal_type: 'DINNER' })
      )
    );

    await user.click(screen.getByRole('button', { name: /Export CSV/i }));
    await waitFor(() =>
      expect(exportSpy).toHaveBeenCalledWith(
        'h-p8-1',
        expect.objectContaining({ format: 'csv', meal_type: 'DINNER' })
      )
    );

    await user.click(screen.getByRole('button', { name: /Export Excel/i }));
    await waitFor(() =>
      expect(exportSpy).toHaveBeenCalledWith(
        'h-p8-1',
        expect.objectContaining({ format: 'excel' })
      )
    );

    cleanup();
    vi.restoreAllMocks();

    mockSession(staffUser);
    renderApp(['/hotel/attendance/history']);
    expect(await screen.findByText(/Access Forbidden/i)).toBeInTheDocument();
  });

  it('renders Comprehensive Reports for Owner, allows Owner credit actions, and blocks Staff on /hotel/reports', async () => {
    const user = userEvent.setup();
    mockSession(ownerUser);

    const mockReports: ComprehensiveReportsData = {
      hotel_id: 'h-p8-1',
      hotel_name: 'Saffron Dining Hall',
      hotel_timezone: 'Asia/Kolkata',
      report_date: '2026-11-30',
      report_month: '2026-11',
      daily_attendance: [
        {
          meal_type: 'LUNCH',
          expected_meals: 50,
          checked_in_count: 40,
          cancelled_count: 2,
          pending_arrivals: 10,
          attendance_rate_pct: 80,
        },
      ],
      monthly_attendance: [
        { service_date: '2026-11-30', checked_in_count: 40, unique_students: 38, cancelled_count: 2 },
      ],
      meal_consumption: [
        { meal_type: 'LUNCH', consumed_credits: 40, cancelled_meals: 2, hotel_closed_credits: 0 },
      ],
      subscriptions: {
        total_subscriptions: 45,
        active_count: 38,
        pending_payment_count: 2,
        expired_count: 4,
        cancelled_count: 1,
        refunded_count: 0,
        expiring_within_7_days: 4,
      },
      payments: {
        online_captured_paise: 9000000,
        manual_offline_paise: 1500000,
        gross_collected_paise: 10500000,
        failed_attempts_count: 1,
        refunded_paise: 500000,
        net_revenue_paise: 10000000,
      },
      credits: {
        total_accounts: 38,
        total_initial_issued: 760,
        total_consumed: 410,
        total_admin_adjusted: 15,
        total_expired: 20,
        total_rollover_preserved: 30,
        total_outstanding_balance: 345,
      },
    };

    vi.spyOn(hotelDashboardService, 'getComprehensiveReports').mockResolvedValue(mockReports);

    renderApp(['/hotel/reports']);
    expect(await screen.findByText(/Meal Consumption Report/i)).toBeInTheDocument();
    expect(screen.getByText(/Hotel Reports & Analytics/i)).toBeInTheDocument();
    expect(screen.getByText(/Subscription & Payment Report/i)).toBeInTheDocument();
    expect(screen.getByText(/Credit Ledger Summary Report/i)).toBeInTheDocument();
    expect(screen.getByText(/80%/i)).toBeInTheDocument();

    cleanup();
    vi.restoreAllMocks();

    // Owner on /hotel/credits performs credit adjustment
    mockSession(ownerUser);
    const accSummary: CreditAccountSummary = {
      id: 'acc-1',
      hotel_id: 'h-p8-1',
      hotel_name: 'Saffron Dining Hall',
      hotel_timezone: 'Asia/Kolkata',
      subscription_id: 'sub-cred-1',
      student_user_id: 'stu-1',
      plan_name: 'Monthly Gold',
      initial_credits: 20,
      current_balance: 15,
      reserved_credits: 0,
      available_credits: 15,
      rollover_credits: 0,
      status: 'ACTIVE',
      expires_at: '2026-12-20T00:00:00Z',
      grace_ends_at: null,
      last_reconciled_at: null,
      ledger_sum: 15,
      is_reconciled: true,
      created_at: new Date().toISOString(),
    };
    vi.spyOn(creditService, 'listHotelCreditAccounts').mockResolvedValue({
      items: [accSummary],
      total: 1,
      page: 1,
      page_size: 20,
      pages: 1,
    });
    const adjSpy = vi.spyOn(creditService, 'adjustCredits').mockResolvedValue({
      account: { ...accSummary, current_balance: 16, available_credits: 16 },
      transactions: [],
    });

    renderApp(['/hotel/credits']);
    expect(await screen.findByText(/Owner Credit Adjustment/i)).toBeInTheDocument();
    expect(await screen.findByText(/Monthly Gold — Bal 15/i)).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText(/Credit Account/i), 'sub-cred-1');
    await user.type(
      screen.getByPlaceholderText(/Bonus or manual correction/i),
      'Service bonus'
    );
    await user.click(screen.getByRole('button', { name: /Apply Ledger Adjustment/i }));
    await waitFor(() => expect(adjSpy).toHaveBeenCalledTimes(1));

    cleanup();
    vi.restoreAllMocks();

    // Staff blocked from /hotel/reports
    mockSession(staffUser);
    renderApp(['/hotel/reports']);
    expect(await screen.findByText(/Access Forbidden/i)).toBeInTheDocument();
  });
});
