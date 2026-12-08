import { describe, it, expect, vi, beforeEach } from 'vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider } from '@/context/AuthContext';
import { AppRoutes } from '@/routes/AppRoutes';
import { authService } from '@/services/authService';
import { hotelService } from '@/services/hotelService';
import { menuPlanService } from '@/services/menuPlanService';
import { subscriptionPaymentService } from '@/services/subscriptionPaymentService';
import * as apiModule from '@/services/api';
import { createDefaultOperatingHours } from '@/types/hotel';
import type { UserProfile } from '@/types/auth';
import type { MealPlanV4 } from '@/types/menuPlan';
import type {
  CheckoutOrderResponse,
  PaymentLedgerItem,
  SubscriptionDetail,
} from '@/types/subscriptionPayment';

vi.mock('@/services/healthService', () => ({
  useHealthCheck: () => ({
    data: { status: 'healthy', database: 'connected', version: '0.5.0', environment: 'test' },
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
  id: 'u-owner',
  full_name: 'Owner Chef',
  email: 'owner@campusfeast.in',
  phone_number: '+919800000001',
  is_active: true,
  is_superuser: false,
  platform_roles: [],
  memberships: [
    {
      id: 'm-owner',
      hotel_id: 'h-1',
      hotel_name: 'Campus Feast Mess',
      hotel_slug: 'campus-feast',
      hotel_status: 'APPROVED',
      role: 'HOTEL_OWNER',
      is_active: true,
    },
  ],
  created_at: new Date().toISOString(),
};

const staffUser: UserProfile = {
  ...ownerUser,
  id: 'u-staff',
  full_name: 'Counter Staff',
  email: 'staff@campusfeast.in',
  memberships: [
    {
      ...ownerUser.memberships[0],
      id: 'm-staff',
      role: 'HOTEL_STAFF',
    },
  ],
};

const studentUser: UserProfile = {
  ...ownerUser,
  id: 'u-student',
  full_name: 'Student Diner',
  email: 'student@campus.edu',
  memberships: [
    {
      ...ownerUser.memberships[0],
      id: 'm-student',
      role: 'STUDENT',
    },
  ],
};

function mockAuthenticatedUser(user: UserProfile, token = 'acc-test') {
  vi.spyOn(apiModule, 'getCsrfToken').mockReturnValue('csrf-test');
  vi.spyOn(authService, 'refresh').mockResolvedValue({
    access_token: token,
    token_type: 'bearer',
    expires_in: 900,
    csrf_token: 'csrf-test',
    user,
  });
}

const samplePlan: MealPlanV4 = {
  id: 'plan-1',
  hotel_id: 'h-1',
  name: 'Monthly Mess Pass',
  description: 'Daily Lunch and Dinner with flexible daily menu choice',
  price_paise: 300000,
  duration_days: 30,
  meals_per_day: 2,
  plan_type: 'MONTHLY',
  billing_model: 'CALENDAR_BASED',
  included_meal_types: ['LUNCH', 'DINNER'],
  included_credits: 60,
  eligible_days: ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'],
  credit_expiry_policy: 'EXPIRE_ON_END',
  credit_grace_days: 0,
  rollover_policy: 'NO_ROLLOVER',
  max_rollover_credits: 0,
  cancellation_deadline_hours: 3,
  meal_selection_policy: 'DAILY_SELECTION',
  is_published: true,
  is_active: true,
  created_at: new Date().toISOString(),
};

const pendingSubscription: SubscriptionDetail = {
  id: 'sub-1',
  hotel_id: 'h-1',
  hotel_name: 'Campus Feast Mess',
  student_user_id: 'u-student',
  meal_plan_id: 'plan-1',
  status: 'PENDING_PAYMENT',
  total_credits: 60,
  meals_remaining: 0,
  credits_issued: false,
  credits_issued_at: null,
  amount_paise: 300000,
  currency: 'INR',
  plan_snapshot: {
    name: 'Monthly Mess Pass',
    included_meal_types: ['LUNCH', 'DINNER'],
  },
  starts_at: '2026-12-01T00:00:00Z',
  ends_at: '2026-12-30T23:59:59Z',
  activated_at: null,
  cancelled_at: null,
  cancellation_reason: null,
  is_currently_usable: false,
  latest_order: {
    id: 'ord-1',
    hotel_id: 'h-1',
    subscription_id: 'sub-1',
    student_user_id: 'u-student',
    provider: 'razorpay',
    provider_order_id: 'order_rzp_test_001',
    amount_paise: 300000,
    currency: 'INR',
    status: 'CREATED',
    receipt: 'rcpt_test_001',
    created_at: new Date().toISOString(),
  },
  payments: [
    {
      id: 'pay-fail-1',
      hotel_id: 'h-1',
      subscription_id: 'sub-1',
      payment_order_id: 'ord-1',
      student_user_id: 'u-student',
      student_email: 'student@campus.edu',
      provider: 'razorpay',
      provider_order_id: 'order_rzp_test_001',
      provider_payment_id: 'pay_fail_001',
      amount_paise: 300000,
      currency: 'INR',
      status: 'FAILED',
      payment_method: 'CARD',
      is_manual: false,
      recorded_by_user_id: null,
      recorded_by_email: null,
      reference: 'pay_fail_001',
      failure_reason: 'Simulated test failure',
      created_at: new Date().toISOString(),
    },
  ],
  created_at: new Date().toISOString(),
};

const activeSubscription: SubscriptionDetail = {
  ...pendingSubscription,
  status: 'ACTIVE',
  meals_remaining: 60,
  credits_issued: true,
  credits_issued_at: new Date().toISOString(),
  activated_at: new Date().toISOString(),
  is_currently_usable: true,
  payments: [
    {
      ...pendingSubscription.payments[0],
      id: 'pay-ok-1',
      status: 'PAID',
      provider_payment_id: 'pay_ok_001',
      reference: 'pay_ok_001',
      failure_reason: null,
    },
  ],
};

describe('Phase 5 Subscriptions and Payments Frontend', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('completes checkout order creation, verifies signature server-side, and shows confirmation', async () => {
    mockAuthenticatedUser(studentUser, 'student-token');
    vi.spyOn(hotelService, 'browseHotels').mockResolvedValue({
      items: [
        {
          id: 'h-1',
          name: 'Campus Feast Mess',
          slug: 'campus-feast',
          description: 'Clean campus dining',
          city: 'Pune',
          state: 'MH',
          pin_code: '411001',
          address_line: 'FC Road',
          phone_number: '+919800000000',
          logo_url: null,
          images: [],
          operating_hours: createDefaultOperatingHours(),
          published_meal_plans_count: 1,
        },
      ],
      total: 1,
      page: 1,
      page_size: 50,
      pages: 1,
    });
    vi.spyOn(menuPlanService, 'browsePublicPlans').mockResolvedValue([samplePlan]);

    const orderResp: CheckoutOrderResponse = {
      subscription: pendingSubscription,
      payment_order: pendingSubscription.latest_order!,
      razorpay_key_id: 'rzp_test_mealpass_dev_001',
      razorpay_mode: 'sandbox_local',
    };
    const createOrderSpy = vi
      .spyOn(subscriptionPaymentService, 'createSubscriptionOrder')
      .mockResolvedValue(orderResp);
    const verifySpy = vi
      .spyOn(subscriptionPaymentService, 'verifyCheckoutPayment')
      .mockResolvedValue(activeSubscription);
    vi.spyOn(subscriptionPaymentService, 'getSubscriptionDetail').mockResolvedValue(
      activeSubscription
    );

    const user = userEvent.setup();
    renderApp(['/checkout?hotelId=h-1&planId=plan-1']);

    await waitFor(() => {
      expect(screen.getByText(/EXPIRE_ON_END/i)).toBeInTheDocument();
      expect(screen.getByText(/NO_ROLLOVER/i)).toBeInTheDocument();
    });

    await user.click(screen.getByRole('checkbox'));
    await user.click(screen.getByRole('button', { name: /Confirm & Create Subscription Order/i }));

    await waitFor(() => {
      expect(createOrderSpy).toHaveBeenCalledTimes(1);
      expect(screen.getByText(/Order Created — Complete Razorpay Verification/i)).toBeInTheDocument();
    });

    await user.type(screen.getByLabelText(/Razorpay Payment ID/i), 'pay_test_valid_001');
    await user.type(screen.getByLabelText(/Razorpay HMAC Signature/i), 'a'.repeat(32));
    await user.click(screen.getByRole('button', { name: /Verify Payment Server-Side/i }));

    await waitFor(() => {
      expect(verifySpy).toHaveBeenCalledTimes(1);
      expect(screen.getByText(/Subscription Confirmed/i)).toBeInTheDocument();
      expect(screen.getByText('60 / 60')).toBeInTheDocument();
    });
  });

  it('displays failed payment status and student subscriptions list', async () => {
    mockAuthenticatedUser(studentUser, 'student-token');
    vi.spyOn(subscriptionPaymentService, 'getSubscriptionDetail').mockResolvedValue(
      pendingSubscription
    );
    vi.spyOn(subscriptionPaymentService, 'listMySubscriptions').mockResolvedValue([
      activeSubscription,
      pendingSubscription,
    ]);

    renderApp(['/payments/status/sub-1']);
    await waitFor(() => {
      expect(screen.getByText(/Payment Status/i)).toBeInTheDocument();
      expect(screen.getByText(/order_rzp_test_001/i)).toBeInTheDocument();
      expect(screen.getByText(/Simulated test failure/i)).toBeInTheDocument();
    });

    cleanup();
    renderApp(['/student/subscriptions']);
    await waitFor(() => {
      expect(screen.getByText(/My Meal Subscriptions/i)).toBeInTheDocument();
      expect(screen.getAllByText(/Monthly Mess Pass/i).length).toBeGreaterThanOrEqual(1);
    });
  });

  it('allows HOTEL_OWNER to record manual offline payment & reconcile while blocking HOTEL_STAFF', async () => {
    // HOTEL_STAFF is blocked from /hotel/payments route
    mockAuthenticatedUser(staffUser, 'staff-token');
    renderApp(['/hotel/payments']);
    await waitFor(() => {
      expect(screen.getByText(/Access Forbidden/i)).toBeInTheDocument();
    });

    cleanup();
    // HOTEL_OWNER can access ledger, record manual payment, and reconcile
    mockAuthenticatedUser(ownerUser, 'owner-token');

    const ledgerItem: PaymentLedgerItem = {
      id: 'pay-man-1',
      hotel_id: 'h-1',
      subscription_id: 'sub-1',
      payment_order_id: null,
      student_user_id: 'u-student',
      student_email: 'student@campus.edu',
      provider: 'manual',
      provider_order_id: null,
      provider_payment_id: null,
      amount_paise: 300000,
      currency: 'INR',
      status: 'RECORDED_OFFLINE',
      payment_method: 'CASH',
      is_manual: true,
      recorded_by_user_id: 'u-owner',
      recorded_by_email: 'owner@campusfeast.in',
      reference: 'CASH-2026-009',
      failure_reason: null,
      created_at: new Date().toISOString(),
    };

    vi.spyOn(subscriptionPaymentService, 'listHotelPayments').mockResolvedValue({
      items: [ledgerItem],
      total: 1,
      page: 1,
      page_size: 50,
      pages: 1,
    });
    vi.spyOn(subscriptionPaymentService, 'listHotelSubscriptions').mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 50,
      pages: 1,
    });
    vi.spyOn(subscriptionPaymentService, 'listRefunds').mockResolvedValue([]);
    const manualSpy = vi
      .spyOn(subscriptionPaymentService, 'recordManualPayment')
      .mockResolvedValue(ledgerItem);
    const reconcileSpy = vi
      .spyOn(subscriptionPaymentService, 'reconcilePayments')
      .mockResolvedValue({
        checked: 1,
        reconciled_paid: 1,
        reconciled_failed: 0,
        unchanged: 0,
      });

    const user = userEvent.setup();
    renderApp(['/hotel/payments']);

    await waitFor(() => {
      expect(screen.getByText(/Hotel Payment Management/i)).toBeInTheDocument();
      expect(screen.getByText(/CASH-2026-009/i)).toBeInTheDocument();
    });

    await user.type(screen.getByLabelText(/Reference /i), 'CASH-DESK-101');
    await user.click(screen.getByRole('button', { name: /Record Offline Payment/i }));
    await waitFor(() => {
      expect(manualSpy).toHaveBeenCalledTimes(1);
    });

    await user.click(screen.getByRole('button', { name: /Reconcile Pending Orders/i }));
    await waitFor(() => {
      expect(reconcileSpy).toHaveBeenCalledTimes(1);
      expect(screen.getByText(/Reconciliation complete: checked 1, paid 1/i)).toBeInTheDocument();
    });
  });
});
