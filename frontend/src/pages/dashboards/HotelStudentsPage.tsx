import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { CalendarCheck, Coins, CreditCard, Search, UserCheck, Users, X } from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { hotelDashboardService } from '@/services/hotelDashboardService';
import { DataTable, type DataTableColumn } from '@/components/dashboard/DataTable';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { LoadingSpinner } from '@/components/common/LoadingSpinner';
import type { HotelStudentRow } from '@/types/hotelDashboard';

export function HotelStudentsPage() {
  const { activeMembership } = useAuth();
  const hotelId = activeMembership?.hotel_id;
  const isOwner = activeMembership?.role === 'HOTEL_OWNER';

  const [searchInput, setSearchInput] = useState('');
  const [appliedQuery, setAppliedQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | 'active' | 'expiring' | 'inactive'>('all');
  const [page, setPage] = useState(1);
  const [selectedUserId, setSelectedUserId] = useState<string | null>(null);

  const { data, isLoading, isError } = useQuery({
    queryKey: ['hotel-dashboard-students', hotelId, appliedQuery, statusFilter, page],
    queryFn: () =>
      hotelDashboardService.listStudents(hotelId!, {
        q: appliedQuery || undefined,
        status_filter: statusFilter,
        page,
        page_size: 15,
      }),
    enabled: Boolean(hotelId),
    retry: false,
  });

  const { data: detail, isLoading: detailLoading } = useQuery({
    queryKey: ['hotel-dashboard-student-detail', hotelId, selectedUserId],
    queryFn: () => hotelDashboardService.getStudentDetail(hotelId!, selectedUserId!),
    enabled: Boolean(hotelId && selectedUserId),
    retry: false,
  });

  if (!hotelId) {
    return (
      <Card className="p-8 text-center text-sm text-muted-foreground">
        Select an active hotel workspace to view enrolled students.
      </Card>
    );
  }

  const columns: DataTableColumn<HotelStudentRow>[] = [
    {
      key: 'student',
      header: 'Student',
      render: (row) => (
        <div>
          <p className="font-semibold text-foreground">{row.full_name}</p>
          <p className="text-[11px] text-muted-foreground font-mono">{row.email}</p>
        </div>
      ),
    },
    {
      key: 'phone',
      header: 'Phone',
      render: (row) => <span className="font-mono">{row.phone_number || '—'}</span>,
    },
    {
      key: 'subs',
      header: 'Subscriptions',
      render: (row) => (
        <div className="flex items-center gap-1.5">
          <Badge variant="outline">
            {row.active_subscriptions} active / {row.total_subscriptions}
          </Badge>
          {row.latest_subscription_status && (
            <Badge variant="secondary" className="text-[10px]">
              {row.latest_subscription_status}
            </Badge>
          )}
        </div>
      ),
    },
    {
      key: 'credits',
      header: 'Available Credits',
      render: (row) => <strong className="text-primary">{row.available_credits}</strong>,
    },
    {
      key: 'action',
      header: 'Profile',
      render: (row) => (
        <Button
          size="sm"
          variant="outline"
          onClick={(e) => {
            e.stopPropagation();
            setSelectedUserId(row.user_id);
          }}
        >
          View History
        </Button>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
          <Users className="h-6 w-6 text-primary" />
          Student Directory &amp; Member Profiles
        </h1>
        <p className="text-sm text-muted-foreground">
          Search enrolled students, filter by subscription status, and inspect full subscription, credit, and attendance history.
        </p>
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          setPage(1);
          setAppliedQuery(searchInput.trim());
        }}
        className="grid gap-3 sm:grid-cols-12 p-4 rounded-xl border bg-card"
      >
        <div className="sm:col-span-6 relative">
          <Search className="h-4 w-4 text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2" />
          <Input
            placeholder="Search student name, email, or phone..."
            aria-label="Search students"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            className="pl-9"
          />
        </div>
        <div className="sm:col-span-4">
          <select
            aria-label="Filter students by status"
            value={statusFilter}
            onChange={(e) => {
              setPage(1);
              setStatusFilter(e.target.value as any);
            }}
            className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
          >
            <option value="all">All Enrolled Students</option>
            <option value="active">Active Subscribers</option>
            <option value="expiring">Expiring Within 7 Days</option>
            <option value="inactive">Inactive / Expired</option>
          </select>
        </div>
        <div className="sm:col-span-2">
          <Button type="submit" className="w-full">
            Filter
          </Button>
        </div>
      </form>

      <DataTable
        columns={columns}
        rows={data?.items || []}
        rowKey={(r) => r.user_id}
        isLoading={isLoading}
        errorMessage={isError ? 'Failed to load student directory.' : null}
        emptyTitle="No students match your filters"
        emptyDescription="Enrolled students appear here once they subscribe to a plan at this hotel."
        page={data?.page || 1}
        pages={data?.pages || 1}
        total={data?.total}
        onPageChange={setPage}
        onRowClick={(r) => setSelectedUserId(r.user_id)}
      />

      {selectedUserId && (
        <Card className="border-primary/40 shadow-md">
          <CardHeader className="flex flex-row items-start justify-between gap-4 border-b">
            <div>
              <CardTitle className="text-lg flex items-center gap-2">
                <UserCheck className="h-5 w-5 text-primary" />
                {detail?.full_name || 'Loading student profile...'}
              </CardTitle>
              {detail && (
                <CardDescription className="text-xs font-mono mt-1">
                  {detail.email} {detail.phone_number ? `• ${detail.phone_number}` : ''} &bull;
                  Available Credits: {detail.available_credits}
                </CardDescription>
              )}
            </div>
            <Button
              size="sm"
              variant="ghost"
              aria-label="Close student profile"
              onClick={() => setSelectedUserId(null)}
            >
              <X className="h-4 w-4" />
            </Button>
          </CardHeader>
          <CardContent className="pt-5 space-y-6 text-xs">
            {detailLoading || !detail ? (
              <LoadingSpinner size={24} />
            ) : (
              <>
                <div className="space-y-2">
                  <p className="font-semibold text-sm flex items-center gap-1.5">
                    <CreditCard className="h-4 w-4 text-primary" />
                    Subscription History ({detail.subscriptions.length})
                  </p>
                  {detail.subscriptions.length === 0 ? (
                    <p className="text-muted-foreground">No subscriptions recorded.</p>
                  ) : (
                    <div className="grid gap-2 sm:grid-cols-2">
                      {detail.subscriptions.map((sub) => (
                        <div key={sub.id} className="p-3 rounded-lg border space-y-1">
                          <div className="flex justify-between items-center">
                            <strong>{sub.plan_name}</strong>
                            <Badge variant="outline">{sub.status}</Badge>
                          </div>
                          <p className="text-muted-foreground font-mono">
                            Credits: {sub.meals_remaining}/{sub.total_credits} &bull;{' '}
                            {sub.starts_at.slice(0, 10)} → {sub.ends_at.slice(0, 10)}
                          </p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="space-y-2">
                  <p className="font-semibold text-sm flex items-center gap-1.5">
                    <Coins className="h-4 w-4 text-primary" />
                    Credit Ledger History ({detail.credit_history.length})
                  </p>
                  {detail.credit_history.length === 0 ? (
                    <p className="text-muted-foreground">No credit transactions recorded.</p>
                  ) : (
                    <div className="space-y-1.5 max-h-56 overflow-y-auto pr-1">
                      {detail.credit_history.map((tx) => (
                        <div
                          key={tx.id}
                          className="p-2.5 rounded border flex justify-between items-center"
                        >
                          <div>
                            <Badge variant="outline" className="mr-2">
                              {tx.transaction_type}
                            </Badge>
                            <span>{tx.description}</span>
                          </div>
                          <span className="font-mono font-bold">
                            {tx.amount > 0 ? `+${tx.amount}` : tx.amount} (Bal: {tx.balance_after})
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {isOwner && (
                  <div className="space-y-2">
                    <p className="font-semibold text-sm flex items-center gap-1.5">
                      <CalendarCheck className="h-4 w-4 text-primary" />
                      Attendance History ({detail.attendance_history.length})
                    </p>
                    {detail.attendance_history.length === 0 ? (
                      <p className="text-muted-foreground">No meal check-ins recorded yet.</p>
                    ) : (
                      <div className="space-y-1.5 max-h-56 overflow-y-auto pr-1">
                        {detail.attendance_history.map((att) => (
                          <div
                            key={att.id}
                            className="p-2.5 rounded border flex justify-between items-center font-mono"
                          >
                            <span>
                              {att.service_date} &bull; {att.meal_type}
                            </span>
                            <span className="text-muted-foreground">
                              {att.scanned_at.slice(0, 19).replace('T', ' ')}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
