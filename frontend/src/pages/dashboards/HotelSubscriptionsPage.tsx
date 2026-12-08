import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { CreditCard, Search, ShieldAlert } from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { hotelDashboardService } from '@/services/hotelDashboardService';
import { DataTable, type DataTableColumn } from '@/components/dashboard/DataTable';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import type { EnrichedHotelSubscription } from '@/types/hotelDashboard';

export function HotelSubscriptionsPage() {
  const { activeMembership } = useAuth();
  const hotelId = activeMembership?.hotel_id;
  const role = activeMembership?.role;
  const canManage = role === 'HOTEL_OWNER' || role === 'HOTEL_MANAGER';

  const [searchInput, setSearchInput] = useState('');
  const [appliedQ, setAppliedQ] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [page, setPage] = useState(1);

  const { data, isLoading, isError } = useQuery({
    queryKey: ['hotel-dashboard-subscriptions', hotelId, appliedQ, statusFilter, page],
    queryFn: () =>
      hotelDashboardService.listSubscriptions(hotelId!, {
        q: appliedQ || undefined,
        status_filter: statusFilter,
        page,
        page_size: 20,
      }),
    enabled: Boolean(hotelId && canManage),
    retry: false,
  });

  if (!hotelId || !canManage) {
    return (
      <Card className="p-8 text-center space-y-2">
        <ShieldAlert className="h-8 w-8 text-amber-600 mx-auto" />
        <h1 className="text-lg font-bold">Manager or Owner Access Required</h1>
        <p className="text-xs text-muted-foreground">
          Full hotel subscription records are restricted to HOTEL_OWNER and HOTEL_MANAGER accounts.
        </p>
      </Card>
    );
  }

  const columns: DataTableColumn<EnrichedHotelSubscription>[] = [
    {
      key: 'student',
      header: 'Student',
      render: (r) => (
        <div>
          <p className="font-semibold">{r.student_name}</p>
          <p className="text-[11px] text-muted-foreground font-mono">{r.student_email}</p>
        </div>
      ),
    },
    {
      key: 'plan',
      header: 'Meal Plan',
      render: (r) => <span className="font-medium">{r.plan_name}</span>,
    },
    {
      key: 'status',
      header: 'Status',
      render: (r) => <Badge variant="outline">{r.status}</Badge>,
    },
    {
      key: 'credits',
      header: 'Credits',
      render: (r) => (
        <span className="font-mono font-semibold">
          {r.meals_remaining} / {r.total_credits}
        </span>
      ),
    },
    {
      key: 'amount',
      header: 'Price',
      render: (r) => <span className="font-mono">₹{(r.amount_paise / 100).toFixed(0)}</span>,
    },
    {
      key: 'validity',
      header: 'Validity',
      render: (r) => (
        <span className="font-mono">
          {r.starts_at.slice(0, 10)} → {r.ends_at.slice(0, 10)}
        </span>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
          <CreditCard className="h-6 w-6 text-primary" />
          Hotel Subscriptions
        </h1>
        <p className="text-sm text-muted-foreground">
          Inspect active, pending-payment, expired, cancelled, and refunded student passes.
        </p>
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          setPage(1);
          setAppliedQ(searchInput.trim());
        }}
        className="grid gap-3 sm:grid-cols-12 p-4 rounded-xl border bg-card"
      >
        <div className="sm:col-span-6 relative">
          <Search className="h-4 w-4 text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2" />
          <Input
            placeholder="Search by student name or email..."
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            className="pl-9"
          />
        </div>
        <div className="sm:col-span-4">
          <select
            aria-label="Filter subscriptions by status"
            value={statusFilter}
            onChange={(e) => {
              setPage(1);
              setStatusFilter(e.target.value);
            }}
            className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
          >
            <option value="ALL">All Statuses</option>
            <option value="ACTIVE">ACTIVE</option>
            <option value="PENDING_PAYMENT">PENDING_PAYMENT</option>
            <option value="EXPIRED">EXPIRED</option>
            <option value="CANCELLED">CANCELLED</option>
            <option value="REFUNDED">REFUNDED</option>
          </select>
        </div>
        <div className="sm:col-span-2">
          <Button type="submit" className="w-full">
            Apply
          </Button>
        </div>
      </form>

      <DataTable
        columns={columns}
        rows={data?.items || []}
        rowKey={(r) => r.id}
        isLoading={isLoading}
        errorMessage={isError ? 'Unable to load hotel subscriptions.' : null}
        emptyTitle="No subscriptions found"
        page={data?.page || 1}
        pages={data?.pages || 1}
        total={data?.total}
        onPageChange={setPage}
      />
    </div>
  );
}
