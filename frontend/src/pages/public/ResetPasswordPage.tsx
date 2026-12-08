import { useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import * as z from 'zod';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  KeyRound,
  MailCheck,
  RefreshCw,
} from 'lucide-react';
import { AxiosError } from 'axios';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { OtpInput } from '@/components/auth/OtpInput';
import { authService } from '@/services/authService';
import type { PasswordResetOtpInitResponse } from '@/types/auth';

const resetSchema = z
  .object({
    email: z.string().trim().email('Please enter a valid email address'),
    new_password: z
      .string()
      .min(8, 'Password must be at least 8 characters')
      .max(128, 'Password must not exceed 128 characters')
      .regex(/[A-Za-z]/, 'Password must include at least one letter')
      .regex(/\d/, 'Password must include at least one number'),
    new_password_confirmation: z.string(),
  })
  .refine((data) => data.new_password === data.new_password_confirmation, {
    message: 'Passwords do not match',
    path: ['new_password_confirmation'],
  });

type ResetFormData = z.infer<typeof resetSchema>;

export function ResetPasswordPage() {
  const [searchParams] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();

  const initialOtpInit = (location.state as { otpInit?: PasswordResetOtpInitResponse } | null)
    ?.otpInit;
  const initialEmail = searchParams.get('email')?.trim() || '';

  const [otpValue, setOtpValue] = useState('');
  const [otpError, setOtpError] = useState<string | null>(null);
  const [otpInfo, setOtpInfo] = useState<string | null>(initialOtpInit?.message || null);
  const [serverError, setServerError] = useState<string | null>(null);
  const [isResending, setIsResending] = useState(false);
  const [cooldownSeconds, setCooldownSeconds] = useState(
    initialOtpInit ? (initialOtpInit.resend_cooldown_seconds ?? 60) : 0
  );

  useEffect(() => {
    if (cooldownSeconds <= 0) return;
    const timer = window.setInterval(() => {
      setCooldownSeconds((prev) => (prev <= 1 ? 0 : prev - 1));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [cooldownSeconds]);

  const {
    register,
    handleSubmit,
    getValues,
    formState: { errors, isSubmitting },
  } = useForm<ResetFormData>({
    resolver: zodResolver(resetSchema),
    defaultValues: {
      email: initialEmail,
      new_password: '',
      new_password_confirmation: '',
    },
  });

  const handleResendOtp = async () => {
    const email = getValues('email').trim().toLowerCase();
    if (!email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      setServerError('Please enter a valid email address before requesting a new code.');
      return;
    }
    if (cooldownSeconds > 0 || isResending) return;

    setServerError(null);
    setOtpError(null);
    setOtpInfo(null);
    setIsResending(true);
    try {
      const res = await authService.requestPasswordReset(email);
      setOtpValue('');
      setCooldownSeconds(res.resend_cooldown_seconds ?? 60);
      setOtpInfo('A new 6-digit verification code has been sent to your email.');
    } catch (err) {
      const axiosErr = err as AxiosError<{ message?: string; detail?: string }>;
      setServerError(
        axiosErr.response?.data?.message ||
          axiosErr.response?.data?.detail ||
          'Unable to resend verification code right now.'
      );
    } finally {
      setIsResending(false);
    }
  };

  const onSubmit = async (data: ResetFormData) => {
    setServerError(null);
    setOtpError(null);

    if (!/^\d{6}$/.test(otpValue)) {
      setOtpError('Please enter all 6 numeric digits of your verification code.');
      return;
    }

    try {
      await authService.confirmPasswordReset({
        email: data.email.trim().toLowerCase(),
        otp: otpValue,
        new_password: data.new_password,
        new_password_confirmation: data.new_password_confirmation,
      });
      navigate('/login?reset=1', { replace: true });
    } catch (err) {
      const axiosErr = err as AxiosError<{ message?: string; detail?: string }>;
      setServerError(
        axiosErr.response?.data?.message ||
          axiosErr.response?.data?.detail ||
          'Unable to reset password. Check your verification code and try again.'
      );
    }
  };

  return (
    <div className="container mx-auto px-4 py-12 flex flex-col items-center justify-center max-w-md">
      <div className="flex flex-col items-center gap-2 mb-6 text-center">
        <div className="h-10 w-10 rounded-xl bg-primary flex items-center justify-center text-primary-foreground shadow-sm">
          <KeyRound className="h-5 w-5" />
        </div>
        <h1 className="text-2xl font-bold tracking-tight">Verify Code & Reset Password</h1>
        <p className="text-xs text-muted-foreground">
          Enter the 6-digit OTP sent to your email and choose a new password
        </p>
      </div>

      <Card className="w-full shadow-md">
        <CardHeader>
          <CardTitle className="text-lg flex items-center gap-2">
            <MailCheck className="h-4 w-4 text-primary" />
            Set New Password
          </CardTitle>
          <CardDescription className="text-xs">
            Completing password reset updates your credentials and revokes all active sessions.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
            {otpInfo && (
              <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-700 dark:text-emerald-300 flex items-start gap-2">
                <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5" />
                <span>{otpInfo}</span>
              </div>
            )}

            {serverError && (
              <div
                role="alert"
                className="p-3 rounded-lg bg-destructive/10 border border-destructive/30 text-xs text-destructive flex items-center gap-2"
              >
                <AlertCircle className="h-4 w-4 shrink-0" />
                <span>{serverError}</span>
              </div>
            )}

            <div className="space-y-1.5">
              <Label htmlFor="email">Email Address</Label>
              <Input
                id="email"
                type="email"
                placeholder="name@example.com"
                autoComplete="email"
                {...register('email')}
              />
              {errors.email && (
                <p className="text-xs text-destructive flex items-center gap-1">
                  <AlertCircle className="h-3 w-3" />
                  {errors.email.message}
                </p>
              )}
            </div>

            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <Label>6-Digit Verification Code</Label>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={handleResendOtp}
                  disabled={cooldownSeconds > 0 || isResending}
                  className="h-auto px-2 py-1 text-xs gap-1"
                >
                  <RefreshCw className={`h-3 w-3 ${isResending ? 'animate-spin' : ''}`} />
                  {isResending
                    ? 'Sending...'
                    : cooldownSeconds > 0
                      ? `Resend in ${cooldownSeconds}s`
                      : 'Resend OTP'}
                </Button>
              </div>

              <OtpInput
                length={6}
                value={otpValue}
                onChange={(next) => {
                  setOtpValue(next);
                  if (otpError) setOtpError(null);
                }}
                disabled={isSubmitting}
                hasError={Boolean(otpError)}
              />

              {otpError && (
                <p className="text-xs text-destructive flex items-center justify-center gap-1">
                  <AlertCircle className="h-3 w-3" />
                  {otpError}
                </p>
              )}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="new_password">New Password</Label>
              <Input
                id="new_password"
                type="password"
                placeholder="At least 8 characters with letters & numbers"
                autoComplete="new-password"
                {...register('new_password')}
              />
              {errors.new_password && (
                <p className="text-xs text-destructive flex items-center gap-1">
                  <AlertCircle className="h-3 w-3" />
                  {errors.new_password.message}
                </p>
              )}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="new_password_confirmation">Confirm New Password</Label>
              <Input
                id="new_password_confirmation"
                type="password"
                placeholder="Re-enter your new password"
                autoComplete="new-password"
                {...register('new_password_confirmation')}
              />
              {errors.new_password_confirmation && (
                <p className="text-xs text-destructive flex items-center gap-1">
                  <AlertCircle className="h-3 w-3" />
                  {errors.new_password_confirmation.message}
                </p>
              )}
            </div>

            <Button type="submit" disabled={isSubmitting} className="w-full gap-1.5">
              {isSubmitting ? 'Updating password...' : 'Reset Password'}
              <ArrowRight className="h-4 w-4" />
            </Button>
          </form>
        </CardContent>
        <CardFooter className="justify-between border-t py-3 text-xs text-muted-foreground">
          <Link to="/forgot-password" className="text-primary font-medium hover:underline inline-flex items-center gap-1">
            <ArrowLeft className="h-3 w-3" />
            Change email
          </Link>
          <Link to="/login" className="text-primary font-medium hover:underline">
            Back to Sign In
          </Link>
        </CardFooter>
      </Card>
    </div>
  );
}
