import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  CalendarClock,
  Coins,
  Compass,
  CreditCard,
  QrCode,
  Sparkles,
  UtensilsCrossed,
} from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { subscriptionPaymentService } from '@/services/subscriptionPaymentService';
import { creditService } from '@/services/creditService';
import { menuPlanService } from '@/services/menuPlanService';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { LoadingSpinner } from '@/components/common/LoadingSpinner';
import type { DailyMenuDetail } from '@/types/menuPlan';

function todayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

export function StudentDashboard() {
  const { user } = useAuth();
  const today = todayIso();

  const { data: subscriptions = [], isLoading: subsLoading } = useQuery({
    queryKey: ['student-home-subscriptions'],
    queryFn: async () => {
      try {
        return await subscriptionPaymentService.listMySubscriptions();
      } catch {
        return [];
      }
    },
    retry: false,
  });

  const { data: wallet, isLoading: walletLoading } = useQuery({
    queryKey: ['student-home-wallet'],
    queryFn: async () => {
      try {
        return await creditService.getMyWallet();
      } catch {
        return null;
      }
    },
    retry: false,
  });

  const { data: upcomingMeals = [], isLoading: upcomingLoading } = useQuery({
    queryKey: ['student-home-upcoming-meals'],
    queryFn: async () => {
      try {
        return await creditService.listUpcomingMeals(7);
      } catch {
        return [];
      }
    },
    retry: false,
  });

  const activeSubs = subscriptions.filter((s) => s.status === 'ACTIVE');
  const subscribedHotelIds = Array.from(new Set(activeSubs.map((s) => s.hotel_id)));
  const hotelNamesById = Object.fromEntries(
    activeSubs.map((s) => [s.hotel_id, s.hotel_name || 'Partner Hotel'])
  );

  const { data: todaysMenusByHotel = [], isLoading: menusLoading } = useQuery({
    queryKey: ['student-home-todays-menus', today, subscribedHotelIds.join(',')],
    queryFn: async () => {
      const results = await Promise.all(
        subscribedHotelIds.map(async (hid) => {
          try {
            const menus = await menuPlanService.browsePublicMenus(hid, {
              start_date: today,
              end_date: today,
            });
            return { hotelId: hid, hotelName: hotelNamesById[hid], menus };
          } catch {
            return { hotelId: hid, hotelName: hotelNamesById[hid], menus: [] as DailyMenuDetail[] };
          }
        })
      );
      return results;
    },
    enabled: subscribedHotelIds.length > 0,
    retry: false,
  });

  const firstName = (user?.full_name || 'Student').trim().split(/\s+/)[0];
  const remainingCredits =
    wallet?.total_available_credits ??
    activeSubs.reduce((sum, s) => sum + Math.max(0, s.meals_remaining), 0);

  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      {/* Welcome Banner + Quick QR Action */}
      <div className="rounded-2xl border bg-gradient-to-br from-primary/10 via-card to-card p-5 sm:p-6 flex flex-col md:flex-row md:items-center justify-between gap-4 shadow-sm">
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="outline" className="text-primary border-primary/30 gap-1">
              <Sparkles className="h-3 w-3" />
              Student Dashboard
            </Badge>
            <span className="text-xs font-mono text-muted-foreground">{today}</span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight">
            Welcome back, {firstName}!
          </h1>
          <p className="text-xs sm:text-sm text-muted-foreground max-w-xl">
            Manage your meal passes, check today&apos;s campus menus, track remaining credits, and scan counter QR codes in seconds.
          </p>
        </div>

        <div className="flex flex-col sm:flex-row gap-2.5 shrink-0">
          <Link to="/student/scanner" className="w-full sm:w-auto">
            <Button size="lg" className="w-full sm:w-auto gap-2 shadow-sm">
              <QrCode className="h-4 w-4" />
              Quick Scan QR
            </Button>
          </Link>
          <Link to="/student/explore" className="w-full sm:w-auto">
            <Button size="lg" variant="outline" className="w-full sm:w-auto gap-2">
              <Compass className="h-4 w-4" />
              Explore Hotels
            </Button>
          </Link>
        </div>
      </div>

      {/* KPI Strip */}
      <div className="grid gap-4 grid-cols-1 sm:grid-cols-3">
        <Card className="border-primary/30 bg-primary/5">
          <CardHeader className="pb-2 flex flex-row items-center justify-between space-y-0">
            <CardDescription className="text-xs font-medium">Remaining Meal Credits</CardDescription>
            <Coins className="h-4 w-4 text-primary" />
          </CardHeader>
          <CardContent className="space-y-1">
            <div className="text-3xl font-extrabold text-primary">
              {walletLoading && subsLoading ? '—' : remainingCredits}
            </div>
            <Link to="/student/wallet" className="text-xs text-primary hover:underline font-medium">
              Open Meal Wallet &rarr;
            </Link>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2 flex flex-row items-center justify-between space-y-0">
            <CardDescription className="text-xs font-medium">Active Subscriptions</CardDescription>
            <CreditCard className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent className="space-y-1">
            <div className="text-3xl font-extrabold">{subsLoading ? '—' : activeSubs.length}</div>
            <Link
              to="/student/subscriptions"
              className="text-xs text-primary hover:underline font-medium"
            >
              View All Passes &rarr;
            </Link>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2 flex flex-row items-center justify-between space-y-0">
            <CardDescription className="text-xs font-medium">Upcoming Eligible Meals</CardDescription>
            <CalendarClock className="h-4 w-4 text-muted-foreground" />
          </CardHeader>
          <CardContent className="space-y-1">
            <div className="text-3xl font-extrabold">
              {upcomingLoading ? '—' : upcomingMeals.filter((m) => m.status !== 'CANCELLED').length}
            </div>
            <Link to="/student/menus" className="text-xs text-primary hover:underline font-medium">
              Manage My Meals &rarr;
            </Link>
          </CardContent>
        </Card>
      </div>

      {/* Active Subscriptions */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-bold tracking-tight">Active Subscriptions</h2>
          <Link to="/student/subscriptions" className="text-xs text-primary hover:underline font-medium">
            See all
          </Link>
        </div>

        {subsLoading ? (
          <div className="py-6 flex justify-center">
            <LoadingSpinner />
          </div>
        ) : activeSubs.length === 0 ? (
          <Card className="p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div className="space-y-1">
              <p className="font-semibold text-sm">No active meal subscriptions yet</p>
              <p className="text-xs text-muted-foreground">
                Explore approved partner hotels near campus, compare meal plans, and subscribe online.
              </p>
            </div>
            <Link to="/student/explore">
              <Button size="sm" className="gap-1.5">
                <Compass className="h-4 w-4" />
                Explore Hotels
              </Button>
            </Link>
          </Card>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {activeSubs.map((sub) => {
              const planName =
                typeof sub.plan_snapshot?.name === 'string'
                  ? sub.plan_snapshot.name
                  : 'Meal Subscription';
              return (
                <Card key={sub.id} className="border-primary/20">
                  <CardHeader className="pb-2 flex flex-row items-start justify-between gap-2">
                    <div>
                      <CardTitle className="text-base">{planName}</CardTitle>
                      <CardDescription className="text-xs">
                        {sub.hotel_name || 'Partner Hotel'}
                      </CardDescription>
                    </div>
                    <Badge variant="outline" className="text-emerald-700 border-emerald-500/30 bg-emerald-500/10">
                      {sub.status}
                    </Badge>
                  </CardHeader>
                  <CardContent className="space-y-3 text-xs">
                    <div className="flex justify-between border-b pb-2">
                      <span className="text-muted-foreground">Remaining Meals</span>
                      <strong className="font-mono text-sm">
                        {sub.meals_remaining} / {sub.total_credits}
                      </strong>
                    </div>
                    <div className="flex justify-between text-muted-foreground">
                      <span>Valid Thru</span>
                      <span className="font-mono text-foreground">{sub.ends_at.slice(0, 10)}</span>
                    </div>
                    <div className="flex gap-2 pt-1">
                      <Link to="/student/scanner" className="flex-1">
                        <Button size="sm" className="w-full gap-1.5">
                          <QrCode className="h-3.5 w-3.5" />
                          Scan Counter QR
                        </Button>
                      </Link>
                      <Link to="/student/menus">
                        <Button size="sm" variant="outline">
                          Today&apos;s Menu
                        </Button>
                      </Link>
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        )}
      </section>

      {/* Today's Menu & Upcoming Meals */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader className="pb-3">
            <div className="flex items-center justify-between">
              <CardTitle className="text-base flex items-center gap-2">
                <UtensilsCrossed className="h-4 w-4 text-primary" />
                Today&apos;s Menu
              </CardTitle>
              <Link to="/student/menus" className="text-xs text-primary hover:underline font-medium">
                Full Schedule
              </Link>
            </div>
            <CardDescription className="text-xs">
              Live menus published today across your subscribed hotels
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            {menusLoading ? (
              <LoadingSpinner size={20} />
            ) : todaysMenusByHotel.every((h) => h.menus.length === 0) ? (
              <p className="text-muted-foreground py-4 text-center">
                No daily menus published for today yet at your subscribed hotels.
              </p>
            ) : (
              todaysMenusByHotel.map((group) =>
                group.menus.map((menu) => (
                  <div key={menu.id} className="p-3 rounded-lg border bg-muted/20 space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-sm">
                        {group.hotelName} · {menu.meal_type.replace(/_/g, ' ')}
                      </span>
                      <Badge variant="outline" className="text-[10px]">
                        {menu.menu_date}
                      </Badge>
                    </div>
                    {menu.items.length > 0 ? (
                      <div className="flex flex-wrap gap-1.5">
                        {menu.items.map((item) => (
                          <Badge
                            key={item.id}
                            variant="secondary"
                            className="text-[11px] font-normal"
                          >
                            {item.item_name}
                          </Badge>
                        ))}
                      </div>
                    ) : (
                      <p className="text-muted-foreground">{menu.items_summary}</p>
                    )}
                  </div>
                ))
              )
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-3">
            <div className="flex items-center justify-between">
              <CardTitle className="text-base flex items-center gap-2">
                <CalendarClock className="h-4 w-4 text-primary" />
                Upcoming Meals
              </CardTitle>
              <Link to="/student/menus" className="text-xs text-primary hover:underline font-medium">
                Select / Cancel
              </Link>
            </div>
            <CardDescription className="text-xs">
              Next scheduled service windows with hotel-local deadlines
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5 text-xs">
            {upcomingLoading ? (
              <LoadingSpinner size={20} />
            ) : upcomingMeals.length === 0 ? (
              <p className="text-muted-foreground py-4 text-center">
                No upcoming scheduled meal slots found for the next 7 days.
              </p>
            ) : (
              upcomingMeals.slice(0, 5).map((slot) => (
                <div
                  key={`${slot.subscription_id}-${slot.meal_date}-${slot.meal_type}`}
                  className="p-3 rounded-lg border flex items-center justify-between gap-3"
                >
                  <div className="min-w-0 space-y-0.5">
                    <p className="font-semibold truncate">
                      {slot.hotel_name} · {slot.meal_type.replace(/_/g, ' ')}
                    </p>
                    <p className="text-muted-foreground font-mono text-[11px]">
                      {slot.meal_date} ({slot.service_start}–{slot.service_end}) &bull; Cancel before{' '}
                      {slot.deadline_local_display}
                    </p>
                  </div>
                  <Badge variant="outline" className="shrink-0 text-[10px]">
                    {slot.status}
                  </Badge>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
