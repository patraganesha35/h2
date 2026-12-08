import { useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import * as z from 'zod';
import { AxiosError } from 'axios';
import { Link, useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  MailCheck,
  RefreshCw,
  ShieldCheck,
  UtensilsCrossed,
} from 'lucide-react';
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
import { Badge } from '@/components/ui/badge';
import { OtpInput } from '@/components/auth/OtpInput';
import { useAuth } from '@/context/AuthContext';
import type { RegistrationOtpInitResponse } from '@/types/auth';

const registerSchema = z
  .object({
    full_name: z.string().trim().min(2, 'Full name must be at least 2 characters'),
    email: z.string().trim().email('Please enter a valid email address'),
    phone_number: z
      .string()
      .trim()
      .refine(
        (val) => /^\+?\d{10,15}$/.test(val.replace(/[\s\-().]+/g, '')),
        'Phone number must contain 10 to 15 digits (optional leading +)'
      ),
    account_type: z.enum(['STUDENT', 'HOTEL_OWNER']),
    password: z
      .string()
      .min(8, 'Password must be at least 8 characters')
      .max(128, 'Password must not exceed 128 characters')
      .regex(/[A-Za-z]/, 'Password must include at least one letter')
      .regex(/\d/, 'Password must include at least one number'),
    password_confirmation: z.string(),
    accept_terms: z.boolean().refine((v) => v === true, {
      message: 'You must accept the Terms and Conditions to continue',
    }),
  })
  .refine((data) => data.password === data.password_confirmation, {
    message: 'Passwords do not match',
    path: ['password_confirmation'],
  });

type RegisterFormData = z.infer<typeof registerSchema>;

export function RegisterPage() {
  const { register: registerUser, verifyRegistrationOtp, resendRegistrationOtp } = useAuth();
  const navigate = useNavigate();

  // Registration Step 1 vs Email Verification Step 3 state
  const [serverError, setServerError] = useState<string | null>(null);
  const [pendingEmail, setPendingEmail] = useState<string | null>(null);
  const [otpInit, setOtpInit] = useState<RegistrationOtpInitResponse | null>(null);

  // OTP Verification state
  const [otpValue, setOtpValue] = useState('');
  const [otpError, setOtpError] = useState<string | null>(null);
  const [otpInfo, setOtpInfo] = useState<string | null>(null);
  const [isVerifying, setIsVerifying] = useState(false);
  const [isResending, setIsResending] = useState(false);
  const [cooldownSeconds, setCooldownSeconds] = useState(0);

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
    formState: { errors, isSubmitting },
  } = useForm<RegisterFormData>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      full_name: '',
      email: '',
      phone_number: '',
      account_type: 'STUDENT',
      password: '',
      password_confirmation: '',
      accept_terms: true,
    },
  });

  const onSubmit = async (data: RegisterFormData) => {
    setServerError(null);
    setOtpError(null);
    setOtpInfo(null);
    try {
      const response = await registerUser(data);
      setPendingEmail(data.email.trim().toLowerCase());
      setOtpInit(response);
      setOtpValue('');
      setCooldownSeconds(response.resend_cooldown_seconds ?? 60);
    } catch (err) {
      const axiosErr = err as AxiosError<{ message?: string; detail?: string }>;
      setServerError(
        axiosErr.response?.data?.message ||
          axiosErr.response?.data?.detail ||
          'Registration failed. Please check your details.'
      );
    }
  };

  const handleVerifyOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pendingEmail) return;
    if (!/^\d{6}$/.test(otpValue)) {
      setOtpError('Please enter all 6 numeric digits of your verification code.');
      return;
    }

    setOtpError(null);
    setOtpInfo(null);
    setIsVerifying(true);
    try {
      await verifyRegistrationOtp({ email: pendingEmail, otp: otpValue });
      navigate('/login?registered=1&verified=1', { replace: true });
    } catch (err) {
      const axiosErr = err as AxiosError<{ message?: string; detail?: string }>;
      setOtpError(
        axiosErr.response?.data?.message ||
          axiosErr.response?.data?.detail ||
          'Verification failed. Check the code and try again.'
      );
    } finally {
      setIsVerifying(false);
    }
  };

  const handleResendOtp = async () => {
    if (!pendingEmail || cooldownSeconds > 0 || isResending) return;
    setOtpError(null);
    setOtpInfo(null);
    setIsResending(true);
    try {
      const res = await resendRegistrationOtp({ email: pendingEmail });
      setOtpInit(res);
      setOtpValue('');
      setCooldownSeconds(res.resend_cooldown_seconds ?? 60);
      setOtpInfo('A new 6-digit verification code has been sent to your email.');
    } catch (err) {
      const axiosErr = err as AxiosError<{ message?: string; detail?: string }>;
      setOtpError(
        axiosErr.response?.data?.message ||
          axiosErr.response?.data?.detail ||
          'Unable to resend verification code right now.'
      );
    } finally {
      setIsResending(false);
    }
  };

  const handleChangeEmail = () => {
    setPendingEmail(null);
    setOtpInit(null);
    setOtpValue('');
    setOtpError(null);
    setOtpInfo(null);
    setServerError(null);
  };

  return (
    <div className="container mx-auto px-4 py-10 flex flex-col items-center justify-center max-w-lg">
      <div className="flex flex-col items-center gap-2 mb-6 text-center">
        <div className="h-10 w-10 rounded-xl bg-primary flex items-center justify-center text-primary-foreground shadow-sm">
          <UtensilsCrossed className="h-5 w-5" />
        </div>
        <h1 className="text-2xl font-bold tracking-tight">
          {otpInit ? 'Verify Your Email' : 'Create your MealPass Account'}
        </h1>
        <p className="text-xs text-muted-foreground">
          {otpInit
            ? 'Enter the 6-digit code sent to your inbox to activate your account.'
            : 'Register your identity with verified email OTP, phone number, and Argon2id security'}
        </p>
      </div>

      {!otpInit ? (
        <Card className="w-full shadow-md">
          <CardHeader className="space-y-1">
            <div className="flex items-center justify-between">
              <CardTitle className="text-lg">Account Registration</CardTitle>
              <Badge variant="outline" className="text-[10px] gap-1 text-emerald-600 border-emerald-500/30">
                <ShieldCheck className="h-3 w-3" />
                Email OTP + Argon2id
              </Badge>
            </div>
            <CardDescription className="text-xs">
              Create a MealPass account. We will send a 6-digit verification code before activating your account.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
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
                <Label htmlFor="full_name">Full Name</Label>
                <Input
                  id="full_name"
                  placeholder="Aarav Sharma"
                  autoComplete="name"
                  {...register('full_name')}
                />
                {errors.full_name && (
                  <p className="text-xs text-destructive flex items-center gap-1">
                    <AlertCircle className="h-3 w-3" />
                    {errors.full_name.message}
                  </p>
                )}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="email">Email Address</Label>
                <Input
                  id="email"
                  type="email"
                  placeholder="aarav@college.edu"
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

              <div className="space-y-1.5">
                <Label htmlFor="phone_number">Phone Number</Label>
                <Input
                  id="phone_number"
                  type="tel"
                  placeholder="+919876543210"
                  autoComplete="tel"
                  {...register('phone_number')}
                />
                {errors.phone_number && (
                  <p className="text-xs text-destructive flex items-center gap-1">
                    <AlertCircle className="h-3 w-3" />
                    {errors.phone_number.message}
                  </p>
                )}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="account_type">Account Type</Label>
                <select
                  id="account_type"
                  {...register('account_type')}
                  className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <option value="STUDENT">Student — Browse dining halls &amp; subscribe</option>
                  <option value="HOTEL_OWNER">Hotel Owner — Onboard partner dining hall</option>
                </select>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="password">Password</Label>
                <Input
                  id="password"
                  type="password"
                  placeholder="At least 8 characters with letters & numbers"
                  autoComplete="new-password"
                  {...register('password')}
                />
                {errors.password && (
                  <p className="text-xs text-destructive flex items-center gap-1">
                    <AlertCircle className="h-3 w-3" />
                    {errors.password.message}
                  </p>
                )}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="password_confirmation">Confirm Password</Label>
                <Input
                  id="password_confirmation"
                  type="password"
                  placeholder="Re-enter your password"
                  autoComplete="new-password"
                  {...register('password_confirmation')}
                />
                {errors.password_confirmation && (
                  <p className="text-xs text-destructive flex items-center gap-1">
                    <AlertCircle className="h-3 w-3" />
                    {errors.password_confirmation.message}
                  </p>
                )}
              </div>

              <div className="space-y-1 pt-1">
                <label className="flex items-start gap-2 text-xs text-muted-foreground cursor-pointer">
                  <input
                    id="accept_terms"
                    type="checkbox"
                    className="mt-0.5 h-4 w-4 rounded border-input accent-primary"
                    {...register('accept_terms')}
                  />
                  <span>
                    I accept the MealPass Terms and Conditions and agree to verify my email ownership via 6-digit OTP.
                  </span>
                </label>
                {errors.accept_terms && (
                  <p className="text-xs text-destructive flex items-center gap-1">
                    <AlertCircle className="h-3 w-3" />
                    {errors.accept_terms.message}
                  </p>
                )}
              </div>

              <Button type="submit" disabled={isSubmitting} className="w-full gap-1.5 mt-2">
                {isSubmitting ? 'Sending Verification Code...' : 'Create Account'}
                <ArrowRight className="h-4 w-4" />
              </Button>
            </form>
          </CardContent>
          <CardFooter className="justify-center border-t py-3 text-xs text-muted-foreground">
            Already registered?{' '}
            <Link to="/login" className="text-primary font-medium hover:underline ml-1">
              Sign in
            </Link>
          </CardFooter>
        </Card>
      ) : (
        <Card className="w-full shadow-md border-primary/30">
          <CardHeader className="text-center space-y-2">
            <div className="mx-auto h-11 w-11 rounded-full bg-primary/10 text-primary flex items-center justify-center">
              <MailCheck className="h-5 w-5" />
            </div>
            <CardTitle className="text-lg">Verify Your Email</CardTitle>
            <CardDescription className="text-xs space-y-1">
              <span className="block">We have sent a verification code to your email address.</span>
              <span className="inline-block font-mono font-semibold text-foreground px-2.5 py-0.5 rounded bg-muted">
                {otpInit.email_masked}
              </span>
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            {otpError && (
              <div
                role="alert"
                className="p-3 rounded-lg bg-destructive/10 border border-destructive/30 text-xs text-destructive flex items-center gap-2"
              >
                <AlertCircle className="h-4 w-4 shrink-0" />
                <span>{otpError}</span>
              </div>
            )}
            {otpInfo && (
              <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-700 flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 shrink-0" />
                <span>{otpInfo}</span>
              </div>
            )}

            <form onSubmit={handleVerifyOtp} className="space-y-4">
              <OtpInput
                length={otpInit.otp_length || 6}
                value={otpValue}
                onChange={(next) => {
                  setOtpValue(next);
                  if (otpError) setOtpError(null);
                }}
                disabled={isVerifying}
                hasError={Boolean(otpError)}
              />

              <p className="text-[11px] text-center text-muted-foreground">
                Code expires in {Math.max(1, Math.round((otpInit.expires_in_seconds || 300) / 60))} minutes. Paste or type all 6 digits.
              </p>

              <Button
                type="submit"
                disabled={isVerifying || otpValue.length !== 6}
                className="w-full gap-1.5"
              >
                {isVerifying ? 'Verifying Email...' : 'Verify Email'}
                <ArrowRight className="h-4 w-4" />
              </Button>
            </form>

            <div className="flex flex-col sm:flex-row items-center justify-between gap-2 pt-2 border-t text-xs">
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={cooldownSeconds > 0 || isResending}
                onClick={() => void handleResendOtp()}
                className="w-full sm:w-auto gap-1.5"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${isResending ? 'animate-spin' : ''}`} />
                {cooldownSeconds > 0 ? `Resend OTP in ${cooldownSeconds}s` : 'Resend OTP'}
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={handleChangeEmail}
                className="w-full sm:w-auto gap-1 text-muted-foreground"
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                Change Email
              </Button>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
