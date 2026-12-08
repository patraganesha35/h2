import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider } from '@/context/AuthContext';
import { AppRoutes } from '@/routes/AppRoutes';
import { authService } from '@/services/authService';
import { creditService } from '@/services/creditService';
import { hotelService } from '@/services/hotelService';
import * as apiModule from '@/services/api';
import { createDefaultHotelSettings, createDefaultOperatingHours } from '@/types/hotel';
import type { UserProfile } from '@/types/auth';
import type { MealWalletData, UpcomingMealSlot } from '@/types/credit';

vi.mock('@/services/healthService', () => ({
  useHealthCheck: () => ({
    data: { status: 'healthy', database: 'connected', version: '0.6.0', environment: 'test' },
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
  id: 'u-stud',
  full_name: 'Student Diner',
  email: 'stud@mealpass.edu',
  phone_number: '+919600000001',
  is_active: true,
  is_superuser: false,
  platform_roles: [],
  memberships: [
    {
      id: 'm-1',
      hotel_id: 'h-1',
      hotel_name: 'Spice Garden Mess',
      hotel_slug: 'spice-garden',
      hotel_status: 'APPROVED',
      role: 'STUDENT',
      is_active: true,
    },
  ],
  created_at: new Date().toISOString(),
};

const ownerUser: UserProfile = {
  ...studentUser,
  id: 'u-owner',
  full_name: 'Hotel Owner',
  email: 'owner@spicegarden.in',
  memberships: [
    {
      ...studentUser.memberships[0],
      role: 'HOTEL_OWNER',
    },
  ],
};

function mockUser(user: UserProfile) {
  vi.spyOn(apiModule, 'getCsrfToken').mockReturnValue('csrf-p6');
  vi.spyOn(authService, 'refresh').mockResolvedValue({
    access_token: 'acc-p6',
    token_type: 'bearer',
    expires_in: 900,
    csrf_token: 'csrf-p6',
    user,
  });
}

const walletFixture: MealWalletData = {
  total_available_credits: 19,
  total_reserved_credits: 1,
  total_rollover_credits: 0,
  accounts: [
    {
      id: 'acct-1',
      hotel_id: 'h-1',
      hotel_name: 'Spice Garden Mess',
      hotel_timezone: 'Asia/Kolkata',
      subscription_id: 'sub-1',
      student_user_id: 'u-stud',
      plan_name: 'Monthly 20-Meal Pass',
      initial_credits: 20,
      current_balance: 20,
      reserved_credits: 1,
      available_credits: 19,
      rollover_credits: 0,
      status: 'ACTIVE',
      expires_at: '2026-12-31T00:00:00Z',
      grace_ends_at: null,
      last_reconciled_at: null,
      ledger_sum: 20,
      is_reconciled: true,
      created_at: new Date().toISOString(),
    },
  ],
  recent_transactions: [
    {
      id: 'tx-1',
      hotel_id: 'h-1',
      account_id: 'acct-1',
      amount: 20,
      balance_after: 20,
      transaction_type: 'INITIAL_CREDIT',
      reference_id: 'sub-1',
      description: 'Initial credit issuance (20 credits) for Monthly 20-Meal Pass',
      created_by_user_id: 'u-stud',
      created_by_email: 'stud@mealpass.edu',
      created_at: new Date().toISOString(),
    },
  ],
};

const slotFixture: UpcomingMealSlot = {
  subscription_id: 'sub-1',
  hotel_id: 'h-1',
  hotel_name: 'Spice Garden Mess',
  hotel_timezone: 'Asia/Kolkata',
  meal_date: '2026-12-05',
  meal_type: 'LUNCH',
  service_start: '13:00',
  service_end: '14:30',
  deadline_at: '2026-12-05T04:30:00Z',
  deadline_local_display: '2026-12-05 10:00 IST',
  status: 'RESERVED',
  reservation_id: 'res-1',
  can_book: false,
  can_cancel: true,
  block_reason: null,
  expected_meal_count: 14,
};

describe('Phase 6 Meal Credit & Cancellation Engine Frontend', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('renders Meal Wallet balances, immutable ledger, upcoming meals, and confirms cancellation + credit restoration', async () => {
    mockUser(studentUser);
    vi.spyOn(creditService, 'getMyWallet').mockResolvedValue(walletFixture);
    vi.spyOn(creditService, 'listUpcomingMeals').mockResolvedValue([slotFixture]);
    const cancelSpy = vi.spyOn(creditService, 'cancelUpcomingMeal').mockResolvedValue({
      cancellation_id: 'canc-12345678',
      subscription_id: 'sub-1',
      hotel_id: 'h-1',
      meal_date: '2026-12-05',
      meal_type: 'LUNCH',
      status: 'CANCELLED',
      credits_restored: 1,
      credit_transaction_id: 'tx-2',
      new_current_balance: 20,
      new_available_balance: 20,
      expected_meal_count: 13,
      deadline_at: '2026-12-05T04:30:00Z',
      cancelled_at: '2026-12-05T04:00:00Z',
      message: 'Cancellation approved before deadline (10:00 IST). 1 meal credit restored.',
    });

    const user = userEvent.setup();
    renderApp(['/student/wallet']);

    await waitFor(() => {
      expect(screen.getByText(/Meal Wallet & Credit Ledger/i)).toBeInTheDocument();
      expect(screen.getAllByText(/Monthly 20-Meal Pass/i).length).toBeGreaterThanOrEqual(1);
      expect(screen.getByText(/INITIAL_CREDIT/i)).toBeInTheDocument();
      expect(screen.getAllByText(/2026-12-05 10:00 IST/i).length).toBeGreaterThanOrEqual(1);
    });

    await user.click(screen.getByRole('button', { name: /Cancel Meal/i }));
    await waitFor(() => {
      expect(screen.getByText(/Confirm Meal Cancellation/i)).toBeInTheDocument();
    });

    await user.type(screen.getByLabelText(/Cancellation reason/i), 'Travelling home');
    await user.click(
      screen.getByRole('button', { name: /Confirm Cancellation & Restore Credit/i })
    );

    await waitFor(() => {
      expect(cancelSpy).toHaveBeenCalledTimes(1);
      expect(
        screen.getByText(/Cancellation & Credit Restoration Confirmed/i)
      ).toBeInTheDocument();
      expect(screen.getByText(/\+1 Credit Restored/i)).toBeInTheDocument();
      expect(screen.getByText(/Hotel Expected Count: 13/i)).toBeInTheDocument();
    });
  });

  it('allows HOTEL_OWNER to configure timezone, meal cutoff deadlines, rollover, and expiry settings', async () => {
    mockUser(ownerUser);
    vi.spyOn(hotelService, 'getOverview').mockResolvedValue({
      hotel: {
        id: 'h-1',
        name: 'Spice Garden Mess',
        slug: 'spice-garden',
        description: 'Clean mess',
        owner_user_id: 'u-owner',
        owner_name: 'Hotel Owner',
        owner_email: 'owner@spicegarden.in',
        owner_phone: '+919600000001',
        phone_number: '+919600000001',
        email: 'mess@spicegarden.in',
        address_line: 'Campus Road',
        city: 'Pune',
        state: 'MH',
        pin_code: '411001',
        logo_url: null,
        images: [],
        operating_hours: createDefaultOperatingHours(),
        status: 'APPROVED',
        rejection_reason: null,
        approved_at: new Date().toISOString(),
        is_active: true,
        is_publicly_bookable: true,
        created_at: new Date().toISOString(),
      },
      your_role: 'HOTEL_OWNER',
      active_staff_count: 1,
      active_student_count: 10,
      published_meal_plans_count: 1,
      active_subscriptions_count: 5,
    });
    vi.spyOn(hotelService, 'getSettings').mockResolvedValue(createDefaultHotelSettings());
    vi.spyOn(hotelService, 'listStaff').mockResolvedValue([]);
    vi.spyOn(hotelService, 'listInvitations').mockResolvedValue([]);
    vi.spyOn(hotelService, 'listStaffActivity').mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 10,
      pages: 1,
    });
    const updateSpy = vi
      .spyOn(hotelService, 'updateSettings')
      .mockResolvedValue(createDefaultHotelSettings());

    const user = userEvent.setup();
    renderApp(['/hotel']);

    const settingsTab = await screen.findByRole('tab', { name: /Hotel Settings/i });
    await user.click(settingsTab);

    await waitFor(() => {
      expect(screen.getByLabelText(/Hotel Local Timezone/i)).toBeInTheDocument();
      expect(screen.getByLabelText(/Default Credit Expiry Policy/i)).toBeInTheDocument();
      expect(screen.getByLabelText(/Credit Rollover Policy/i)).toBeInTheDocument();
    });

    await user.selectOptions(screen.getByLabelText(/Credit Rollover Policy/i), 'PARTIAL_ROLLOVER');
    await user.click(screen.getByRole('button', { name: /Save Owner Settings/i }));

    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledTimes(1);
    });
  });
});
