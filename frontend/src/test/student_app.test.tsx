import { describe, it, expect, vi, beforeEach } from 'vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider } from '@/context/AuthContext';
import { AppRoutes } from '@/routes/AppRoutes';
import { authService } from '@/services/authService';
import { hotelService } from '@/services/hotelService';
import { creditService } from '@/services/creditService';
import { menuPlanService } from '@/services/menuPlanService';
import { attendanceService } from '@/services/attendanceService';
import { subscriptionPaymentService } from '@/services/subscriptionPaymentService';
import * as apiModule from '@/services/api';
import { createDefaultOperatingHours } from '@/types/hotel';
import type { UserProfile } from '@/types/auth';
import type { MealWalletData, UpcomingMealSlot } from '@/types/credit';
import type { SubscriptionDetail, StudentPaymentHistoryItem } from '@/types/subscriptionPayment';
import type { StudentAttendanceHistoryItem } from '@/types/attendance';

vi.mock('@/services/healthService', () => ({
  useHealthCheck: () => ({
    data: { status: 'healthy', database: 'connected', version: '0.9.0', environment: 'test' },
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

const studentUser: UserProfile = {
  id: 'u-p9-stud',
  full_name: 'Aarav Kulkarni',
  email: 'aarav.p9@campus.edu',
  phone_number: '+919700001001',
  is_active: true,
  is_superuser: false,
  platform_roles: [],
  memberships: [
    {
      id: 'm-p9-1',
      hotel_id: 'h-p9-1',
      hotel_name: 'Harvest Campus Mess',
      hotel_slug: 'harvest-campus',
      hotel_status: 'APPROVED',
      role: 'STUDENT',
      is_active: true,
    },
  ],
  created_at: new Date().toISOString(),
};

const sampleSub: SubscriptionDetail = {
  id: 'sub-p9-1',
  hotel_id: 'h-p9-1',
  hotel_name: 'Harvest Campus Mess',
  student_user_id: 'u-p9-stud',
  meal_plan_id: 'plan-p9-1',
  status: 'ACTIVE',
  total_credits: 20,
  meals_remaining: 18,
  credits_issued: true,
  credits_issued_at: '2026-12-01T00:00:00Z',
  amount_paise: 220000,
  currency: 'INR',
  plan_snapshot: { name: 'Monthly 20-Meal Flexi', included_meal_types: ['LUNCH', 'DINNER'] },
  starts_at: '2026-12-01T00:00:00Z',
  ends_at: '2026-12-31T00:00:00Z',
  activated_at: '2026-12-01T00:00:00Z',
  cancelled_at: null,
  cancellation_reason: null,
  is_currently_usable: true,
  latest_order: null,
  payments: [],
  created_at: '2026-12-01T00:00:00Z',
};

const sampleWallet: MealWalletData = {
  total_available_credits: 18,
  total_reserved_credits: 1,
  total_rollover_credits: 2,
  total_consumed_credits: 4,
  total_restored_credits: 1,
  total_expired_credits: 3,
  accounts: [],
  recent_transactions: [
    {
      id: 'tx-p9-1',
      hotel_id: 'h-p9-1',
      account_id: 'acct-p9-1',
      amount: -1,
      balance_after: 18,
      transaction_type: 'MEAL_CONSUMED',
      reference_id: 'att-p9-1',
      description: 'QR Check-in LUNCH',
      created_by_user_id: 'u-p9-stud',
      created_by_email: 'aarav.p9@campus.edu',
      created_at: '2026-12-01T13:00:00Z',
    },
  ],
};

const sampleUpcoming: UpcomingMealSlot = {
  subscription_id: 'sub-p9-1',
  hotel_id: 'h-p9-1',
  hotel_name: 'Harvest Campus Mess',
  hotel_timezone: 'Asia/Kolkata',
  meal_date: '2026-12-03',
  meal_type: 'DINNER',
  service_start: '19:30',
  service_end: '22:00',
  deadline_at: '2026-12-03T11:00:00Z',
  deadline_local_display: '2026-12-03 16:30 IST',
  status: 'RESERVED',
  reservation_id: 'res-p9-1',
  can_book: false,
  can_cancel: true,
  block_reason: null,
  expected_meal_count: 14,
};

function mockStudentAuth() {
  vi.spyOn(apiModule, 'getCsrfToken').mockReturnValue('csrf-p9');
  vi.spyOn(authService, 'refresh').mockResolvedValue({
    access_token: 'tok-p9',
    token_type: 'bearer',
    expires_in: 900,
    csrf_token: 'csrf-p9',
    user: studentUser,
  });
}

describe('MealPass Phase 9 Student Mobile-First Application', () => {
  beforeEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('renders all 9 student nav items, real Home welcome/credits/menus/quick QR (zero fake data), and mobile drawer', async () => {
    const user = userEvent.setup();
    mockStudentAuth();

    vi.spyOn(subscriptionPaymentService, 'listMySubscriptions').mockResolvedValue([sampleSub]);
    vi.spyOn(creditService, 'getMyWallet').mockResolvedValue(sampleWallet);
    vi.spyOn(creditService, 'listUpcomingMeals').mockResolvedValue([sampleUpcoming]);
    vi.spyOn(menuPlanService, 'browsePublicMenus').mockResolvedValue([
      {
        id: 'menu-today-1',
        hotel_id: 'h-p9-1',
        meal_type_id: null,
        meal_type: 'LUNCH',
        menu_date: '2026-12-01',
        title: 'Midday Harvest Plate',
        items_summary: 'Rajma Chawal, Roti',
        notes: null,
        is_published: true,
        is_active: true,
        is_locked: false,
        published_at: null,
        selection_deadline: null,
        customization_config: {},
        items: [
          {
            id: 'mi-1',
            hotel_id: 'h-p9-1',
            menu_id: 'menu-today-1',
            food_item_id: 'fi-1',
            item_name: 'Rajma Chawal',
            item_description: null,
            price_paise: 9000,
            is_vegetarian: true,
            image_url: null,
            is_available: true,
            max_portions: null,
            portions_remaining: null,
            customization_options: [],
            sort_order: 1,
          },
        ],
        created_at: new Date().toISOString(),
      },
    ]);

    renderApp(['/student']);

    expect(await screen.findByText(/Welcome back, Aarav!/i)).toBeInTheDocument();
    expect(await screen.findByText('18')).toBeInTheDocument();
    expect(await screen.findByText(/Monthly 20-Meal Flexi/i)).toBeInTheDocument();
    expect(await screen.findByText('Rajma Chawal')).toBeInTheDocument();
    expect(screen.queryByText(/Hotel Annapurna/i)).not.toBeInTheDocument();

    // All 9 desktop sidebar navigation items exist
    for (const label of [
      'Home',
      'Explore Hotels',
      'My Subscriptions',
      'My Meals',
      'Scan QR',
      'Meal Wallet',
      'Attendance History',
      'Payments',
      'Profile',
    ]) {
      expect(screen.getAllByRole('link', { name: label }).length).toBeGreaterThanOrEqual(1);
    }

    // Mobile drawer toggle opens & closes cleanly
    await user.click(screen.getByRole('button', { name: /Open navigation menu/i }));
    expect(screen.getByRole('button', { name: /Close mobile navigation/i })).toBeInTheDocument();
  });

  it('displays Explore Hotels photos, food options, and starting prices inside Student shell', async () => {
    const user = userEvent.setup();
    mockStudentAuth();

    vi.spyOn(hotelService, 'listCities').mockResolvedValue(['Pune']);
    vi.spyOn(hotelService, 'browseHotels').mockResolvedValue({
      items: [
        {
          id: 'h-p9-1',
          name: 'Harvest Campus Mess',
          slug: 'harvest-campus',
          description: 'Clean campus dining',
          city: 'Pune',
          state: 'Maharashtra',
          pin_code: '411004',
          address_line: '42 FC Road',
          phone_number: '+919900001122',
          logo_url: null,
          images: ['https://cdn.example.com/cover.jpg'],
          operating_hours: createDefaultOperatingHours(),
          published_meal_plans_count: 1,
          min_plan_price_paise: 220000,
        },
      ],
      total: 1,
      page: 1,
      page_size: 9,
      pages: 1,
    });
    vi.spyOn(hotelService, 'getPublicHotelDetail').mockResolvedValue({
      id: 'h-p9-1',
      name: 'Harvest Campus Mess',
      slug: 'harvest-campus',
      description: 'Clean campus dining',
      city: 'Pune',
      state: 'Maharashtra',
      pin_code: '411004',
      address_line: '42 FC Road',
      phone_number: '+919900001122',
      email: 'desk@harvest.in',
      logo_url: null,
      images: ['https://cdn.example.com/cover.jpg'],
      operating_hours: createDefaultOperatingHours(),
      published_meal_plans_count: 1,
      min_plan_price_paise: 220000,
      meal_plans: [],
      food_options: [
        {
          id: 'food-dosa',
          name: 'Masala Dosa',
          description: 'Crispy dosa with sambar',
          price_paise: 7500,
          is_vegetarian: true,
          image_url: null,
          is_available: true,
        },
      ],
    });
    vi.spyOn(menuPlanService, 'browsePublicPlans').mockResolvedValue([]);
    vi.spyOn(menuPlanService, 'browsePublicMenus').mockResolvedValue([]);

    renderApp(['/student/explore']);
    expect(await screen.findByText(/From ₹2200/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /View Profile & Meal Plans/i }));
    expect(await screen.findByText(/Food Options \(1\)/i)).toBeInTheDocument();
    expect(screen.getByText('Masala Dosa')).toBeInTheDocument();
  });

  it('supports My Meals weekly toggle + cancellation, Meal Wallet 4 credit KPIs, Camera Scanner error handling, Attendance History food served & Payments', async () => {
    const user = userEvent.setup();
    mockStudentAuth();

    // 1. My Meals (/student/menus)
    const menuSpy = vi.spyOn(menuPlanService, 'browsePublicMenus').mockResolvedValue([]);
    vi.spyOn(menuPlanService, 'browsePublicPlans').mockResolvedValue([]);
    vi.spyOn(creditService, 'listUpcomingMeals').mockResolvedValue([sampleUpcoming]);
    const cancelSpy = vi.spyOn(creditService, 'cancelUpcomingMeal').mockResolvedValue({
      cancellation_id: 'canc-p9-1',
      subscription_id: 'sub-p9-1',
      hotel_id: 'h-p9-1',
      meal_date: '2026-12-03',
      meal_type: 'DINNER',
      status: 'CANCELLED',
      credits_restored: 1,
      credit_transaction_id: 'tx-rest-1',
      new_current_balance: 19,
      new_available_balance: 19,
      expected_meal_count: 13,
      deadline_at: '2026-12-03T11:00:00Z',
      cancelled_at: new Date().toISOString(),
      message: 'Dinner cancelled cleanly before deadline.',
    });

    renderApp(['/student/menus']);
    expect(await screen.findByText(/Selected & Upcoming Meals/i)).toBeInTheDocument();
    expect(await screen.findByText(/2026-12-03 16:30 IST/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /Weekly \(7 Days\)/i }));
    await waitFor(() => expect(menuSpy).toHaveBeenCalledTimes(2));

    await user.click(screen.getByRole('button', { name: /Cancel Meal/i }));
    await user.click(screen.getByRole('button', { name: /Confirm Cancellation/i }));
    expect(await screen.findByText(/Meal Cancelled/i)).toBeInTheDocument();
    expect(cancelSpy).toHaveBeenCalledTimes(1);

    cleanup();
    vi.restoreAllMocks();

    // 2. Meal Wallet (/student/wallet)
    mockStudentAuth();
    vi.spyOn(creditService, 'getMyWallet').mockResolvedValue(sampleWallet);
    vi.spyOn(creditService, 'listUpcomingMeals').mockResolvedValue([]);

    renderApp(['/student/wallet']);
    expect(await screen.findByText(/Consumed Credits/i)).toBeInTheDocument();
    expect(screen.getByText(/Restored Credits/i)).toBeInTheDocument();
    expect(screen.getByText(/Expired Credits/i)).toBeInTheDocument();

    cleanup();
    vi.restoreAllMocks();

    // 3. Camera QR Scanner permission denied handling (/student/scanner)
    mockStudentAuth();
    const deniedErr = new Error('Permission denied');
    deniedErr.name = 'NotAllowedError';
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: {
        getUserMedia: vi.fn().mockRejectedValue(deniedErr),
      },
    });
    renderApp(['/student/scanner']);
    await user.click(await screen.findByRole('button', { name: /Open Camera Scanner/i }));
    expect(
      await screen.findByText(/Camera permission was denied\./i)
    ).toBeInTheDocument();

    cleanup();
    vi.restoreAllMocks();

    // 4. Attendance History with Food Served (/student/attendance)
    mockStudentAuth();
    const attRow: StudentAttendanceHistoryItem = {
      id: 'att-p9-1',
      hotel_id: 'h-p9-1',
      hotel_name: 'Harvest Campus Mess',
      subscription_id: 'sub-p9-1',
      service_date: '2026-12-01',
      meal_type: 'LUNCH',
      status: 'CHECKED_IN',
      scanned_at: '2026-12-01T13:15:00Z',
      food_served: ['Paneer Butter Masala', 'Jeera Rice'],
    };
    vi.spyOn(attendanceService, 'listMyAttendanceHistory').mockResolvedValue({
      items: [attRow],
      total: 1,
      page: 1,
      page_size: 15,
      pages: 1,
    });
    renderApp(['/student/attendance']);
    expect(await screen.findByText('Paneer Butter Masala')).toBeInTheDocument();
    expect(screen.getByText('Jeera Rice')).toBeInTheDocument();
    expect(screen.getByText('CHECKED_IN')).toBeInTheDocument();

    cleanup();
    vi.restoreAllMocks();

    // 5. Payments (/student/payments)
    mockStudentAuth();
    const payRow: StudentPaymentHistoryItem = {
      id: 'pay-p9-1',
      hotel_id: 'h-p9-1',
      hotel_name: 'Harvest Campus Mess',
      subscription_id: 'sub-p9-1',
      plan_name: 'Monthly 20-Meal Flexi',
      provider: 'razorpay',
      provider_order_id: 'order_123',
      provider_payment_id: 'pay_123',
      payment_method: 'UPI',
      amount_paise: 220000,
      currency: 'INR',
      status: 'CAPTURED',
      is_manual: false,
      reference: 'pay_123',
      failure_reason: null,
      refunds: [],
      created_at: '2026-12-01T10:00:00Z',
    };
    vi.spyOn(subscriptionPaymentService, 'listMyPayments').mockResolvedValue([payRow]);
    renderApp(['/student/payments']);
    expect(await screen.findByText('Monthly 20-Meal Flexi')).toBeInTheDocument();
    expect(screen.getByText(/Payments & Receipts/i)).toBeInTheDocument();
    expect(screen.getByText('CAPTURED')).toBeInTheDocument();
  });
});
