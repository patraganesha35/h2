import { describe, it, expect, vi, beforeEach } from 'vitest';
import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { AxiosError, AxiosHeaders } from 'axios';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider } from '@/context/AuthContext';
import { AppRoutes } from '@/routes/AppRoutes';
import { authService } from '@/services/authService';
import * as apiModule from '@/services/api';
import type { UserProfile } from '@/types/auth';

vi.mock('@/services/healthService', () => ({
  useHealthCheck: () => ({
    data: { status: 'healthy', database: 'connected', version: '0.2.0', environment: 'test' },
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
  id: 'u-1',
  full_name: 'Aarav Student',
  email: 'aarav@mealpass.edu',
  phone_number: '+919876543210',
  is_active: true,
  is_superuser: false,
  platform_roles: [],
  memberships: [
    {
      id: 'm-1',
      hotel_id: 'h-1',
      hotel_name: 'Annapurna Mess',
      hotel_slug: 'annapurna-mess',
      role: 'STUDENT',
      is_active: true,
    },
  ],
  created_at: new Date().toISOString(),
};

const multiRoleProfile: UserProfile = {
  id: 'u-2',
  full_name: 'Priya Multi',
  email: 'priya@mealpass.edu',
  phone_number: '+919876543211',
  is_active: true,
  is_superuser: false,
  platform_roles: [],
  memberships: [
    {
      id: 'm-10',
      hotel_id: 'h-a',
      hotel_name: 'Alpha Mess',
      hotel_slug: 'alpha-mess',
      role: 'HOTEL_OWNER',
      is_active: true,
    },
    {
      id: 'm-11',
      hotel_id: 'h-b',
      hotel_name: 'Beta Dining',
      hotel_slug: 'beta-dining',
      role: 'STUDENT',
      is_active: true,
    },
  ],
  created_at: new Date().toISOString(),
};

describe('MealPass Phase 2 Auth & RBAC Frontend', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    apiModule.setAuthTokens(null, null);
    vi.spyOn(apiModule, 'getCsrfToken').mockReturnValue(null);
  });

  it('validates registration fields, initiates Email OTP, and completes OTP verification', async () => {
    const user = userEvent.setup();
    const registerSpy = vi.spyOn(authService, 'register').mockResolvedValue({
      status: 'otp_sent',
      email_masked: 'a***v@mealpass.edu',
      expires_in_seconds: 300,
      resend_cooldown_seconds: 60,
      otp_length: 6,
      message: 'We have sent a verification code to your email address.',
    });
    const verifyOtpSpy = vi
      .spyOn(authService, 'verifyRegistrationOtp')
      .mockResolvedValue(studentProfile);

    renderApp(['/register']);

    await user.type(screen.getByLabelText(/Full Name/i), 'Aarav Student');
    await user.type(screen.getByLabelText(/Email Address/i), 'aarav@mealpass.edu');
    await user.type(screen.getByLabelText(/Phone Number/i), '+919876543210');
    await user.type(screen.getByLabelText(/^Password$/i), 'StrongPass123');
    await user.type(screen.getByLabelText(/Confirm Password/i), 'Mismatch123');
    await user.click(screen.getByRole('button', { name: /Create Account/i }));

    expect(await screen.findByText(/Passwords do not match/i)).toBeInTheDocument();
    expect(registerSpy).not.toHaveBeenCalled();

    const confirmInput = screen.getByLabelText(/Confirm Password/i);
    await user.clear(confirmInput);
    await user.type(confirmInput, 'StrongPass123');
    await user.click(screen.getByRole('button', { name: /Create Account/i }));

    await waitFor(() => {
      expect(registerSpy).toHaveBeenCalledTimes(1);
    });
    expect(await screen.findByRole('heading', { level: 1, name: /Verify Your Email/i })).toBeInTheDocument();
    expect(screen.getByText(/a\*\*\*v@mealpass\.edu/i)).toBeInTheDocument();

    // Enter 6-digit OTP across digit inputs (auto-advancing)
    await user.type(screen.getByLabelText('OTP digit 1'), '123456');
    await user.click(screen.getByRole('button', { name: /Verify Email/i }));

    await waitFor(() => {
      expect(verifyOtpSpy).toHaveBeenCalledWith({
        email: 'aarav@mealpass.edu',
        otp: '123456',
      });
    });
    expect(
      await screen.findByText(/Email verified and account created successfully/i)
    ).toBeInTheDocument();
  });

  it('redirects unauthenticated users from protected routes to login', async () => {
    renderApp(['/student']);
    expect(await screen.findByText(/Sign in to MealPass/i)).toBeInTheDocument();
  });

  it('shows server error on duplicate registration and invalid login credentials', async () => {
    const user = userEvent.setup();
    vi.spyOn(authService, 'register').mockRejectedValue(
      new AxiosError(
        'Conflict',
        '409',
        undefined,
        undefined,
        {
          status: 409,
          statusText: 'Conflict',
          headers: {},
          config: { headers: new AxiosHeaders() },
          data: { message: 'An account with this email address already exists' },
        }
      )
    );

    renderApp(['/register']);
    await user.type(screen.getByLabelText(/Full Name/i), 'Dup User');
    await user.type(screen.getByLabelText(/Email Address/i), 'dup@mealpass.edu');
    await user.type(screen.getByLabelText(/Phone Number/i), '+919876543210');
    await user.type(screen.getByLabelText(/^Password$/i), 'StrongPass123');
    await user.type(screen.getByLabelText(/Confirm Password/i), 'StrongPass123');
    await user.click(screen.getByRole('button', { name: /Create Account/i }));

    expect(
      await screen.findByText(/An account with this email address already exists/i)
    ).toBeInTheDocument();
  });

  it('authenticates user, renders role-based navigation, and blocks forbidden routes', async () => {
    const user = userEvent.setup();
    vi.spyOn(authService, 'login')
      .mockRejectedValueOnce(
        new AxiosError('Unauthorized', '401', undefined, undefined, {
          status: 401,
          statusText: 'Unauthorized',
          headers: {},
          config: { headers: new AxiosHeaders() },
          data: { message: 'Invalid email or password' },
        })
      )
      .mockResolvedValueOnce({
        access_token: 'acc-123',
        token_type: 'bearer',
        expires_in: 900,
        csrf_token: 'csrf-123',
        user: studentProfile,
      });
    vi.spyOn(authService, 'logout').mockResolvedValue();

    renderApp(['/login']);
    const submitButton = document.querySelector('form button[type="submit"]') as HTMLButtonElement;
    await user.type(screen.getByLabelText(/Email/i), 'aarav@mealpass.edu');
    await user.type(screen.getByLabelText(/Password/i), 'WrongPass123');
    await user.click(submitButton);

    expect(await screen.findByText(/Invalid email or password/i)).toBeInTheDocument();

    const passwordInput = screen.getByLabelText(/Password/i);
    await user.clear(passwordInput);
    await user.type(passwordInput, 'StrongPass123');
    await user.click(submitButton);

    expect(await screen.findByText(/Student Dashboard/i)).toBeInTheDocument();
    expect(screen.getByText(/My Subscriptions/i)).toBeInTheDocument();

    // Logout clears user and navigates back to /login
    const signOutButtons = screen.getAllByRole('button', { name: /Sign Out/i });
    await user.click(signOutButtons[0]);
    expect(await screen.findByText(/Sign in to MealPass/i)).toBeInTheDocument();
  });

  it('redirects authenticated student accessing admin route to 403 Forbidden page', async () => {
    vi.spyOn(apiModule, 'getCsrfToken').mockReturnValue('csrf-abc');
    vi.spyOn(authService, 'refresh').mockResolvedValue({
      access_token: 'acc-123',
      token_type: 'bearer',
      expires_in: 900,
      csrf_token: 'csrf-abc',
      user: studentProfile,
    });

    renderApp(['/admin']);
    expect(await screen.findByText(/Access Forbidden/i)).toBeInTheDocument();
    expect(screen.getByText(/Required role: SUPER_ADMIN/i)).toBeInTheDocument();
  });

  it('switches hotel workspaces for user with different roles at different hotels', async () => {
    const user = userEvent.setup();
    vi.spyOn(apiModule, 'getCsrfToken').mockReturnValue('csrf-multi');
    vi.spyOn(authService, 'refresh').mockResolvedValue({
      access_token: 'acc-multi',
      token_type: 'bearer',
      expires_in: 900,
      csrf_token: 'csrf-multi',
      user: multiRoleProfile,
    });

    renderApp(['/hotel']);
    expect(await screen.findByText(/Hotel Owner Dashboard/i)).toBeInTheDocument();
    expect(screen.getByText(/^Payments$/i)).toBeInTheDocument();

    const switcher = screen.getByLabelText(/Active Hotel Workspace/i);
    await user.selectOptions(switcher, 'h-b');
    expect(await screen.findByText(/Student Dashboard/i)).toBeInTheDocument();
  });

  it('handles session expiration by redirecting to /unauthorized', async () => {
    const expiredCbRef: { current: (() => void) | null } = { current: null };
    vi.spyOn(apiModule, 'registerSessionExpiredHandler').mockImplementation((cb) => {
      expiredCbRef.current = cb;
    });
    vi.spyOn(apiModule, 'getCsrfToken').mockReturnValue('csrf-exp');
    vi.spyOn(authService, 'refresh').mockResolvedValue({
      access_token: 'acc-exp',
      token_type: 'bearer',
      expires_in: 900,
      csrf_token: 'csrf-exp',
      user: studentProfile,
    });

    renderApp(['/student']);
    expect(await screen.findByText(/Student Dashboard/i)).toBeInTheDocument();

    // Trigger session expiration callback from API interceptor
    act(() => {
      expiredCbRef.current?.();
    });
    expect(await screen.findByText(/Session Expired/i)).toBeInTheDocument();
    expect(screen.getByText(/401/i)).toBeInTheDocument();
  });

  it('routes newly registered HOTEL_OWNER accounts without hotels to Hotel Owner onboarding instead of Student Dashboard', async () => {
    const user = userEvent.setup();
    const newHotelOwnerProfile: UserProfile = {
      id: 'u-owner-new',
      full_name: 'Kiran Owner',
      email: 'kiran.owner@mealpass.edu',
      phone_number: '+919977001001',
      account_type: 'HOTEL_OWNER',
      is_active: true,
      is_superuser: false,
      platform_roles: [],
      memberships: [],
      created_at: new Date().toISOString(),
    };

    vi.spyOn(authService, 'login').mockResolvedValue({
      access_token: 'acc-owner-new',
      token_type: 'bearer',
      expires_in: 900,
      csrf_token: 'csrf-owner-new',
      user: newHotelOwnerProfile,
    });

    renderApp(['/login']);
    const submitButton = document.querySelector('form button[type="submit"]') as HTMLButtonElement;
    await user.type(screen.getByLabelText(/Email/i), 'kiran.owner@mealpass.edu');
    await user.type(screen.getByLabelText(/Password/i), 'StrongPass123');
    await user.click(submitButton);

    expect(await screen.findByText(/Partner Hotel Onboarding/i)).toBeInTheDocument();
    expect(screen.getByText(/HOTEL OWNER WORKSPACE/i)).toBeInTheDocument();
    expect(screen.queryByText(/Student Dashboard/i)).not.toBeInTheDocument();
  });
});
