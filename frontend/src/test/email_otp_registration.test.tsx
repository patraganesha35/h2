import { describe, it, expect, vi, beforeEach } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AxiosError, AxiosHeaders } from 'axios';
import { AuthProvider } from '@/context/AuthContext';
import { AppRoutes } from '@/routes/AppRoutes';
import { authService } from '@/services/authService';
import * as apiModule from '@/services/api';

vi.mock('@/services/healthService', () => ({
  useHealthCheck: () => ({
    data: { status: 'healthy', database: 'connected', version: '0.12.0', environment: 'test' },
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

describe('Email OTP Verification Registration Flow Frontend', () => {
  beforeEach(() => {
    cleanup();
    vi.restoreAllMocks();
    apiModule.setAuthTokens(null, null);
    vi.spyOn(apiModule, 'getCsrfToken').mockReturnValue(null);
  });

  it('requires terms acceptance, supports 6-digit OTP paste, resend cooldown timer, Change Email, and invalid OTP feedback', async () => {
    const user = userEvent.setup();
    const registerSpy = vi.spyOn(authService, 'register').mockResolvedValue({
      status: 'otp_sent',
      email_masked: 't***r@college.edu',
      expires_in_seconds: 300,
      resend_cooldown_seconds: 2,
      otp_length: 6,
      message: 'We have sent a verification code to your email address.',
    });
    const resendSpy = vi.spyOn(authService, 'resendRegistrationOtp').mockResolvedValue({
      status: 'otp_sent',
      email_masked: 't***r@college.edu',
      expires_in_seconds: 300,
      resend_cooldown_seconds: 60,
      otp_length: 6,
      message: 'We have sent a verification code to your email address.',
    });
    vi.spyOn(authService, 'verifyRegistrationOtp').mockRejectedValue(
      new AxiosError('Bad Request', '400', undefined, undefined, {
        status: 400,
        statusText: 'Bad Request',
        headers: {},
        config: { headers: new AxiosHeaders() },
        data: { message: 'Invalid verification code. 4 attempt(s) remaining.' },
      })
    );

    renderApp(['/register']);

    await user.type(screen.getByLabelText(/Full Name/i), 'Tanvi Verma');
    await user.type(screen.getByLabelText(/Email Address/i), 'tanvir@college.edu');
    await user.type(screen.getByLabelText(/Phone Number/i), '+919800001234');
    await user.selectOptions(screen.getByLabelText(/Account Type/i), 'HOTEL_OWNER');
    await user.type(screen.getByLabelText(/^Password$/i), 'StrongPass123');
    await user.type(screen.getByLabelText(/Confirm Password/i), 'StrongPass123');

    // Uncheck terms and confirm client validation blocks submit
    const termsBox = screen.getByRole('checkbox');
    await user.click(termsBox);
    await user.click(screen.getByRole('button', { name: /Create Account/i }));
    expect(
      await screen.findByText(/You must accept the Terms and Conditions/i)
    ).toBeInTheDocument();
    expect(registerSpy).not.toHaveBeenCalled();

    // Check terms and submit
    await user.click(termsBox);
    await user.click(screen.getByRole('button', { name: /Create Account/i }));

    expect(
      await screen.findByText(/We have sent a verification code to your email address/i)
    ).toBeInTheDocument();
    expect(screen.getByText('t***r@college.edu')).toBeInTheDocument();

    // Paste 6 digits into Digit 1 input
    const digit1 = screen.getByLabelText('OTP digit 1') as HTMLInputElement;
    fireEvent.paste(digit1, {
      clipboardData: { getData: () => '482 910' },
    });
    expect(digit1.value).toBe('4');
    expect((screen.getByLabelText('OTP digit 6') as HTMLInputElement).value).toBe('0');

    // Submitting invalid OTP displays clear error without activating account
    await user.click(screen.getByRole('button', { name: /Verify Email/i }));
    expect(
      await screen.findByText(/Invalid verification code\. 4 attempt\(s\) remaining/i)
    ).toBeInTheDocument();

    // Wait 2s cooldown for Resend OTP button to become enabled and click it
    const resendBtn = await screen.findByRole(
      'button',
      { name: /^Resend OTP$/i },
      { timeout: 4000 }
    );
    await user.click(resendBtn);
    await waitFor(() => {
      expect(resendSpy).toHaveBeenCalledWith({ email: 'tanvir@college.edu' });
    });

    // Click Change Email -> returns cleanly to registration form
    await user.click(screen.getByRole('button', { name: /Change Email/i }));
    expect(await screen.findByText(/Account Registration/i)).toBeInTheDocument();
  });

  it('sends forgot-password email OTP, supports resend cooldown, and resets password with 6-digit code', async () => {
    const user = userEvent.setup();
    const requestSpy = vi
      .spyOn(authService, 'requestPasswordReset')
      .mockResolvedValueOnce({
        status: 'otp_sent',
        email_masked: 'r***t@college.edu',
        expires_in_seconds: 300,
        resend_cooldown_seconds: 1,
        otp_length: 6,
        message: 'If an account with that email exists, a 6-digit verification code has been sent.',
      })
      .mockResolvedValueOnce({
        status: 'otp_sent',
        email_masked: 'r***t@college.edu',
        expires_in_seconds: 300,
        resend_cooldown_seconds: 60,
        otp_length: 6,
        message: 'If an account with that email exists, a 6-digit verification code has been sent.',
      });

    const confirmSpy = vi
      .spyOn(authService, 'confirmPasswordReset')
      .mockRejectedValueOnce(
        new AxiosError('Bad Request', '400', undefined, undefined, {
          status: 400,
          statusText: 'Bad Request',
          headers: {},
          config: { headers: new AxiosHeaders() },
          data: { message: 'Invalid verification code. 4 attempt(s) remaining.' },
        })
      )
      .mockResolvedValueOnce({
        status: 'success',
        message: 'Password has been reset successfully. Please sign in again.',
      });

    renderApp(['/forgot-password']);

    await user.type(screen.getByLabelText(/Email Address/i), 'reset@college.edu');
    await user.click(screen.getByRole('button', { name: /Send Verification Code/i }));

    await waitFor(() => {
      expect(requestSpy).toHaveBeenCalledWith('reset@college.edu');
    });

    expect(
      await screen.findByRole('heading', { level: 1, name: /Verify Code & Reset Password/i })
    ).toBeInTheDocument();
    expect((screen.getByLabelText(/Email Address/i) as HTMLInputElement).value).toBe(
      'reset@college.edu'
    );

    // Wait 1s cooldown and click Resend OTP
    const resendBtn = await screen.findByRole(
      'button',
      { name: /^Resend OTP$/i },
      { timeout: 4000 }
    );
    await user.click(resendBtn);
    await waitFor(() => {
      expect(requestSpy).toHaveBeenCalledTimes(2);
    });

    // Enter wrong OTP first
    const digit1 = screen.getByLabelText('OTP digit 1') as HTMLInputElement;
    fireEvent.paste(digit1, { clipboardData: { getData: () => '111111' } });
    await user.type(screen.getByLabelText(/^New Password$/i), 'NewStrongPass999');
    await user.type(screen.getByLabelText(/Confirm New Password/i), 'NewStrongPass999');
    await user.click(screen.getByRole('button', { name: /Reset Password/i }));

    expect(
      await screen.findByText(/Invalid verification code\. 4 attempt\(s\) remaining/i)
    ).toBeInTheDocument();

    // Enter correct OTP and submit
    fireEvent.paste(digit1, { clipboardData: { getData: () => '654321' } });
    await user.click(screen.getByRole('button', { name: /Reset Password/i }));

    await waitFor(() => {
      expect(confirmSpy).toHaveBeenLastCalledWith({
        email: 'reset@college.edu',
        otp: '654321',
        new_password: 'NewStrongPass999',
        new_password_confirmation: 'NewStrongPass999',
      });
    });

    expect(
      await screen.findByText(/Password reset complete\. Sign in with your new password\./i)
    ).toBeInTheDocument();
  });
});
