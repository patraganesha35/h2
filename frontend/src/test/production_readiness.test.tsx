import { describe, it, expect, vi, beforeEach } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider } from '@/context/AuthContext';
import { ErrorBoundary } from '@/components/common/ErrorBoundary';
import { AppRoutes } from '@/routes/AppRoutes';
import { authService } from '@/services/authService';
import { hotelService } from '@/services/hotelService';
import { notificationService } from '@/services/notificationService';
import { initPwaSupport } from '@/utils/pwa';
import * as apiModule from '@/services/api';
import type { UserProfile } from '@/types/auth';

vi.mock('@/services/healthService', () => ({
  useHealthCheck: () => ({
    data: { status: 'healthy', database: 'connected', version: '0.12.0', environment: 'test' },
    isSuccess: true,
    isError: false,
    isLoading: false,
  }),
}));

function renderWithApp(initialEntries: string[], childrenOverride?: React.ReactNode) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={initialEntries}>
        <AuthProvider>
          <ErrorBoundary>{childrenOverride || <AppRoutes />}</ErrorBoundary>
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

const studentProfile: UserProfile = {
  id: 'u-p12-stu',
  full_name: 'Riya Production Student',
  email: 'riya.p12@campus.edu',
  phone_number: '+919960001001',
  is_active: true,
  is_superuser: false,
  platform_roles: [],
  memberships: [
    {
      id: 'm-p12-1',
      hotel_id: 'h-p12-1',
      hotel_name: 'Emerald Dining',
      hotel_slug: 'emerald-dining',
      hotel_status: 'APPROVED',
      role: 'STUDENT',
      is_active: true,
    },
  ],
  created_at: new Date().toISOString(),
};

function mockAuthenticatedStudent() {
  vi.spyOn(apiModule, 'getCsrfToken').mockReturnValue('csrf-p12');
  vi.spyOn(authService, 'refresh').mockResolvedValue({
    access_token: 'tok-p12',
    token_type: 'bearer',
    expires_in: 900,
    csrf_token: 'csrf-p12',
    user: studentProfile,
  });
  vi.spyOn(notificationService, 'listNotifications').mockResolvedValue({
    items: [],
    unread_count: 0,
    total: 0,
    page: 1,
    page_size: 20,
    pages: 1,
  });
}

describe('MealPass Phase 12 — Production Readiness Frontend Audit', () => {
  beforeEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('catches rendering exceptions gracefully via ErrorBoundary fallback UI', () => {
    const consoleSpy = vi.spyOn(console, 'error').mockImplementation(() => {});
    function BrokenComponent(): JSX.Element {
      throw new Error('Simulated production render crash');
    }

    renderWithApp(['/'], <BrokenComponent />);
    expect(screen.getByRole('alert')).toBeInTheDocument();
    expect(screen.getByText(/Something went wrong/i)).toBeInTheDocument();
    expect(screen.getByText(/Simulated production render crash/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Return to Home/i })).toBeInTheDocument();
    consoleSpy.mockRestore();
  });

  it('validates login forms and handles API failures without crashing discovery page', async () => {
    vi.spyOn(authService, 'refresh').mockRejectedValue(new Error('No session'));
    vi.spyOn(hotelService, 'browseHotels').mockRejectedValue(new Error('502 Bad Gateway'));
    vi.spyOn(hotelService, 'listCities').mockResolvedValue([]);

    renderWithApp(['/login']);
    const user = userEvent.setup();

    await waitFor(() => {
      expect(screen.getByText(/Account Login/i)).toBeInTheDocument();
    });
    const signInButtons = screen.getAllByRole('button', { name: /^Sign In$/i });
    await user.click(signInButtons[signInButtons.length - 1]);
    await waitFor(() => {
      expect(screen.getByText(/Please enter a valid email address/i)).toBeInTheDocument();
    });

    // Navigate to /discover under simulated API failure
    await user.click(screen.getByRole('link', { name: /Discover Hotels/i }));
    await waitFor(() => {
      expect(screen.getByText(/Discover Approved Partner Hotels/i)).toBeInTheDocument();
    });
  }, 15000);

  it('handles responsive mobile navigation drawer, camera permission denial, and PWA install prompt', async () => {
    mockAuthenticatedStudent();
    initPwaSupport();

    const promptMock = vi.fn().mockResolvedValue(undefined);
    const installEvent = new Event('beforeinstallprompt') as Event & {
      prompt: () => Promise<void>;
      userChoice: Promise<{ outcome: 'accepted'; platform: string }>;
    };
    installEvent.prompt = promptMock;
    installEvent.userChoice = Promise.resolve({ outcome: 'accepted', platform: 'web' });

    const getUserMediaMock = vi.fn().mockRejectedValue(
      Object.assign(new Error('Permission denied by user'), { name: 'NotAllowedError' })
    );
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getUserMedia: getUserMediaMock },
    });

    renderWithApp(['/student/scanner']);
    const user = userEvent.setup();

    await waitFor(() => {
      expect(screen.getByText(/Scan Permanent Hotel QR/i)).toBeInTheDocument();
    });

    // Fire PWA beforeinstallprompt and trigger install action
    fireEvent(window, installEvent);
    const installBtn = await screen.findByRole('button', { name: /Install MealPass App/i });
    await user.click(installBtn);
    await waitFor(() => {
      expect(promptMock).toHaveBeenCalledTimes(1);
    });

    // Open & close responsive mobile navigation drawer
    const openNavBtn = screen.getByRole('button', { name: /Open navigation menu/i });
    await user.click(openNavBtn);
    const closeNavBtn = await screen.findByRole('button', { name: /Close mobile navigation/i });
    await user.click(closeNavBtn);

    // Trigger camera permission denial on /student/scanner
    const camBtn = screen.getByRole('button', { name: /Open Camera Scanner/i });
    await user.click(camBtn);
    await waitFor(() => {
      expect(
        screen.getByText(/Camera permission was denied\. Allow camera access/i)
      ).toBeInTheDocument();
    });
  });
});
