import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import * as z from 'zod';
import { AxiosError } from 'axios';
import { Link, useNavigate } from 'react-router-dom';
import { AlertCircle, ArrowRight, KeyRound, MailCheck } from 'lucide-react';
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
import { authService } from '@/services/authService';

const forgotSchema = z.object({
  email: z.string().trim().email('Please enter a valid email address'),
});

type ForgotFormData = z.infer<typeof forgotSchema>;

export function ForgotPasswordPage() {
  const navigate = useNavigate();
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ForgotFormData>({
    resolver: zodResolver(forgotSchema),
  });

  const onSubmit = async (data: ForgotFormData) => {
    setServerError(null);
    const normalizedEmail = data.email.trim().toLowerCase();
    try {
      const res = await authService.requestPasswordReset(normalizedEmail);
      navigate(`/reset-password?email=${encodeURIComponent(normalizedEmail)}`, {
        state: { otpInit: res },
      });
    } catch (err) {
      const axiosErr = err as AxiosError<{ message?: string; detail?: string }>;
      setServerError(
        axiosErr.response?.data?.message ||
          axiosErr.response?.data?.detail ||
          'Unable to send verification code. Please try again.'
      );
    }
  };

  return (
    <div className="container mx-auto px-4 py-12 flex flex-col items-center justify-center max-w-md">
      <div className="flex flex-col items-center gap-2 mb-6 text-center">
        <div className="h-10 w-10 rounded-xl bg-primary flex items-center justify-center text-primary-foreground shadow-sm">
          <KeyRound className="h-5 w-5" />
        </div>
        <h1 className="text-2xl font-bold tracking-tight">Forgot your password?</h1>
        <p className="text-xs text-muted-foreground">
          We will send a 6-digit verification code to your registered email
        </p>
      </div>

      <Card className="w-full shadow-md">
        <CardHeader>
          <CardTitle className="text-lg flex items-center gap-2">
            <MailCheck className="h-4 w-4 text-primary" />
            Email Verification Code
          </CardTitle>
          <CardDescription className="text-xs">
            Enter your account email address to receive a one-time reset OTP.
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

            <Button type="submit" disabled={isSubmitting} className="w-full gap-1.5">
              {isSubmitting ? 'Sending OTP...' : 'Send Verification Code'}
              <ArrowRight className="h-4 w-4" />
            </Button>

            <div className="text-center">
              <Link to="/reset-password" className="text-xs text-primary hover:underline">
                Already have a verification code?
              </Link>
            </div>
          </form>
        </CardContent>
        <CardFooter className="justify-center border-t py-3 text-xs text-muted-foreground">
          Remembered your password?{' '}
          <Link to="/login" className="text-primary font-medium hover:underline ml-1">
            Back to Sign In
          </Link>
        </CardFooter>
      </Card>
    </div>
  );
}
