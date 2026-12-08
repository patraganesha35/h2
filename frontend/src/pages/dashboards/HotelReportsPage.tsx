import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  BarChart3,
  Coins,
  CreditCard,
  Download,
  ShieldAlert,
  TrendingUp,
  UtensilsCrossed,
} from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { hotelDashboardService } from '@/services/hotelDashboardService';
import { StatCard } from '@/components/dashboard/StatCard';
import { SimpleBarChart } from '@/components/dashboard/SimpleBarChart';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { LoadingSpinner } from '@/components/common/LoadingSpinner';

export function HotelReportsPage() {
  const { activeMembership } = useAuth();
  const hotelId = activeMembership?.hotel_id;
  const isOwner = activeMembership?.role === 'HOTEL_OWNER';

  const [reportDate, setReportDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [reportMonth, setReportMonth] = useState(() => new Date().toISOString().slice(0, 7));

  const { data: reports, isLoading, isError } = useQuery({
    queryKey: ['hotel-comprehensive-reports', hotelId, reportDate, reportMonth],
    queryFn: () =>
      hotelDashboardService.getComprehensiveReports(hotelId!, {
        target_date: reportDate || undefined,
        month: reportMonth || undefined,
      }),
    enabled: Boolean(hotelId && isOwner),
    retry: false,
  });

  const handleDownloadReports = async (format: 'csv' | 'excel') => {
    if (!hotelId) return;
    const blob = await hotelDashboardService.exportComprehensiveReports(hotelId, {
      target_date: reportDate || undefined,
      month: reportMonth || undefined,
      format,
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download =
      format === 'excel'
        ? `mealpass-reports-${reportMonth}.xls`
        : `mealpass-reports-${reportMonth}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (!hotelId || !isOwner) {
    return (
      <Card className="p-8 text-center space-y-2">
        <ShieldAlert className="h-8 w-8 text-amber-600 mx-auto" />
        <h1 className="text-lg font-bold">Owner-Only Analytics &amp; Reports</h1>
        <p className="text-xs text-muted-foreground">
          Financial, attendance, subscription, and credit audit reports are restricted to HOTEL_OWNER accounts.
        </p>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <BarChart3 className="h-6 w-6 text-primary" />
            Hotel Reports &amp; Analytics
          </h1>
          <p className="text-sm text-muted-foreground">
            Real-time daily attendance, monthly attendance, meal consumption, subscription, payment, and credit ledger reports.
          </p>
        </div>
        <div className="flex flex-wrap items-end gap-2">
          <div className="space-y-1">
            <Label htmlFor="rep-date" className="text-[11px]">
              Daily Report Date
            </Label>
            <Input
              id="rep-date"
              type="date"
              value={reportDate}
              onChange={(e) => setReportDate(e.target.value)}
              className="w-40"
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="rep-month" className="text-[11px]">
              Monthly Report
            </Label>
            <Input
              id="rep-month"
              type="month"
              value={reportMonth}
              onChange={(e) => setReportMonth(e.target.value)}
              className="w-40"
            />
          </div>
          <Button
            size="sm"
            variant="outline"
            onClick={() => void handleDownloadReports('csv')}
            className="gap-1.5"
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV
          </Button>
          <Button
            size="sm"
            variant="outline"
            onClick={() => void handleDownloadReports('excel')}
            className="gap-1.5"
          >
            <Download className="h-3.5 w-3.5" />
            Export Excel
          </Button>
        </div>
      </div>

      {isLoading ? (
        <div className="py-12 flex justify-center">
          <LoadingSpinner size={32} />
        </div>
      ) : isError || !reports ? (
        <Card className="p-6 text-xs text-destructive">Failed to load analytics reports.</Card>
      ) : (
        <>
          {/* Payment & Credit Financial Summary */}
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard
              title="Net Payment Revenue"
              value={`₹${(reports.payments.net_revenue_paise / 100).toFixed(0)}`}
              subtitle={`Online ₹${(reports.payments.online_captured_paise / 100).toFixed(0)} • Offline ₹${(reports.payments.manual_offline_paise / 100).toFixed(0)}`}
              icon={TrendingUp}
              tone="success"
            />
            <StatCard
              title="Active / Total Subscriptions"
              value={`${reports.subscriptions.active_count} / ${reports.subscriptions.total_subscriptions}`}
              subtitle={`${reports.subscriptions.expiring_within_7_days} expiring within 7d`}
              icon={CreditCard}
              tone="primary"
            />
            <StatCard
              title="Credits Consumed vs Issued"
              value={`${reports.credits.total_consumed} / ${reports.credits.total_initial_issued}`}
              subtitle={`Outstanding balance: ${reports.credits.total_outstanding_balance}`}
              icon={Coins}
            />
            <StatCard
              title="Meal Services Checked-In"
              value={reports.daily_attendance.reduce((acc, r) => acc + r.checked_in_count, 0)}
              subtitle={`Report date: ${reports.report_date}`}
              icon={UtensilsCrossed}
            />
          </div>

          {/* Charts */}
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">
                  Daily Attendance Report ({reports.report_date})
                </CardTitle>
                <CardDescription className="text-xs">
                  Expected vs Checked-In vs Cancelled per meal service.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <SimpleBarChart
                  title="Meal Breakdown"
                  primaryLabel="Expected"
                  secondaryLabel="Checked-In"
                  tertiaryLabel="Cancelled"
                  data={reports.daily_attendance.map((r) => ({
                    label: r.meal_type,
                    primary: r.expected_meals,
                    secondary: r.checked_in_count,
                    tertiary: r.cancelled_count,
                  }))}
                />
                <div className="space-y-1.5 text-xs">
                  {reports.daily_attendance.map((row) => (
                    <div
                      key={row.meal_type}
                      className="flex items-center justify-between p-2 rounded border font-mono"
                    >
                      <span className="font-semibold">{row.meal_type}</span>
                      <span>
                        {row.checked_in_count}/{row.expected_meals} ({row.attendance_rate_pct}%)
                      </span>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-base">
                  Monthly Attendance Report ({reports.report_month})
                </CardTitle>
                <CardDescription className="text-xs">
                  Daily check-in volume and cancellations across the selected month.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <SimpleBarChart
                  title="Daily Check-Ins vs Cancellations"
                  primaryLabel="Checked-In"
                  tertiaryLabel="Cancelled"
                  emptyText="No attendance or cancellation activity recorded in this month."
                  data={reports.monthly_attendance.map((d) => ({
                    label: d.service_date.slice(5),
                    primary: d.checked_in_count,
                    tertiary: d.cancelled_count,
                  }))}
                />
              </CardContent>
            </Card>
          </div>

          {/* Detailed Subscription, Payment, Credit & Consumption Breakdown Cards */}
          <div className="grid gap-6 md:grid-cols-3 text-xs">
            <Card>
              <CardHeader>
                <CardTitle className="text-sm">Meal Consumption Report</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 font-mono">
                {reports.meal_consumption.map((m) => (
                  <div key={m.meal_type} className="flex justify-between border-b pb-1.5">
                    <span>{m.meal_type}</span>
                    <span>
                      Consumed {m.consumed_credits} &bull; Cancelled {m.cancelled_meals}
                    </span>
                  </div>
                ))}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-sm">Subscription &amp; Payment Report</CardTitle>
              </CardHeader>
              <CardContent className="space-y-1.5 font-mono">
                <div className="flex justify-between">
                  <span>Active / Pending</span>
                  <strong>
                    {reports.subscriptions.active_count} / {reports.subscriptions.pending_payment_count}
                  </strong>
                </div>
                <div className="flex justify-between">
                  <span>Expired / Cancelled / Refunded</span>
                  <strong>
                    {reports.subscriptions.expired_count} / {reports.subscriptions.cancelled_count} /{' '}
                    {reports.subscriptions.refunded_count}
                  </strong>
                </div>
                <div className="flex justify-between border-t pt-1.5">
                  <span>Gross Collected</span>
                  <strong>₹{(reports.payments.gross_collected_paise / 100).toFixed(0)}</strong>
                </div>
                <div className="flex justify-between">
                  <span>Refunded ({reports.payments.failed_attempts_count} failed)</span>
                  <strong className="text-destructive">
                    ₹{(reports.payments.refunded_paise / 100).toFixed(0)}
                  </strong>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-sm">Credit Ledger Summary Report</CardTitle>
              </CardHeader>
              <CardContent className="space-y-1.5 font-mono">
                <div className="flex justify-between">
                  <span>Credit Accounts</span>
                  <strong>{reports.credits.total_accounts}</strong>
                </div>
                <div className="flex justify-between">
                  <span>Initial Issued</span>
                  <strong>+{reports.credits.total_initial_issued}</strong>
                </div>
                <div className="flex justify-between">
                  <span>Consumed / Expired</span>
                  <strong>
                    -{reports.credits.total_consumed} / -{reports.credits.total_expired}
                  </strong>
                </div>
                <div className="flex justify-between border-t pt-1.5">
                  <span>Rollover / Outstanding</span>
                  <strong className="text-primary">
                    {reports.credits.total_rollover_preserved} /{' '}
                    {reports.credits.total_outstanding_balance}
                  </strong>
                </div>
              </CardContent>
            </Card>
          </div>

          {/* Phase 10 Extended Weekly Consumption, Unused Credits & Cancellation Stats */}
          {(reports.weekly_meal_consumption ||
            reports.unused_meal_credits ||
            reports.cancellation_statistics) && (
            <div className="grid gap-6 md:grid-cols-3 text-xs">
              <Card>
                <CardHeader>
                  <CardTitle className="text-sm">Weekly Meal Consumption (7d)</CardTitle>
                </CardHeader>
                <CardContent className="space-y-1.5 font-mono">
                  {!reports.weekly_meal_consumption ||
                  reports.weekly_meal_consumption.length === 0 ? (
                    <p className="text-muted-foreground">No weekly consumption logged yet.</p>
                  ) : (
                    reports.weekly_meal_consumption.slice(0, 8).map((w) => (
                      <div key={`${w.week_date}-${w.meal_type}`} className="flex justify-between border-b pb-1">
                        <span>
                          {w.week_date.slice(5)} {w.meal_type}
                        </span>
                        <span>
                          Consumed {w.consumed_credits} &bull; Cancelled {w.cancelled_meals}
                        </span>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle className="text-sm">Unused Meal Credits</CardTitle>
                </CardHeader>
                <CardContent className="space-y-1.5 font-mono">
                  <div className="flex justify-between">
                    <span>Active Credit Accounts</span>
                    <strong>{reports.unused_meal_credits?.total_active_accounts ?? 0}</strong>
                  </div>
                  <div className="flex justify-between">
                    <span>Available Unused Credits</span>
                    <strong className="text-primary">
                      {reports.unused_meal_credits?.total_unused_credits ?? 0}
                    </strong>
                  </div>
                  <div className="flex justify-between">
                    <span>Reserved / Rollover</span>
                    <strong>
                      {reports.unused_meal_credits?.total_reserved_credits ?? 0} /{' '}
                      {reports.unused_meal_credits?.total_rollover_credits ?? 0}
                    </strong>
                  </div>
                  <div className="flex justify-between border-t pt-1.5">
                    <span>Expiring Within 7 Days</span>
                    <strong className="text-amber-700">
                      {reports.unused_meal_credits?.expiring_unused_credits_7d ?? 0}
                    </strong>
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle className="text-sm">Cancellation Statistics</CardTitle>
                </CardHeader>
                <CardContent className="space-y-1.5 font-mono">
                  <div className="flex justify-between">
                    <span>Total Cancellations ({reports.report_month})</span>
                    <strong>{reports.cancellation_statistics?.total_cancellations ?? 0}</strong>
                  </div>
                  <div className="flex justify-between">
                    <span>Total Credits Restored</span>
                    <strong className="text-emerald-700">
                      +{reports.cancellation_statistics?.total_credits_restored ?? 0}
                    </strong>
                  </div>
                  <div className="flex justify-between">
                    <span>Cancellation Rate</span>
                    <strong>{reports.cancellation_statistics?.cancellation_rate_pct ?? 0}%</strong>
                  </div>
                </CardContent>
              </Card>
            </div>
          )}
        </>
      )}
    </div>
  );
}
