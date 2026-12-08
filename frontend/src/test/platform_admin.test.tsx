import { describe, it, expect, vi, beforeEach } from 'vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider } from '@/context/AuthContext';
import { AppRoutes } from '@/routes/AppRoutes';
import { authService } from '@/services/authService';
import { hotelService } from '@/services/hotelService';
import { notificationService } from '@/services/notificationService';
import { platformAdminService } from '@/services/platformAdminService';
import * as apiModule from '@/services/api';
import type { UserProfile } from '@/types/auth';

vi.mock('@/services/healthService', () => ({
  useHealthCheck: () => ({
    data: { status: 'healthy', database: 'connected', version: '0.11.0', environment: 'test' },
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

const superAdminProfile: UserProfile = {
  id: 'u-p11-admin',
  full_name: 'Platform Root Admin',
  email: 'admin@mealpass.com',
  phone_number: '+919900001111',
  is_active: true,
  is_superuser: true,
  platform_roles: ['SUPER_ADMIN'],
  memberships: [],
  created_at: new Date().toISOString(),
};

const studentProfile: UserProfile = {
  ...superAdminProfile,
  id: 'u-p11-student',
  full_name: 'Student Blocked',
  email: 'student.blocked@campus.edu',
  is_superuser: false,
  platform_roles: [],
  memberships: [
    {
      id: 'm-p11-1',
      hotel_id: 'h-p11-1',
      hotel_name: 'Emerald Dining',
      hotel_slug: 'emerald-dining',
      hotel_status: 'APPROVED',
      role: 'STUDENT',
      is_active: true,
    },
  ],
};

function mockAuth(profile: UserProfile) {
  vi.spyOn(apiModule, 'getCsrfToken').mockReturnValue('csrf-p11');
  vi.spyOn(authService, 'refresh').mockResolvedValue({
    access_token: 'tok-p11',
    token_type: 'bearer',
    expires_in: 900,
    csrf_token: 'csrf-p11',
    user: profile,
  });
}

describe('MealPass Phase 11 — Global Super Admin Platform Governance UI', () => {
  beforeEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('blocks non-SUPER_ADMIN users from accessing /admin with Access Forbidden', async () => {
    mockAuth(studentProfile);
    renderApp(['/admin']);

    await waitFor(
      () => {
        expect(screen.getByText(/Access Forbidden/i)).toBeInTheDocument();
      },
      { timeout: 5000 }
    );
  });

  it('renders platform overview, hotel lifecycle/profile, 5 SaaS billing tiers, monitoring, user suspension, and audited adjustments', async () => {
    mockAuth(superAdminProfile);

    vi.spyOn(hotelService, 'getAdminOverview').mockResolvedValue({
      total_users: 245,
      total_hotels: 14,
      pending_hotels: 2,
      approved_hotels: 10,
      total_memberships: 220,
      rejected_hotels: 1,
      suspended_hotels: 1,
      active_subscriptions: 142,
      active_hotel_platform_subscriptions: 9,
      platform_revenue_paise: 1245000,
      student_food_gmv_paise: 8500000,
      hotel_growth_pct: 25.0,
      user_growth_pct: 18.5,
      monthly_growth: [
        { month: '2026-07', new_hotels: 1, new_users: 20, platform_revenue_paise: 99900 },
        { month: '2026-08', new_hotels: 2, new_users: 45, platform_revenue_paise: 249900 },
      ],
    });

    const hotelPrimary = {
      id: 'h-approved-1',
      name: 'Sapphire Dining',
      slug: 'sapphire-dining',
      description: 'Campus dining partner',
      owner_user_id: 'u-owner-1',
      owner_name: 'Vikram Patel',
      owner_email: 'vikram@sapphire.in',
      owner_phone: '+919900001122',
      phone_number: '+919900001122',
      email: 'contact@sapphire.in',
      address_line: '12 Campus Ave',
      city: 'Pune',
      state: 'MH',
      pin_code: '411001',
      logo_url: null,
      images: [],
      operating_hours: {},
      status: 'APPROVED' as const,
      rejection_reason: null,
      approved_at: new Date().toISOString(),
      is_active: true,
      is_publicly_bookable: true,
      created_at: new Date().toISOString(),
    };

    const hotelSuspended = {
      ...hotelPrimary,
      id: 'h-susp-2',
      name: 'Aurora Mess',
      slug: 'aurora-mess',
      description: 'Suspended partner',
      city: 'Bengaluru',
      state: 'KA',
      status: 'SUSPENDED' as const,
      rejection_reason: 'Hygiene audit pending',
      is_active: false,
      is_publicly_bookable: false,
      owner_name: 'Kiran',
      owner_email: 'kiran@aurora.in',
    };

    vi.spyOn(hotelService, 'listAdminHotels').mockResolvedValue({
      items: [hotelPrimary, hotelSuspended],
      total: 2,
      page: 1,
      page_size: 10,
      pages: 1,
    });

    const reactivateSpy = vi
      .spyOn(platformAdminService, 'reactivateHotel')
      .mockResolvedValue(hotelPrimary);

    vi.spyOn(platformAdminService, 'getHotelProfile').mockResolvedValue({
      hotel: hotelPrimary,
      staff_count: 6,
      student_count: 110,
      published_meal_plans_count: 4,
      active_student_subscriptions_count: 85,
      has_active_permanent_qr: true,
      platform_subscription: {
        id: 'psub-1',
        hotel_id: 'h-approved-1',
        hotel_name: 'Sapphire Dining',
        platform_plan_id: 'plan-growth',
        plan_code: 'GROWTH',
        plan_name: 'Growth',
        billing_cycle: 'MONTHLY',
        status: 'ACTIVE',
        amount_paise: 249900,
        starts_at: new Date().toISOString(),
        ends_at: new Date().toISOString(),
        auto_renew: true,
        notes: null,
        created_at: new Date().toISOString(),
      },
      recent_audit_logs: [],
    });

    vi.spyOn(platformAdminService, 'listPlatformPlans').mockResolvedValue([
      {
        id: 'plan-free',
        code: 'FREE',
        name: 'Free',
        description: 'Starter',
        monthly_price_paise: 0,
        annual_price_paise: 0,
        max_students: 50,
        max_staff: 2,
        max_meal_plans: 2,
        features: ['Permanent QR'],
        is_active: true,
        sort_order: 1,
        created_at: new Date().toISOString(),
      },
      {
        id: 'plan-basic',
        code: 'BASIC',
        name: 'Basic',
        description: 'Small canteens',
        monthly_price_paise: 99900,
        annual_price_paise: 999000,
        max_students: 200,
        max_staff: 5,
        max_meal_plans: 5,
        features: ['Analytics'],
        is_active: true,
        sort_order: 2,
        created_at: new Date().toISOString(),
      },
      {
        id: 'plan-growth',
        code: 'GROWTH',
        name: 'Growth',
        description: 'Growing halls',
        monthly_price_paise: 249900,
        annual_price_paise: 2499000,
        max_students: 600,
        max_staff: 15,
        max_meal_plans: 15,
        features: ['Automated jobs'],
        is_active: true,
        sort_order: 3,
        created_at: new Date().toISOString(),
      },
      {
        id: 'plan-business',
        code: 'BUSINESS',
        name: 'Business',
        description: 'High volume',
        monthly_price_paise: 499900,
        annual_price_paise: 4999000,
        max_students: 2000,
        max_staff: 40,
        max_meal_plans: 40,
        features: ['Custom menu types'],
        is_active: true,
        sort_order: 4,
        created_at: new Date().toISOString(),
      },
      {
        id: 'plan-enterprise',
        code: 'ENTERPRISE',
        name: 'Enterprise',
        description: 'University scale',
        monthly_price_paise: 999900,
        annual_price_paise: 9999000,
        max_students: 10000,
        max_staff: 150,
        max_meal_plans: 100,
        features: ['SLA support'],
        is_active: true,
        sort_order: 5,
        created_at: new Date().toISOString(),
      },
    ]);

    vi.spyOn(platformAdminService, 'listHotelSubscriptions').mockResolvedValue([]);
    vi.spyOn(platformAdminService, 'listUsers').mockResolvedValue([studentProfile]);
    const suspendUserSpy = vi
      .spyOn(platformAdminService, 'updateUserStatus')
      .mockResolvedValue({ ...studentProfile, is_active: false });
    const auditedCreditSpy = vi
      .spyOn(platformAdminService, 'auditedCreditAdjustment')
      .mockResolvedValue({
        subscription_id: 'sub-111',
        account_id: 'acc-111',
        amount: 2,
        new_balance: 22,
        reason: 'Service compensation',
      });

    vi.spyOn(platformAdminService, 'getMonitoring').mockResolvedValue({
      platform_activity: [],
      hotel_onboarding_activity: [],
      security_events: [
        {
          event_id: 'sec-1',
          category: 'auth.login_failed',
          user_email: 'student.blocked@campus.edu',
          summary: 'invalid_password',
          ip_address: null,
          created_at: new Date().toISOString(),
        },
      ],
      failed_payment_events: [
        {
          source: 'STUDENT_PAYMENT',
          payment_id: 'pay-f1',
          hotel_id: 'h-approved-1',
          hotel_name: 'Sapphire Dining',
          amount_paise: 150000,
          reference: 'pay_fail_01',
          failure_reason: 'Card declined',
          created_at: new Date().toISOString(),
        },
      ],
      suspended_accounts: [
        {
          account_type: 'HOTEL',
          id: 'h-susp-2',
          name: 'Aurora Mess',
          email: null,
          status_label: 'SUSPENDED',
          reason: 'Hygiene audit pending',
          updated_at: new Date().toISOString(),
        },
      ],
      system_health: {
        api_status: 'ok',
        version: '0.11.0',
        database_connected: true,
        redis_connected: true,
        failed_jobs_count: 0,
      },
    });
    vi.spyOn(notificationService, 'listJobRuns').mockResolvedValue([]);

    renderApp(['/admin']);
    const user = userEvent.setup();

    await waitFor(
      () => {
        expect(screen.getByText(/Super Admin Governance Console/i)).toBeInTheDocument();
        expect(screen.getByText(/Platform Revenue \(Hotel SaaS\)/i)).toBeInTheDocument();
        expect(screen.getByText('+18.5% users')).toBeInTheDocument();
      },
      { timeout: 5000 }
    );

    // All 5 Platform SaaS plans are shown
    expect(screen.getByText('Free')).toBeInTheDocument();
    expect(screen.getByText('Basic')).toBeInTheDocument();
    expect(screen.getByText('Growth')).toBeInTheDocument();
    expect(screen.getByText('Business')).toBeInTheDocument();
    expect(screen.getByText('Enterprise')).toBeInTheDocument();

    // Monitoring sections rendered
    expect(screen.getByText(/invalid_password/i)).toBeInTheDocument();
    expect(screen.getByText(/Card declined/i)).toBeInTheDocument();
    expect(screen.getByText(/Hygiene audit pending/i)).toBeInTheDocument();

    // Inspect hotel profile & reactivate suspended hotel
    const profileButtons = screen.getAllByRole('button', { name: /View Profile/i });
    await user.click(profileButtons[0]);
    await waitFor(() => {
      expect(screen.getByText(/Hotel Profile: Sapphire Dining/i)).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: /^Reactivate$/i }));
    await waitFor(() => {
      expect(reactivateSpy).toHaveBeenCalledWith('h-susp-2', expect.any(String));
    });

    // Suspend user
    await user.click(screen.getByRole('button', { name: /Suspend User/i }));
    await waitFor(() => {
      expect(suspendUserSpy).toHaveBeenCalledWith('u-p11-student', {
        is_active: false,
        reason: expect.any(String),
      });
    });

    // Execute Audited Credit Adjustment
    await user.type(screen.getByPlaceholderText('Hotel UUID'), 'h-approved-1');
    await user.type(screen.getByPlaceholderText('Subscription UUID'), 'sub-111');
    await user.type(screen.getByPlaceholderText('Min 5 characters reason...'), 'Service compensation');
    await user.click(screen.getByRole('button', { name: /Submit Audited Credit Adjustment/i }));

    await waitFor(() => {
      expect(auditedCreditSpy).toHaveBeenCalledWith('h-approved-1', {
        subscription_id: 'sub-111',
        amount: 1,
        reason: 'Service compensation',
      });
      expect(screen.getByText(/Recorded immutable ADMIN_ADJUSTMENT/i)).toBeInTheDocument();
    });
  }, 20000);
});
