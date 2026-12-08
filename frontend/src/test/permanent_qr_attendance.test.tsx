import { describe, it, expect, vi, beforeEach } from 'vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider } from '@/context/AuthContext';
import { AppRoutes } from '@/routes/AppRoutes';
import { authService } from '@/services/authService';
import { attendanceService } from '@/services/attendanceService';
import * as apiModule from '@/services/api';
import type { UserProfile } from '@/types/auth';
import type { OwnerAttendanceSummary, PermanentQrInfo, QrScanResolution } from '@/types/attendance';

vi.mock('@/services/healthService', () => ({
  useHealthCheck: () => ({
    data: { status: 'healthy', database: 'connected', version: '0.7.0', environment: 'test' },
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
  id: 'u-stud-qr',
  full_name: 'Student Scanner',
  email: 'scanner@mealpass.edu',
  phone_number: '+919500000001',
  is_active: true,
  is_superuser: false,
  platform_roles: [],
  memberships: [
    {
      id: 'm-s1',
      hotel_id: 'h-1',
      hotel_name: 'Emerald Dining Hall',
      hotel_slug: 'emerald-dining',
      hotel_status: 'APPROVED',
      role: 'STUDENT',
      is_active: true,
    },
  ],
  created_at: new Date().toISOString(),
};

const ownerUser: UserProfile = {
  ...studentUser,
  id: 'u-owner-qr',
  full_name: 'Emerald Owner',
  email: 'owner@emerald.in',
  memberships: [
    {
      ...studentUser.memberships[0],
      id: 'm-o1',
      role: 'HOTEL_OWNER',
    },
  ],
};

const staffUser: UserProfile = {
  ...studentUser,
  id: 'u-staff-qr',
  full_name: 'Counter Staff',
  email: 'staff@emerald.in',
  memberships: [
    {
      ...studentUser.memberships[0],
      id: 'm-st1',
      role: 'HOTEL_STAFF',
    },
  ],
};

function mockUser(user: UserProfile) {
  vi.spyOn(apiModule, 'getCsrfToken').mockReturnValue('csrf-p7');
  vi.spyOn(authService, 'refresh').mockResolvedValue({
    access_token: 'acc-p7',
    token_type: 'bearer',
    expires_in: 900,
    csrf_token: 'csrf-p7',
    user,
  });
}

const qrFixture: PermanentQrInfo = {
  id: 'qr-1',
  hotel_id: 'h-1',
  hotel_name: 'Emerald Dining Hall',
  qr_token: 'mp_qr_perm_token_abc123',
  scan_url: 'http://localhost:5173/student/scanner?qr=mp_qr_perm_token_abc123',
  svg_markup: '<svg xmlns="http://www.w3.org/2000/svg" width="120" height="120"></svg>',
  version: 1,
  is_active: true,
  created_at: new Date().toISOString(),
};

const summaryFixture: OwnerAttendanceSummary = {
  hotel_id: 'h-1',
  hotel_name: 'Emerald Dining Hall',
  hotel_timezone: 'Asia/Kolkata',
  service_date: '2026-11-30',
  expected_meals: 24,
  total_checked_in: 1,
  cancelled_meals: 2,
  pending_arrivals: 23,
  meal_breakdown: [
    {
      meal_type: 'LUNCH',
      service_start: '13:00',
      service_end: '14:30',
      is_open: true,
      expected_meals: 24,
      checked_in_count: 1,
      cancelled_count: 2,
      pending_arrivals: 23,
    },
  ],
  recent_attendance: [
    {
      id: 'att-1',
      hotel_id: 'h-1',
      subscription_id: 'sub-1',
      student_user_id: 'u-stud-qr',
      student_name: 'Student Scanner',
      student_email: 'scanner@mealpass.edu',
      service_date: '2026-11-30',
      meal_type: 'LUNCH',
      status: 'CHECKED_IN',
      scanned_at: '2026-11-30T13:15:00Z',
    },
  ],
};

describe('Phase 7 Permanent Hotel QR & Attendance Frontend', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('resolves permanent QR for student, selects subscription & meal, and records atomic check-in', async () => {
    mockUser(studentUser);
    const scanRes: QrScanResolution = {
      hotel_id: 'h-1',
      hotel_name: 'Emerald Dining Hall',
      hotel_city: 'Pune',
      hotel_timezone: 'Asia/Kolkata',
      service_date: '2026-11-30',
      qr_version: 1,
      subscriptions: [
        {
          subscription_id: 'sub-1',
          plan_name: 'Monthly Lunch Pass',
          status: 'ACTIVE',
          available_credits: 20,
          current_balance: 20,
          starts_at: '2026-11-01T00:00:00Z',
          ends_at: '2026-12-01T00:00:00Z',
          eligible_services: [
            {
              meal_type: 'LUNCH',
              service_start: '13:00',
              service_end: '14:30',
              is_open: true,
              within_service_window: true,
              is_hotel_closed: false,
              eligible_to_check_in: true,
              already_checked_in: false,
              is_cancelled: false,
              block_reason: null,
            },
          ],
        },
      ],
    };

    const scanSpy = vi.spyOn(attendanceService, 'scanPermanentQr').mockResolvedValue(scanRes);
    const checkinSpy = vi.spyOn(attendanceService, 'checkIn').mockResolvedValue({
      attendance_id: 'att-100',
      status: 'CHECKED_IN',
      hotel_id: 'h-1',
      hotel_name: 'Emerald Dining Hall',
      subscription_id: 'sub-1',
      student_name: 'Student Scanner',
      service_date: '2026-11-30',
      meal_type: 'LUNCH',
      scanned_at: '2026-11-30T13:15:00Z',
      credits_remaining: 19,
      available_credits: 19,
      credit_transaction_id: 'tx-100',
      idempotent_replay: false,
      message: 'Checked in for LUNCH on 2026-11-30. 1 meal credit deducted.',
    });

    const user = userEvent.setup();
    renderApp(['/student/scanner']);

    const qrInput = await screen.findByPlaceholderText(/Paste permanent QR URL/i);
    await user.type(qrInput, 'mp_qr_perm_token_abc123');
    await user.click(screen.getByRole('button', { name: /Resolve Hotel QR/i }));

    await waitFor(() => {
      expect(scanSpy).toHaveBeenCalledWith('mp_qr_perm_token_abc123');
      expect(screen.getByText(/Monthly Lunch Pass/i)).toBeInTheDocument();
      expect(screen.getByText(/Open & Eligible/i)).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: /Confirm Meal Check-In/i }));

    await waitFor(() => {
      expect(checkinSpy).toHaveBeenCalledTimes(1);
      expect(screen.getByText(/Attendance Confirmed/i)).toBeInTheDocument();
      expect(screen.getByText('19')).toBeInTheDocument();
    });
  });

  it('displays owner-only permanent QR & attendance dashboard while blocking HOTEL_STAFF', async () => {
    mockUser(staffUser);
    renderApp(['/hotel/attendance']);
    await waitFor(() => {
      expect(screen.getByText(/Access Forbidden/i)).toBeInTheDocument();
    });

    cleanup();
    mockUser(ownerUser);
    vi.spyOn(attendanceService, 'getPermanentQr').mockResolvedValue(qrFixture);
    vi.spyOn(attendanceService, 'getOwnerAttendanceSummary').mockResolvedValue(summaryFixture);
    const toggleSpy = vi.spyOn(attendanceService, 'setServiceOpenState').mockResolvedValue({
      hotel_id: 'h-1',
      service_date: '2026-11-30',
      meal_type: 'LUNCH',
      is_open: false,
      updated_at: new Date().toISOString(),
    });
    const replaceSpy = vi.spyOn(attendanceService, 'revokeAndReplaceQr').mockResolvedValue({
      ...qrFixture,
      qr_token: 'mp_qr_perm_v2',
      version: 2,
    });

    const user = userEvent.setup();
    renderApp(['/hotel/attendance']);

    await waitFor(() => {
      expect(screen.getByText(/Permanent Hotel QR & Daily Attendance/i)).toBeInTheDocument();
      expect(screen.getByText(/mp_qr_perm_token_abc123/i)).toBeInTheDocument();
      expect(screen.getByText('Student Scanner')).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /Download PNG/i })).toBeInTheDocument();
      expect(screen.getByRole('button', { name: /Print QR Poster/i })).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: /Close Attendance/i }));
    await waitFor(() => {
      expect(toggleSpy).toHaveBeenCalledWith('h-1', 'LUNCH', {
        service_date: '2026-11-30',
        is_open: false,
      });
    });

    await user.click(screen.getByRole('button', { name: /Revoke & Replace QR/i }));
    await user.type(screen.getByLabelText(/Reason for Revoking/i), 'Poster damaged');
    await user.click(screen.getByRole('button', { name: /Confirm Revoke & Replace/i }));
    await waitFor(() => {
      expect(replaceSpy).toHaveBeenCalledWith('h-1', 'Poster damaged');
      expect(screen.getByText(/Permanent QR replaced \(v2\)/i)).toBeInTheDocument();
    });
  });

  it('attaches camera MediaStream after video mounts and resolves decoded QR', async () => {
    mockUser(studentUser);
    const stopTrack = vi.fn();
    const mockStream = { getTracks: () => [{ stop: stopTrack }] } as unknown as MediaStream;
    Object.defineProperty(navigator, 'mediaDevices', {
      configurable: true,
      value: { getUserMedia: vi.fn().mockResolvedValue(mockStream) },
    });

    const playSpy = vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue();
    const origDesc = Object.getOwnPropertyDescriptor(HTMLVideoElement.prototype, 'readyState');
    const origW = Object.getOwnPropertyDescriptor(HTMLVideoElement.prototype, 'videoWidth');
    const origH = Object.getOwnPropertyDescriptor(HTMLVideoElement.prototype, 'videoHeight');
    Object.defineProperty(HTMLVideoElement.prototype, 'readyState', { configurable: true, get: () => 4 });
    Object.defineProperty(HTMLVideoElement.prototype, 'videoWidth', { configurable: true, get: () => 640 });
    Object.defineProperty(HTMLVideoElement.prototype, 'videoHeight', { configurable: true, get: () => 480 });

    const detectMock = vi.fn().mockResolvedValue([
      { rawValue: 'http://localhost:5173/student/scanner?qr=mp_qr_perm_token_abc123' },
    ]);
    (window as any).BarcodeDetector = vi.fn().mockImplementation(function () {
      return { detect: detectMock };
    });

    const scanSpy = vi.spyOn(attendanceService, 'scanPermanentQr').mockResolvedValue({
      hotel_id: 'h-1',
      hotel_name: 'Emerald Dining Hall',
      hotel_city: 'Pune',
      hotel_timezone: 'Asia/Kolkata',
      service_date: '2026-11-30',
      qr_version: 1,
      subscriptions: [],
    });

    try {
      const user = userEvent.setup();
      renderApp(['/student/scanner']);

      const camBtn = await screen.findByRole('button', { name: /Open Camera Scanner/i });
      await user.click(camBtn);

      await waitFor(() => {
        expect(playSpy).toHaveBeenCalled();
        expect(detectMock).toHaveBeenCalled();
        expect(scanSpy).toHaveBeenCalledWith(
          'http://localhost:5173/student/scanner?qr=mp_qr_perm_token_abc123'
        );
        expect(stopTrack).toHaveBeenCalled();
      });
    } finally {
      delete (window as any).BarcodeDetector;
      if (origDesc) Object.defineProperty(HTMLVideoElement.prototype, 'readyState', origDesc);
      if (origW) Object.defineProperty(HTMLVideoElement.prototype, 'videoWidth', origW);
      if (origH) Object.defineProperty(HTMLVideoElement.prototype, 'videoHeight', origH);
    }
  });
});
