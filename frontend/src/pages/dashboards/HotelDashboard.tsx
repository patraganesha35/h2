import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useSearchParams } from 'react-router-dom';
import {
  Activity,
  AlertCircle,
  Ban,
  Building2,
  CalendarClock,
  CheckCircle2,
  Clock,
  CreditCard,
  IndianRupee,
  PlusCircle,
  QrCode,
  Save,
  Settings,
  ShieldAlert,
  TrendingUp,
  UserCheck,
  UserPlus,
  Users,
  Utensils,
} from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { hotelService } from '@/services/hotelService';
import { hotelDashboardService } from '@/services/hotelDashboardService';
import { StatCard } from '@/components/dashboard/StatCard';
import { SimpleBarChart } from '@/components/dashboard/SimpleBarChart';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { OperatingHoursEditor } from '@/components/hotel/OperatingHoursEditor';
import {
  createDefaultHotelSettings,
  createDefaultOperatingHours,
  WEEKDAYS,
  type HotelSettings,
  type MealServiceWindow,
  type OperatingHoursMap,
} from '@/types/hotel';

const STATUS_BADGE_STYLES: Record<string, string> = {
  APPROVED: 'bg-emerald-500/10 text-emerald-700 border-emerald-500/30',
  PENDING: 'bg-amber-500/10 text-amber-700 border-amber-500/30',
  REJECTED: 'bg-destructive/10 text-destructive border-destructive/30',
  SUSPENDED: 'bg-destructive/10 text-destructive border-destructive/30',
};

export function HotelDashboard() {
  const { activeMembership } = useAuth();
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const hotelId = activeMembership?.hotel_id;
  const role = activeMembership?.role;
  const isOwner = role === 'HOTEL_OWNER';
  const isManagerOrOwner = role === 'HOTEL_OWNER' || role === 'HOTEL_MANAGER';

  const tabFromUrl = searchParams.get('tab');
  const validTabs = ['overview', 'profile', 'hours', 'staff', 'settings'];
  const initialTab = tabFromUrl && validTabs.includes(tabFromUrl) ? tabFromUrl : 'overview';

  const [activeTab, setActiveTab] = useState(initialTab);

  useEffect(() => {
    const nextTab = searchParams.get('tab');
    if (nextTab && ['overview', 'profile', 'hours', 'staff', 'settings'].includes(nextTab)) {
      setActiveTab(nextTab);
    } else if (!nextTab) {
      setActiveTab('overview');
    }
  }, [searchParams]);

  const handleTabChange = (nextTab: string) => {
    setActiveTab(nextTab);
    if (nextTab === 'overview') {
      setSearchParams({}, { replace: true });
    } else {
      setSearchParams({ tab: nextTab }, { replace: true });
    }
  };
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [activityPage, setActivityPage] = useState(1);

  // Profile form state
  const [profileForm, setProfileForm] = useState({
    name: '',
    description: '',
    phone_number: '',
    email: '',
    address_line: '',
    city: '',
    state: '',
    pin_code: '',
    logo_url: '',
    images_text: '',
  });
  const [hoursState, setHoursState] = useState<OperatingHoursMap>(createDefaultOperatingHours);
  const [settingsState, setSettingsState] = useState<HotelSettings>(createDefaultHotelSettings);

  // Staff invite state
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviteRole, setInviteRole] = useState<'HOTEL_MANAGER' | 'HOTEL_STAFF'>('HOTEL_STAFF');

  const { data: overview } = useQuery({
    queryKey: ['hotel-overview', hotelId],
    queryFn: () => hotelService.getOverview(hotelId!),
    enabled: Boolean(hotelId),
    retry: false,
  });

  const { data: dashboardMetrics, isLoading: metricsLoading } = useQuery({
    queryKey: ['hotel-dashboard-overview', hotelId],
    queryFn: () => hotelDashboardService.getOverviewMetrics(hotelId!),
    enabled: Boolean(hotelId),
    retry: false,
  });

  const { data: ownerSettings } = useQuery({
    queryKey: ['hotel-settings', hotelId],
    queryFn: () => hotelService.getSettings(hotelId!),
    enabled: Boolean(hotelId) && isOwner,
    retry: false,
  });

  const { data: staffList = [] } = useQuery({
    queryKey: ['hotel-staff', hotelId],
    queryFn: () => hotelService.listStaff(hotelId!),
    enabled: Boolean(hotelId) && isManagerOrOwner,
    retry: false,
  });

  const { data: invitations = [] } = useQuery({
    queryKey: ['hotel-invitations', hotelId],
    queryFn: () => hotelService.listInvitations(hotelId!),
    enabled: Boolean(hotelId) && isOwner,
    retry: false,
  });

  const { data: activityPageData } = useQuery({
    queryKey: ['hotel-activity', hotelId, activityPage],
    queryFn: () => hotelService.listStaffActivity(hotelId!, activityPage, 10),
    enabled: Boolean(hotelId) && isOwner,
    retry: false,
  });

  useEffect(() => {
    if (overview?.hotel) {
      const h = overview.hotel;
      setProfileForm({
        name: h.name || '',
        description: h.description || '',
        phone_number: h.phone_number || '',
        email: h.email || '',
        address_line: h.address_line || '',
        city: h.city || '',
        state: h.state || '',
        pin_code: h.pin_code || '',
        logo_url: h.logo_url || '',
        images_text: (h.images || []).join(', '),
      });
      if (h.operating_hours && Object.keys(h.operating_hours).length > 0) {
        setHoursState(h.operating_hours);
      }
    }
  }, [overview]);

  useEffect(() => {
    if (ownerSettings) {
      const defaults = createDefaultHotelSettings();
      setSettingsState({
        ...defaults,
        ...ownerSettings,
        meal_service_windows: {
          ...defaults.meal_service_windows,
          ...(ownerSettings.meal_service_windows || {}),
        },
      });
    }
  }, [ownerSettings]);

  const invalidateHotel = () => {
    void queryClient.invalidateQueries({ queryKey: ['hotel-overview', hotelId] });
    void queryClient.invalidateQueries({ queryKey: ['hotel-staff', hotelId] });
    void queryClient.invalidateQueries({ queryKey: ['hotel-invitations', hotelId] });
    void queryClient.invalidateQueries({ queryKey: ['hotel-activity', hotelId] });
    void queryClient.invalidateQueries({ queryKey: ['hotel-settings', hotelId] });
  };

  const profileMutation = useMutation({
    mutationFn: () =>
      hotelService.updateProfile(hotelId!, {
        name: profileForm.name,
        description: profileForm.description,
        phone_number: profileForm.phone_number || undefined,
        email: profileForm.email || undefined,
        address_line: profileForm.address_line || undefined,
        city: profileForm.city || undefined,
        state: profileForm.state || undefined,
        pin_code: profileForm.pin_code || undefined,
        logo_url: profileForm.logo_url || null,
        images: profileForm.images_text
          .split(/[\n,]+/)
          .map((s) => s.trim())
          .filter(Boolean),
      }),
    onSuccess: () => {
      setErrorMsg(null);
      setFeedback('Hotel profile updated.');
      invalidateHotel();
    },
    onError: () => setErrorMsg('Failed to update hotel profile.'),
  });

  const hoursMutation = useMutation({
    mutationFn: () => hotelService.updateOperatingHours(hotelId!, hoursState),
    onSuccess: () => {
      setErrorMsg(null);
      setFeedback('Operating hours saved.');
      invalidateHotel();
    },
    onError: () => setErrorMsg('Failed to update operating hours.'),
  });

  const settingsMutation = useMutation({
    mutationFn: () => hotelService.updateSettings(hotelId!, settingsState),
    onSuccess: () => {
      setErrorMsg(null);
      setFeedback('Owner hotel settings saved.');
      invalidateHotel();
    },
    onError: () => setErrorMsg('Failed to update hotel settings.'),
  });

  const inviteMutation = useMutation({
    mutationFn: () =>
      hotelService.inviteStaff(hotelId!, {
        email: inviteEmail,
        role: inviteRole,
      }),
    onSuccess: () => {
      setErrorMsg(null);
      setInviteEmail('');
      setFeedback('Staff invitation processed.');
      invalidateHotel();
    },
    onError: () => setErrorMsg('Unable to invite staff member.'),
  });

  const staffUpdateMutation = useMutation({
    mutationFn: (vars: {
      membershipId: string;
      role?: 'HOTEL_MANAGER' | 'HOTEL_STAFF';
      is_active?: boolean;
    }) =>
      hotelService.updateStaff(hotelId!, vars.membershipId, {
        role: vars.role,
        is_active: vars.is_active,
      }),
    onSuccess: () => {
      setErrorMsg(null);
      setFeedback('Staff membership updated.');
      invalidateHotel();
    },
    onError: () => setErrorMsg('Unable to update staff membership.'),
  });

  const dashboardHeading =
    role === 'HOTEL_OWNER'
      ? 'Hotel Owner Dashboard'
      : role === 'HOTEL_MANAGER'
      ? 'Hotel Manager Dashboard'
      : 'Hotel Staff Workspace';

  if (!activeMembership || !hotelId) {
    return (
      <Card className="p-8 text-center space-y-4">
        <Building2 className="h-10 w-10 text-primary mx-auto" />
        <h1 className="text-xl font-bold">No Active Hotel Workspace</h1>
        <p className="text-sm text-muted-foreground max-w-md mx-auto">
          Submit a hotel onboarding application to manage your mess profile, staff, and meal plans.
        </p>
        <Link to="/hotels/onboard">
          <Button className="gap-1.5">
            <PlusCircle className="h-4 w-4" />
            Onboard a Hotel
          </Button>
        </Link>
      </Card>
    );
  }

  const hotelStatus = overview?.hotel.status ?? activeMembership.hotel_status ?? 'PENDING';

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-bold tracking-tight">{dashboardHeading}</h1>
            <Badge
              variant="outline"
              className={STATUS_BADGE_STYLES[hotelStatus] || 'border-muted'}
            >
              {hotelStatus}
            </Badge>
          </div>
          <p className="text-xs text-muted-foreground mt-1">
            {overview?.hotel.name || activeMembership.hotel_name} &bull;{' '}
            {overview?.hotel.is_publicly_bookable
              ? 'Approved & publicly discoverable to students'
              : 'Not publicly bookable until Super Admin approval'}
          </p>
        </div>

        <Link to="/hotels/onboard">
          <Button variant="outline" size="sm" className="gap-1.5">
            <PlusCircle className="h-3.5 w-3.5" />
            Onboard Another Hotel
          </Button>
        </Link>
      </div>

      {feedback && (
        <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-700 flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{feedback}</span>
        </div>
      )}
      {errorMsg && (
        <div className="p-3 rounded-lg bg-destructive/10 border border-destructive/30 text-xs text-destructive flex items-center gap-2">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      <Tabs value={activeTab} onValueChange={handleTabChange}>
        <TabsList className="flex flex-wrap h-auto gap-1">
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="profile">Hotel Profile</TabsTrigger>
          <TabsTrigger value="hours">Operating Hours</TabsTrigger>
          <TabsTrigger value="staff">Staff Management</TabsTrigger>
          <TabsTrigger value="settings">Hotel Settings</TabsTrigger>
        </TabsList>

        {/* Overview Tab */}
        <TabsContent value="overview" className="space-y-6 pt-2">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard
              title="Total Active Students"
              value={
                dashboardMetrics?.total_active_students ?? overview?.active_student_count ?? 0
              }
              subtitle="Students with active hotel plans"
              icon={Users}
              tone="primary"
            />
            <StatCard
              title="Today's Expected Meals"
              value={dashboardMetrics?.todays_expected_meals ?? 0}
              subtitle={
                dashboardMetrics
                  ? `Service date ${dashboardMetrics.service_date}`
                  : metricsLoading
                    ? 'Loading today schedule...'
                    : 'Scheduled for today'
              }
              icon={Utensils}
            />
            <StatCard
              title="Today's Checked-In"
              value={dashboardMetrics?.todays_checked_in ?? 0}
              subtitle="Verified via permanent hotel QR"
              icon={UserCheck}
              tone="success"
            />
            <StatCard
              title="Cancelled Meals"
              value={dashboardMetrics?.cancelled_meals ?? 0}
              subtitle="Today's pre-deadline cancellations"
              icon={Ban}
            />
            <StatCard
              title="Pending Arrivals"
              value={dashboardMetrics?.pending_arrivals ?? 0}
              subtitle="Expected minus checked-in"
              icon={Clock}
              tone="warning"
            />
            <StatCard
              title="Monthly Revenue"
              value={
                isOwner
                  ? dashboardMetrics?.monthly_revenue_paise != null
                    ? `₹${(dashboardMetrics.monthly_revenue_paise / 100).toLocaleString('en-IN', {
                        minimumFractionDigits: 2,
                        maximumFractionDigits: 2,
                      })}`
                    : '₹0.00'
                  : 'Restricted'
              }
              subtitle={isOwner ? 'Captured payments this month' : 'Owner access only'}
              icon={IndianRupee}
              tone="primary"
            />
            <StatCard
              title="Active Subscriptions"
              value={
                dashboardMetrics?.active_subscriptions ??
                overview?.active_subscriptions_count ??
                0
              }
              subtitle={`${overview?.published_meal_plans_count ?? 0} published plans`}
              icon={CreditCard}
            />
            <StatCard
              title="Expiring Subscriptions"
              value={dashboardMetrics?.expiring_subscriptions ?? 0}
              subtitle="Expiring within 7 days"
              icon={CalendarClock}
              tone={(dashboardMetrics?.expiring_subscriptions ?? 0) > 0 ? 'warning' : 'default'}
            />
          </div>

          <div className="grid gap-6 lg:grid-cols-5">
            <Card className="lg:col-span-3">
              <CardHeader className="pb-2">
                <CardTitle className="text-base flex items-center gap-2">
                  <TrendingUp className="h-4 w-4 text-primary" />
                  7-Day Meal Service &amp; Attendance Trend
                </CardTitle>
                <CardDescription className="text-xs">
                  Expected active meal selections vs verified QR check-ins and cancellations.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <SimpleBarChart
                  title="Daily Attendance & Meal Activity"
                  data={(dashboardMetrics?.daily_trend ?? []).map((pt) => ({
                    label: pt.service_date.slice(5),
                    primary: pt.expected_meals,
                    secondary: pt.checked_in,
                    tertiary: pt.cancelled,
                  }))}
                  primaryLabel="Expected Meals"
                  secondaryLabel="Checked-In"
                  tertiaryLabel="Cancelled"
                  emptyText="No 7-day trend recorded yet."
                />
              </CardContent>
            </Card>

            <Card className="lg:col-span-2">
              <CardHeader className="pb-2">
                <CardTitle className="text-base flex items-center gap-2">
                  <CalendarClock className="h-4 w-4 text-amber-600" />
                  Expiring Soon (Next 7 Days)
                </CardTitle>
                <CardDescription className="text-xs">
                  Active student subscriptions approaching validity end.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-2">
                {(dashboardMetrics?.expiring_soon_items ?? []).length === 0 ? (
                  <p className="text-xs text-muted-foreground py-6 text-center">
                    No subscriptions expiring in the next 7 days.
                  </p>
                ) : (
                  (dashboardMetrics?.expiring_soon_items ?? []).slice(0, 5).map((item) => (
                    <div
                      key={item.subscription_id}
                      className="flex items-center justify-between gap-2 p-2.5 rounded-lg border text-xs"
                    >
                      <div className="min-w-0">
                        <p className="font-semibold truncate">{item.student_name}</p>
                        <p className="text-[11px] text-muted-foreground truncate">
                          {item.plan_name} · {item.meals_remaining} credits left
                        </p>
                      </div>
                      <Badge variant="outline" className="shrink-0 text-amber-700 border-amber-500/40">
                        {item.days_remaining}d left
                      </Badge>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Hotel Workspace Summary &amp; Permanent QR</CardTitle>
              <CardDescription className="text-xs">
                Students scan your single permanent hotel QR code at the counter after your hotel is approved.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 text-xs">
              <div className="space-y-1">
                <p className="font-semibold">
                  Lifecycle Status: <span className="font-mono">{hotelStatus}</span> · Active Staff:{' '}
                  <span>{overview?.active_staff_count ?? 1}</span>
                </p>
                {overview?.hotel.rejection_reason && (
                  <p className="text-destructive">
                    Governance Note: {overview.hotel.rejection_reason}
                  </p>
                )}
                <p className="text-muted-foreground">
                  {overview?.hotel.address_line || 'Complete your address & operating hours in the Hotel Profile tab.'}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant="outline" className="gap-1.5">
                  <QrCode className="h-3.5 w-3.5 text-primary" />
                  Tenant Isolated (RLS Ready)
                </Badge>
                {isOwner && (
                  <Link to="/hotel/attendance">
                    <Button size="sm" variant="outline" className="h-7 text-xs gap-1.5">
                      <QrCode className="h-3.5 w-3.5" />
                      Manage Permanent QR
                    </Button>
                  </Link>
                )}
              </div>
            </CardContent>
          </Card>
        </TabsContent>

        {/* Profile Tab */}
        <TabsContent value="profile" className="pt-2">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Edit Hotel Details &amp; Profile</CardTitle>
              <CardDescription className="text-xs">
                {isManagerOrOwner
                  ? 'Update address, contact details, description, logo, and gallery images.'
                  : 'Read-only view. Only hotel owners or managers can edit profile details.'}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5 sm:col-span-2">
                  <Label htmlFor="prof-name">Hotel Name</Label>
                  <Input
                    id="prof-name"
                    disabled={!isManagerOrOwner}
                    value={profileForm.name}
                    onChange={(e) => setProfileForm({ ...profileForm, name: e.target.value })}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="prof-phone">Phone Number</Label>
                  <Input
                    id="prof-phone"
                    disabled={!isManagerOrOwner}
                    value={profileForm.phone_number}
                    onChange={(e) =>
                      setProfileForm({ ...profileForm, phone_number: e.target.value })
                    }
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="prof-email">Contact Email</Label>
                  <Input
                    id="prof-email"
                    disabled={!isManagerOrOwner}
                    value={profileForm.email}
                    onChange={(e) => setProfileForm({ ...profileForm, email: e.target.value })}
                  />
                </div>
                <div className="space-y-1.5 sm:col-span-2">
                  <Label htmlFor="prof-address">Full Address</Label>
                  <Input
                    id="prof-address"
                    disabled={!isManagerOrOwner}
                    value={profileForm.address_line}
                    onChange={(e) =>
                      setProfileForm({ ...profileForm, address_line: e.target.value })
                    }
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="prof-city">City</Label>
                  <Input
                    id="prof-city"
                    disabled={!isManagerOrOwner}
                    value={profileForm.city}
                    onChange={(e) => setProfileForm({ ...profileForm, city: e.target.value })}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="prof-state">State</Label>
                  <Input
                    id="prof-state"
                    disabled={!isManagerOrOwner}
                    value={profileForm.state}
                    onChange={(e) => setProfileForm({ ...profileForm, state: e.target.value })}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="prof-pin">PIN Code</Label>
                  <Input
                    id="prof-pin"
                    disabled={!isManagerOrOwner}
                    value={profileForm.pin_code}
                    onChange={(e) => setProfileForm({ ...profileForm, pin_code: e.target.value })}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="prof-logo">Logo URL</Label>
                  <Input
                    id="prof-logo"
                    disabled={!isManagerOrOwner}
                    value={profileForm.logo_url}
                    onChange={(e) => setProfileForm({ ...profileForm, logo_url: e.target.value })}
                  />
                </div>
                <div className="space-y-1.5 sm:col-span-2">
                  <Label htmlFor="prof-images">Gallery Image URLs (comma-separated)</Label>
                  <Input
                    id="prof-images"
                    disabled={!isManagerOrOwner}
                    value={profileForm.images_text}
                    onChange={(e) =>
                      setProfileForm({ ...profileForm, images_text: e.target.value })
                    }
                  />
                </div>
                <div className="space-y-1.5 sm:col-span-2">
                  <Label htmlFor="prof-desc">Description</Label>
                  <textarea
                    id="prof-desc"
                    rows={3}
                    disabled={!isManagerOrOwner}
                    value={profileForm.description}
                    onChange={(e) =>
                      setProfileForm({ ...profileForm, description: e.target.value })
                    }
                    className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                  />
                </div>
              </div>
              {isManagerOrOwner && (
                <Button
                  onClick={() => profileMutation.mutate()}
                  disabled={profileMutation.isPending}
                  className="gap-1.5"
                >
                  <Save className="h-4 w-4" />
                  {profileMutation.isPending ? 'Saving...' : 'Save Profile'}
                </Button>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        {/* Operating Hours Tab */}
        <TabsContent value="hours" className="pt-2">
          <Card>
            <CardHeader>
              <CardTitle className="text-base flex items-center gap-2">
                <Clock className="h-4 w-4 text-primary" />
                Operating Hours
              </CardTitle>
              <CardDescription className="text-xs">
                Students see these dining hours on your public discovery profile.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <OperatingHoursEditor
                value={hoursState}
                onChange={setHoursState}
                disabled={!isManagerOrOwner}
              />
              {isManagerOrOwner && (
                <Button
                  onClick={() => hoursMutation.mutate()}
                  disabled={hoursMutation.isPending}
                  className="gap-1.5"
                >
                  <Save className="h-4 w-4" />
                  {hoursMutation.isPending ? 'Saving Hours...' : 'Save Operating Hours'}
                </Button>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        {/* Staff Management Tab */}
        <TabsContent value="staff" className="space-y-6 pt-2">
          {isOwner && (
            <Card>
              <CardHeader>
                <CardTitle className="text-base flex items-center gap-2">
                  <UserPlus className="h-4 w-4 text-primary" />
                  Invite Manager or Staff
                </CardTitle>
                <CardDescription className="text-xs">
                  Existing users are assigned immediately; new emails receive a pending invitation fulfilled upon signup.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <div className="flex flex-col sm:flex-row gap-3">
                  <Input
                    type="email"
                    placeholder="staff@mealpass.edu"
                    value={inviteEmail}
                    onChange={(e) => setInviteEmail(e.target.value)}
                    className="flex-1"
                  />
                  <select
                    aria-label="Invite role"
                    value={inviteRole}
                    onChange={(e) =>
                      setInviteRole(e.target.value as 'HOTEL_MANAGER' | 'HOTEL_STAFF')
                    }
                    className="h-10 rounded-md border border-input bg-background px-3 text-sm"
                  >
                    <option value="HOTEL_STAFF">HOTEL_STAFF</option>
                    <option value="HOTEL_MANAGER">HOTEL_MANAGER</option>
                  </select>
                  <Button
                    onClick={() => inviteMutation.mutate()}
                    disabled={!inviteEmail.trim() || inviteMutation.isPending}
                  >
                    {inviteMutation.isPending ? 'Sending...' : 'Send Invite'}
                  </Button>
                </div>
              </CardContent>
            </Card>
          )}

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Staff Roster</CardTitle>
              <CardDescription className="text-xs">
                Manage hotel manager and staff roles for this property only.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2.5 text-xs">
              {!isManagerOrOwner ? (
                <p className="text-muted-foreground">
                  Staff roster management is restricted to hotel owners and managers.
                </p>
              ) : staffList.length === 0 ? (
                <p className="text-muted-foreground">No staff members assigned yet.</p>
              ) : (
                staffList.map((member) => {
                  const isOwnerRow = member.role === 'HOTEL_OWNER';
                  return (
                    <div
                      key={member.id}
                      className="p-3 rounded-lg border flex flex-col sm:flex-row sm:items-center justify-between gap-2"
                    >
                      <div>
                        <p className="font-semibold">
                          {member.user_full_name || member.user_email}{' '}
                          {!member.is_active && (
                            <Badge variant="outline" className="ml-1 text-destructive">
                              Inactive
                            </Badge>
                          )}
                        </p>
                        <p className="text-muted-foreground font-mono text-[11px]">
                          {member.user_email}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <Badge variant="secondary">{member.role}</Badge>
                        {isOwner && !isOwnerRow && (
                          <>
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() =>
                                staffUpdateMutation.mutate({
                                  membershipId: member.id,
                                  role:
                                    member.role === 'HOTEL_MANAGER'
                                      ? 'HOTEL_STAFF'
                                      : 'HOTEL_MANAGER',
                                })
                              }
                            >
                              Switch to{' '}
                              {member.role === 'HOTEL_MANAGER' ? 'Staff' : 'Manager'}
                            </Button>
                            <Button
                              size="sm"
                              variant={member.is_active ? 'destructive' : 'outline'}
                              onClick={() =>
                                staffUpdateMutation.mutate({
                                  membershipId: member.id,
                                  is_active: !member.is_active,
                                })
                              }
                            >
                              {member.is_active ? 'Deactivate' : 'Reactivate'}
                            </Button>
                          </>
                        )}
                      </div>
                    </div>
                  );
                })
              )}

              {isOwner && invitations.length > 0 && (
                <div className="pt-4 border-t space-y-2">
                  <p className="font-semibold text-muted-foreground uppercase tracking-wider text-[10px]">
                    Recent Invitations
                  </p>
                  {invitations.map((inv) => (
                    <div key={inv.id} className="flex justify-between py-1 text-xs">
                      <span className="font-mono">{inv.email}</span>
                      <span className="text-muted-foreground">
                        {inv.role} &bull; {inv.status}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          {isOwner && (
            <Card>
              <CardHeader>
                <CardTitle className="text-base flex items-center gap-2">
                  <Activity className="h-4 w-4 text-primary" />
                  Staff &amp; Tenant Activity Log
                </CardTitle>
                <CardDescription className="text-xs">
                  Audited actions scoped exclusively to this hotel.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                {!activityPageData || activityPageData.items.length === 0 ? (
                  <p className="text-muted-foreground">No audit log events recorded yet.</p>
                ) : (
                  <>
                    {activityPageData.items.map((log) => (
                      <div key={log.id} className="p-2.5 rounded-lg border bg-muted/20 flex justify-between gap-2">
                        <div>
                          <p className="font-mono font-semibold">{log.action}</p>
                          <p className="text-muted-foreground">
                            Actor: {log.actor_email || 'system'} &bull; {log.resource_type}
                          </p>
                        </div>
                        <span className="text-[11px] text-muted-foreground whitespace-nowrap">
                          {new Date(log.created_at).toLocaleString()}
                        </span>
                      </div>
                    ))}
                    {activityPageData.pages > 1 && (
                      <div className="flex justify-end gap-2 pt-2">
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={activityPage <= 1}
                          onClick={() => setActivityPage((p) => Math.max(1, p - 1))}
                        >
                          Previous
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={activityPage >= activityPageData.pages}
                          onClick={() => setActivityPage((p) => p + 1)}
                        >
                          Next
                        </Button>
                      </div>
                    )}
                  </>
                )}
              </CardContent>
            </Card>
          )}
        </TabsContent>

        {/* Owner-Only Settings Tab */}
        <TabsContent value="settings" className="pt-2">
          <Card>
            <CardHeader>
              <CardTitle className="text-base flex items-center gap-2">
                <Settings className="h-4 w-4 text-primary" />
                Hotel Settings &amp; Payout Configuration
              </CardTitle>
              <CardDescription className="text-xs">
                Strictly restricted to the HOTEL_OWNER role. Staff and managers receive 403 Forbidden.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {!isOwner ? (
                <div className="p-4 rounded-lg border bg-amber-500/10 border-amber-500/30 text-xs text-amber-800 flex items-center gap-2">
                  <ShieldAlert className="h-4 w-4 shrink-0" />
                  <span>
                    Owner-only payment and configuration settings are restricted to HOTEL_OWNER accounts.
                  </span>
                </div>
              ) : (
                <>
                  <div className="grid gap-4 sm:grid-cols-2">
                    <div className="space-y-1.5">
                      <Label htmlFor="set-label">Payout Account Label</Label>
                      <Input
                        id="set-label"
                        value={settingsState.payout_account_label}
                        onChange={(e) =>
                          setSettingsState({
                            ...settingsState,
                            payout_account_label: e.target.value,
                          })
                        }
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="set-upi">Payout UPI / Bank Reference</Label>
                      <Input
                        id="set-upi"
                        value={settingsState.payout_upi_or_bank}
                        onChange={(e) =>
                          setSettingsState({
                            ...settingsState,
                            payout_upi_or_bank: e.target.value,
                          })
                        }
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="set-tz">Hotel Local Timezone</Label>
                      <select
                        id="set-tz"
                        value={settingsState.timezone || 'Asia/Kolkata'}
                        onChange={(e) =>
                          setSettingsState({
                            ...settingsState,
                            timezone: e.target.value,
                          })
                        }
                        className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                      >
                        <option value="Asia/Kolkata">Asia/Kolkata (IST)</option>
                        <option value="UTC">UTC</option>
                        <option value="Asia/Dubai">Asia/Dubai (GST)</option>
                        <option value="Europe/London">Europe/London</option>
                        <option value="America/New_York">America/New_York</option>
                      </select>
                    </div>
                  </div>

                  {/* Cancellation Deadlines by Meal Type */}
                  <div className="space-y-2 pt-2 border-t">
                    <Label className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                      Cancellation Deadlines &amp; Service Windows (Hotel Local Time)
                    </Label>
                    <div className="grid gap-3 sm:grid-cols-2">
                      {Object.entries(
                        settingsState.meal_service_windows ||
                          createDefaultHotelSettings().meal_service_windows ||
                          {}
                      ).map(([mealCode, win]) => {
                        const updateWindow = (patch: Partial<MealServiceWindow>) => {
                          setSettingsState({
                            ...settingsState,
                            meal_service_windows: {
                              ...(settingsState.meal_service_windows || {}),
                              [mealCode]: { ...win, ...patch },
                            },
                          });
                        };
                        return (
                          <div key={mealCode} className="p-3 rounded-lg border space-y-2 text-xs">
                            <p className="font-semibold">{mealCode}</p>
                            <div className="grid grid-cols-3 gap-2">
                              <div>
                                <Label className="text-[10px]">Start</Label>
                                <Input
                                  type="time"
                                  value={win.service_start}
                                  onChange={(e) => updateWindow({ service_start: e.target.value })}
                                />
                              </div>
                              <div>
                                <Label className="text-[10px]">End</Label>
                                <Input
                                  type="time"
                                  value={win.service_end}
                                  onChange={(e) => updateWindow({ service_end: e.target.value })}
                                />
                              </div>
                              <div>
                                <Label className="text-[10px]">Cutoff (hrs before)</Label>
                                <Input
                                  type="number"
                                  min={0}
                                  max={48}
                                  aria-label={`${mealCode} cutoff hours`}
                                  value={win.deadline_hours_before}
                                  onChange={(e) =>
                                    updateWindow({
                                      deadline_hours_before: Number(e.target.value) || 0,
                                    })
                                  }
                                />
                              </div>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>

                  {/* Credit Expiry, Rollover & Validity Policy */}
                  <div className="grid gap-4 sm:grid-cols-2 pt-2 border-t text-xs">
                    <div className="space-y-1.5">
                      <Label htmlFor="set-expiry">Default Credit Expiry Policy</Label>
                      <select
                        id="set-expiry"
                        value={settingsState.default_credit_expiry_policy || 'EXPIRE_ON_END'}
                        onChange={(e) =>
                          setSettingsState({
                            ...settingsState,
                            default_credit_expiry_policy: e.target.value as any,
                          })
                        }
                        className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                      >
                        <option value="EXPIRE_ON_END">Expire on Subscription End</option>
                        <option value="EXPIRE_AFTER_GRACE_DAYS">Expire After Grace Days</option>
                        <option value="CARRY_FORWARD_LIMITED">Carry Forward Limited</option>
                      </select>
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="set-grace">Credit Grace Period (Days)</Label>
                      <Input
                        id="set-grace"
                        type="number"
                        min={0}
                        max={90}
                        value={settingsState.default_credit_grace_days ?? 0}
                        onChange={(e) =>
                          setSettingsState({
                            ...settingsState,
                            default_credit_grace_days: Number(e.target.value) || 0,
                          })
                        }
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="set-rollover">Credit Rollover Policy</Label>
                      <select
                        id="set-rollover"
                        value={settingsState.default_rollover_policy || 'NO_ROLLOVER'}
                        onChange={(e) =>
                          setSettingsState({
                            ...settingsState,
                            default_rollover_policy: e.target.value as any,
                          })
                        }
                        className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                      >
                        <option value="NO_ROLLOVER">No Rollover</option>
                        <option value="PARTIAL_ROLLOVER">Partial Rollover (Capped)</option>
                        <option value="FULL_ROLLOVER">Full Rollover</option>
                      </select>
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="set-max-rollover">Max Rollover Credits</Label>
                      <Input
                        id="set-max-rollover"
                        type="number"
                        min={0}
                        max={365}
                        value={settingsState.default_max_rollover_credits ?? 0}
                        onChange={(e) =>
                          setSettingsState({
                            ...settingsState,
                            default_max_rollover_credits: Number(e.target.value) || 0,
                          })
                        }
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="set-min-val">Min Subscription Validity (Days)</Label>
                      <Input
                        id="set-min-val"
                        type="number"
                        min={1}
                        max={365}
                        value={settingsState.min_subscription_validity_days ?? 1}
                        onChange={(e) =>
                          setSettingsState({
                            ...settingsState,
                            min_subscription_validity_days: Number(e.target.value) || 1,
                          })
                        }
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="set-max-val">Max Subscription Validity (Days)</Label>
                      <Input
                        id="set-max-val"
                        type="number"
                        min={1}
                        max={365}
                        value={settingsState.max_subscription_validity_days ?? 365}
                        onChange={(e) =>
                          setSettingsState({
                            ...settingsState,
                            max_subscription_validity_days: Number(e.target.value) || 365,
                          })
                        }
                      />
                    </div>
                  </div>

                  {/* Eligible Service Days */}
                  <div className="space-y-1.5 text-xs">
                    <Label className="text-xs">Hotel Service Days</Label>
                    <div className="flex flex-wrap gap-2">
                      {WEEKDAYS.map((day) => {
                        const activeDays = settingsState.service_days || [...WEEKDAYS];
                        const checked = activeDays.includes(day);
                        return (
                          <label
                            key={day}
                            className="flex items-center gap-1.5 px-2.5 py-1 rounded border cursor-pointer capitalize"
                          >
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={(e) => {
                                const next = e.target.checked
                                  ? [...activeDays, day]
                                  : activeDays.filter((d) => d !== day);
                                if (next.length > 0) {
                                  setSettingsState({ ...settingsState, service_days: next });
                                }
                              }}
                            />
                            <span>{day.slice(0, 3)}</span>
                          </label>
                        );
                      })}
                    </div>
                  </div>

                  <div className="flex flex-col gap-2 text-xs">
                    <label className="flex items-center gap-2 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={settingsState.auto_accept_subscribers}
                        onChange={(e) =>
                          setSettingsState({
                            ...settingsState,
                            auto_accept_subscribers: e.target.checked,
                          })
                        }
                      />
                      <span>Automatically accept new student meal plan subscriptions</span>
                    </label>
                    <label className="flex items-center gap-2 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={settingsState.notifications_enabled}
                        onChange={(e) =>
                          setSettingsState({
                            ...settingsState,
                            notifications_enabled: e.target.checked,
                          })
                        }
                      />
                      <span>Enable settlement &amp; daily attendance notifications</span>
                    </label>
                  </div>

                  <Button
                    onClick={() => settingsMutation.mutate()}
                    disabled={settingsMutation.isPending}
                    className="gap-1.5"
                  >
                    <Save className="h-4 w-4" />
                    {settingsMutation.isPending ? 'Saving...' : 'Save Owner Settings'}
                  </Button>
                </>
              )}
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}
