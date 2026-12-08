import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider } from '@/context/AuthContext';
import { AppRoutes } from '@/routes/AppRoutes';
import { authService } from '@/services/authService';
import { hotelService } from '@/services/hotelService';
import * as apiModule from '@/services/api';
import type { UserProfile } from '@/types/auth';
import { createDefaultOperatingHours, type HotelDetail } from '@/types/hotel';

vi.mock('@/services/healthService', () => ({
  useHealthCheck: () => ({
    data: { status: 'healthy', database: 'connected', version: '0.3.0', environment: 'test' },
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

const ownerProfile: UserProfile = {
  id: 'u-owner',
  full_name: 'Rajesh Owner',
  email: 'rajesh@annapurna.in',
  phone_number: '+919800000001',
  is_active: true,
  is_superuser: false,
  platform_roles: [],
  memberships: [
    {
      id: 'm-owner',
      hotel_id: 'h-1',
      hotel_name: 'Annapurna Mess',
      hotel_slug: 'annapurna-mess',
      hotel_status: 'PENDING',
      role: 'HOTEL_OWNER',
      is_active: true,
    },
  ],
  created_at: new Date().toISOString(),
};

const staffProfile: UserProfile = {
  ...ownerProfile,
  id: 'u-staff',
  email: 'staff@annapurna.in',
  memberships: [
    {
      ...ownerProfile.memberships[0],
      id: 'm-staff',
      role: 'HOTEL_STAFF',
    },
  ],
};

const adminProfile: UserProfile = {
  id: 'u-admin',
  full_name: 'Super Admin',
  email: 'admin@mealpass.edu',
  phone_number: '+919800000009',
  is_active: true,
  is_superuser: true,
  platform_roles: ['SUPER_ADMIN'],
  memberships: [],
  created_at: new Date().toISOString(),
};

const sampleHotel: HotelDetail = {
  id: 'h-1',
  name: 'Annapurna Mess',
  slug: 'annapurna-mess',
  description: 'Campus dining hall',
  owner_user_id: 'u-owner',
  owner_name: 'Rajesh Owner',
  owner_email: 'rajesh@annapurna.in',
  owner_phone: '+919800000001',
  phone_number: '+919800000002',
  email: 'contact@annapurna.in',
  address_line: '14 Campus Road',
  city: 'Pune',
  state: 'Maharashtra',
  pin_code: '411001',
  logo_url: null,
  images: [],
  operating_hours: createDefaultOperatingHours(),
  status: 'PENDING',
  rejection_reason: null,
  approved_at: null,
  is_active: true,
  is_publicly_bookable: false,
  created_at: new Date().toISOString(),
};

describe('MealPass Phase 3 Multi-Hotel Management Frontend', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    apiModule.setAuthTokens(null, null);
    vi.spyOn(apiModule, 'getCsrfToken').mockReturnValue(null);
  });

  it('supports student discovery search, city filter, and viewing hotel details', async () => {
    const user = userEvent.setup();
    vi.spyOn(hotelService, 'listCities').mockResolvedValue(['Mumbai', 'Pune']);
    const browseSpy = vi.spyOn(hotelService, 'browseHotels').mockResolvedValue({
      items: [
        {
          id: 'h-pub-1',
          name: 'Annapurna Grand Mess',
          slug: 'annapurna-grand',
          description: 'Fresh campus dining',
          city: 'Pune',
          state: 'Maharashtra',
          pin_code: '411004',
          address_line: 'FC Road',
          phone_number: '+919811111111',
          logo_url: null,
          images: [],
          operating_hours: createDefaultOperatingHours(),
          published_meal_plans_count: 1,
        },
      ],
      total: 1,
      page: 1,
      page_size: 9,
      pages: 1,
    });
    vi.spyOn(hotelService, 'getPublicHotelDetail').mockResolvedValue({
      id: 'h-pub-1',
      name: 'Annapurna Grand Mess',
      slug: 'annapurna-grand',
      description: 'Fresh campus dining',
      city: 'Pune',
      state: 'Maharashtra',
      pin_code: '411004',
      address_line: 'FC Road',
      phone_number: '+919811111111',
      email: 'contact@annapurna.in',
      logo_url: null,
      images: [],
      operating_hours: createDefaultOperatingHours(),
      published_meal_plans_count: 1,
      meal_plans: [
        {
          id: 'mp-1',
          hotel_id: 'h-pub-1',
          name: '30-Day Lunch & Dinner',
          description: 'Two meals daily',
          price_paise: 320000,
          duration_days: 30,
          meals_per_day: 2,
          is_published: true,
          is_active: true,
          created_at: new Date().toISOString(),
        },
      ],
    });

    renderApp(['/discover']);

    expect(await screen.findByText(/Annapurna Grand Mess/i)).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText(/Filter by city/i), 'Pune');
    await user.type(screen.getByLabelText(/Search hotels by name/i), 'Annapurna');
    await user.click(screen.getByRole('button', { name: /^Search$/i }));

    await waitFor(() => {
      expect(browseSpy).toHaveBeenLastCalledWith({
        q: 'Annapurna',
        city: 'Pune',
        page: 1,
        page_size: 9,
      });
    });

    await user.click(screen.getByRole('button', { name: /View Profile & Meal Plans/i }));
    expect(await screen.findByText(/30-Day Lunch & Dinner/i)).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /Operating Hours/i })).toBeInTheDocument();
  });

  it('submits hotel onboarding application and navigates to hotel dashboard', async () => {
    const user = userEvent.setup();
    vi.spyOn(apiModule, 'getCsrfToken').mockReturnValue('csrf-owner');
    vi.spyOn(authService, 'refresh').mockResolvedValue({
      access_token: 'acc-owner',
      token_type: 'bearer',
      expires_in: 900,
      csrf_token: 'csrf-owner',
      user: ownerProfile,
    });
    vi.spyOn(authService, 'getCurrentUser').mockResolvedValue(ownerProfile);
    const onboardSpy = vi.spyOn(hotelService, 'onboardHotel').mockResolvedValue(sampleHotel);
    vi.spyOn(hotelService, 'getOverview').mockResolvedValue({
      hotel: sampleHotel,
      your_role: 'HOTEL_OWNER',
      active_staff_count: 1,
      active_student_count: 0,
      published_meal_plans_count: 0,
      active_subscriptions_count: 0,
    });
    vi.spyOn(hotelService, 'getSettings').mockResolvedValue({
      auto_accept_subscribers: true,
      payout_account_label: '',
      payout_upi_or_bank: '',
      notifications_enabled: true,
    });
    vi.spyOn(hotelService, 'listStaff').mockResolvedValue([]);
    vi.spyOn(hotelService, 'listInvitations').mockResolvedValue([]);
    vi.spyOn(hotelService, 'listStaffActivity').mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 10,
      pages: 1,
    });

    renderApp(['/hotels/onboard']);

    expect(await screen.findByText(/Partner Hotel Onboarding/i)).toBeInTheDocument();
    await user.type(screen.getByLabelText(/Hotel \/ Mess Name/i), 'Annapurna Mess');
    await user.type(screen.getByLabelText(/Hotel Counter Phone/i), '+919800000002');
    await user.type(screen.getByLabelText(/Hotel Contact Email/i), 'contact@annapurna.in');
    await user.type(screen.getByLabelText(/Full Address/i), '14 Campus Road, Sector 3');
    await user.type(screen.getByLabelText(/^City$/i), 'Pune');
    await user.type(screen.getByLabelText(/^State$/i), 'Maharashtra');
    await user.type(screen.getByLabelText(/PIN Code/i), '411001');
    await user.type(
      screen.getByLabelText(/Hotel Description/i),
      'Hygienic North & South Indian campus meals.'
    );
    await user.click(screen.getByRole('button', { name: /Submit Hotel for Approval/i }));

    await waitFor(() => {
      expect(onboardSpy).toHaveBeenCalledTimes(1);
    });
    expect(await screen.findByText(/Hotel Owner Dashboard/i)).toBeInTheDocument();
  });

  it('restricts owner-only settings tab for HOTEL_STAFF', async () => {
    const user = userEvent.setup();
    vi.spyOn(apiModule, 'getCsrfToken').mockReturnValue('csrf-staff');
    vi.spyOn(authService, 'refresh').mockResolvedValue({
      access_token: 'acc-staff',
      token_type: 'bearer',
      expires_in: 900,
      csrf_token: 'csrf-staff',
      user: staffProfile,
    });
    vi.spyOn(hotelService, 'getOverview').mockResolvedValue({
      hotel: sampleHotel,
      your_role: 'HOTEL_STAFF',
      active_staff_count: 2,
      active_student_count: 5,
      published_meal_plans_count: 1,
      active_subscriptions_count: 3,
    });

    renderApp(['/hotel']);
    expect(
      await screen.findByRole('heading', { name: /Hotel Staff Workspace/i })
    ).toBeInTheDocument();

    await user.click(screen.getByRole('tab', { name: /Hotel Settings/i }));
    expect(
      await screen.findByText(/restricted to HOTEL_OWNER accounts/i)
    ).toBeInTheDocument();
  });

  it('allows super admin to approve pending hotels from AdminDashboard', async () => {
    const user = userEvent.setup();
    vi.spyOn(apiModule, 'getCsrfToken').mockReturnValue('csrf-admin');
    vi.spyOn(authService, 'refresh').mockResolvedValue({
      access_token: 'acc-admin',
      token_type: 'bearer',
      expires_in: 900,
      csrf_token: 'csrf-admin',
      user: adminProfile,
    });
    vi.spyOn(hotelService, 'getAdminOverview').mockResolvedValue({
      total_users: 5,
      total_hotels: 1,
      pending_hotels: 1,
      approved_hotels: 0,
      total_memberships: 1,
    });
    vi.spyOn(hotelService, 'listAdminHotels').mockResolvedValue({
      items: [sampleHotel],
      total: 1,
      page: 1,
      page_size: 10,
      pages: 1,
    });
    const approveSpy = vi.spyOn(hotelService, 'approveHotel').mockResolvedValue({
      ...sampleHotel,
      status: 'APPROVED',
      is_publicly_bookable: true,
    });

    renderApp(['/admin']);
    expect(await screen.findByText(/Super Admin Governance Console/i)).toBeInTheDocument();
    expect(await screen.findByText(/Annapurna Mess/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /^Approve$/i }));
    await waitFor(() => {
      expect(approveSpy).toHaveBeenCalledWith('h-1');
    });
  });
});
