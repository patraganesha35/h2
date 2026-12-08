import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import * as z from 'zod';
import { AxiosError } from 'axios';
import { useNavigate } from 'react-router-dom';
import { AlertCircle, ArrowRight, Building2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { OperatingHoursEditor } from '@/components/hotel/OperatingHoursEditor';
import { createDefaultOperatingHours, type OperatingHoursMap } from '@/types/hotel';
import { hotelService } from '@/services/hotelService';
import { useAuth } from '@/context/AuthContext';

const onboardSchema = z.object({
  name: z.string().trim().min(2, 'Hotel name is required'),
  owner_name: z.string().trim().min(2, 'Owner name is required'),
  owner_email: z.string().trim().email('Valid owner email is required'),
  owner_phone: z.string().trim().min(10, 'Valid owner phone is required'),
  phone_number: z.string().trim().min(10, 'Valid hotel phone is required'),
  email: z.string().trim().email('Valid hotel email is required'),
  address_line: z.string().trim().min(5, 'Full street address is required'),
  city: z.string().trim().min(2, 'City is required'),
  state: z.string().trim().min(2, 'State is required'),
  pin_code: z.string().trim().min(4, 'PIN code is required'),
  description: z.string().trim().min(10, 'Description must be at least 10 characters'),
  logo_url: z.string().optional(),
  images_text: z.string().optional(),
});

type OnboardFormData = z.infer<typeof onboardSchema>;

export function HotelOnboardingPage() {
  const { user, refreshUser, setActiveHotelId } = useAuth();
  const navigate = useNavigate();
  const [operatingHours, setOperatingHours] = useState<OperatingHoursMap>(
    createDefaultOperatingHours
  );
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<OnboardFormData>({
    resolver: zodResolver(onboardSchema),
    defaultValues: {
      owner_name: user?.full_name || '',
      owner_email: user?.email || '',
      owner_phone: user?.phone_number || '',
      logo_url: '',
      images_text: '',
    },
  });

  const onSubmit = async (data: OnboardFormData) => {
    setServerError(null);
    try {
      const images = (data.images_text || '')
        .split(/[\n,]+/)
        .map((s) => s.trim())
        .filter(Boolean);

      const created = await hotelService.onboardHotel({
        name: data.name,
        owner_name: data.owner_name,
        owner_email: data.owner_email,
        owner_phone: data.owner_phone,
        phone_number: data.phone_number,
        email: data.email,
        address_line: data.address_line,
        city: data.city,
        state: data.state,
        pin_code: data.pin_code,
        description: data.description,
        logo_url: data.logo_url?.trim() || null,
        images,
        operating_hours: operatingHours,
      });
      await refreshUser();
      setActiveHotelId(created.id);
      navigate('/hotel', { replace: true });
    } catch (err) {
      const axiosErr = err as AxiosError<{ message?: string }>;
      setServerError(
        axiosErr.response?.data?.message || 'Unable to submit hotel onboarding application.'
      );
    }
  };

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div className="flex items-center gap-3">
        <div className="h-10 w-10 rounded-xl bg-primary/10 text-primary flex items-center justify-center">
          <Building2 className="h-5 w-5" />
        </div>
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Partner Hotel Onboarding</h1>
          <p className="text-xs text-muted-foreground">
            Submitted hotels begin in PENDING status and become publicly bookable only after Super Admin approval.
          </p>
        </div>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Hotel &amp; Owner Information</CardTitle>
          <CardDescription className="text-xs">
            Provide verified contact, location, media, and weekly operating hours.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit(onSubmit)} className="space-y-6" noValidate>
            {serverError && (
              <div
                role="alert"
                className="p-3 rounded-lg bg-destructive/10 border border-destructive/30 text-xs text-destructive flex items-center gap-2"
              >
                <AlertCircle className="h-4 w-4 shrink-0" />
                <span>{serverError}</span>
              </div>
            )}

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5 sm:col-span-2">
                <Label htmlFor="name">Hotel / Mess Name</Label>
                <Input id="name" placeholder="Annapurna Campus Mess" {...register('name')} />
                {errors.name && <p className="text-xs text-destructive">{errors.name.message}</p>}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="owner_name">Owner Full Name</Label>
                <Input id="owner_name" {...register('owner_name')} />
                {errors.owner_name && (
                  <p className="text-xs text-destructive">{errors.owner_name.message}</p>
                )}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="owner_email">Owner Email</Label>
                <Input id="owner_email" type="email" {...register('owner_email')} />
                {errors.owner_email && (
                  <p className="text-xs text-destructive">{errors.owner_email.message}</p>
                )}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="owner_phone">Owner Phone</Label>
                <Input id="owner_phone" {...register('owner_phone')} />
                {errors.owner_phone && (
                  <p className="text-xs text-destructive">{errors.owner_phone.message}</p>
                )}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="phone_number">Hotel Counter Phone</Label>
                <Input id="phone_number" placeholder="+919876543210" {...register('phone_number')} />
                {errors.phone_number && (
                  <p className="text-xs text-destructive">{errors.phone_number.message}</p>
                )}
              </div>

              <div className="space-y-1.5 sm:col-span-2">
                <Label htmlFor="email">Hotel Contact Email</Label>
                <Input id="email" type="email" placeholder="contact@annapurna.in" {...register('email')} />
                {errors.email && <p className="text-xs text-destructive">{errors.email.message}</p>}
              </div>

              <div className="space-y-1.5 sm:col-span-2">
                <Label htmlFor="address_line">Full Address</Label>
                <Input id="address_line" placeholder="Plot 12, Campus Road, Sector 4" {...register('address_line')} />
                {errors.address_line && (
                  <p className="text-xs text-destructive">{errors.address_line.message}</p>
                )}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="city">City</Label>
                <Input id="city" placeholder="Pune" {...register('city')} />
                {errors.city && <p className="text-xs text-destructive">{errors.city.message}</p>}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="state">State</Label>
                <Input id="state" placeholder="Maharashtra" {...register('state')} />
                {errors.state && <p className="text-xs text-destructive">{errors.state.message}</p>}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="pin_code">PIN Code</Label>
                <Input id="pin_code" placeholder="411001" {...register('pin_code')} />
                {errors.pin_code && (
                  <p className="text-xs text-destructive">{errors.pin_code.message}</p>
                )}
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="logo_url">Logo URL (optional)</Label>
                <Input id="logo_url" placeholder="https://example.com/logo.png" {...register('logo_url')} />
              </div>

              <div className="space-y-1.5 sm:col-span-2">
                <Label htmlFor="images_text">Gallery Image URLs (comma-separated, optional)</Label>
                <Input
                  id="images_text"
                  placeholder="https://example.com/hall1.jpg, https://example.com/hall2.jpg"
                  {...register('images_text')}
                />
              </div>

              <div className="space-y-1.5 sm:col-span-2">
                <Label htmlFor="description">Hotel Description</Label>
                <textarea
                  id="description"
                  rows={3}
                  placeholder="Hygienic North & South Indian student meals served daily..."
                  className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  {...register('description')}
                />
                {errors.description && (
                  <p className="text-xs text-destructive">{errors.description.message}</p>
                )}
              </div>
            </div>

            <div className="space-y-2">
              <Label>Operating Hours</Label>
              <OperatingHoursEditor value={operatingHours} onChange={setOperatingHours} />
            </div>

            <Button type="submit" disabled={isSubmitting} className="w-full gap-1.5">
              {isSubmitting ? 'Submitting Application...' : 'Submit Hotel for Approval'}
              <ArrowRight className="h-4 w-4" />
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
