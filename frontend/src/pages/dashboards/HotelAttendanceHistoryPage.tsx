import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { CalendarCheck, Download, Search, ShieldAlert } from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { hotelDashboardService } from '@/services/hotelDashboardService';
import { DataTable, type DataTableColumn } from '@/components/dashboard/DataTable';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import type { AttendanceRecordView } from '@/types/attendance';

export function HotelAttendanceHistoryPage() {
  const { activeMembership } = useAuth();
  const hotelId = activeMembership?.hotel_id;
  const isOwner = activeMembership?.role === 'HOTEL_OWNER';

  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [mealType, setMealType] = useState('ALL');
  const [searchInput, setSearchInput] = useState('');
  const [appliedQ, setAppliedQ] = useState('');
  const [page, setPage] = useState(1);

  const { data, isLoading, isError } = useQuery({
    queryKey: ['hotel-attendance-history', hotelId, dateFrom, dateTo, mealType, appliedQ, page],
    queryFn: () =>
      hotelDashboardService.listAttendanceHistory(hotelId!, {
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        meal_type: mealType !== 'ALL' ? mealType : undefined,
        q: appliedQ || undefined,
        page,
        page_size: 20,
      }),
    enabled: Boolean(hotelId && isOwner),
    retry: false,
  });

  const handleDownload = async (format: 'csv' | 'excel') => {
    if (!hotelId) return;
    const blob = await hotelDashboardService.exportAttendance(hotelId, {
      date_from: dateFrom || undefined,
      date_to: dateTo || undefined,
      meal_type: mealType !== 'ALL' ? mealType : undefined,
      q: appliedQ || undefined,
      format,
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = format === 'excel' ? 'mealpass-attendance.xls' : 'mealpass-attendance.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  if (!hotelId || !isOwner) {
    return (
      <Card className="p-8 text-center space-y-2">
        <ShieldAlert className="h-8 w-8 text-amber-600 mx-auto" />
        <h1 className="text-lg font-bold">Owner-Only Attendance History</h1>
        <p className="text-xs text-muted-foreground">
          Attendance logs and exports are restricted strictly to HOTEL_OWNER accounts.
        </p>
      </Card>
    );
  }

  const columns: DataTableColumn<AttendanceRecordView>[] = [
    {
      key: 'student',
      header: 'Student',
      render: (r) => (
        <div>
          <p className="font-semibold">{r.student_name}</p>
          <p className="text-[11px] text-muted-foreground font-mono">{r.student_email || '—'}</p>
        </div>
      ),
    },
    {
      key: 'date',
      header: 'Service Date',
      render: (r) => <span className="font-mono">{r.service_date}</span>,
    },
    {
      key: 'meal',
      header: 'Meal Type',
      render: (r) => <Badge variant="secondary">{r.meal_type}</Badge>,
    },
    {
      key: 'status',
      header: 'Status',
      render: (r) => (
        <Badge variant="outline" className="border-emerald-500/30 text-emerald-700">
          {r.status}
        </Badge>
      ),
    },
    {
      key: 'time',
      header: 'Check-In Timestamp',
      render: (r) => (
        <span className="font-mono text-muted-foreground">
          {r.scanned_at.slice(0, 19).replace('T', ' ')}
        </span>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <CalendarCheck className="h-6 w-6 text-primary" />
            Attendance History &amp; Exports
          </h1>
          <p className="text-sm text-muted-foreground">
            Filter check-ins by date range, meal service, or student name, and export directly to CSV or Excel.
          </p>
        </div>
        <div className="flex gap-2">
          <Button
            size="sm"
            variant="outline"
            onClick={() => void handleDownload('csv')}
            className="gap-1.5"
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV
          </Button>
          <Button
            size="sm"
            variant="outline"
            onClick={() => void handleDownload('excel')}
            className="gap-1.5"
          >
            <Download className="h-3.5 w-3.5" />
            Export Excel
          </Button>
        </div>
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          setPage(1);
          setAppliedQ(searchInput.trim());
        }}
        className="grid gap-3 sm:grid-cols-12 items-end p-4 rounded-xl border bg-card"
      >
        <div className="sm:col-span-3 space-y-1">
          <Label htmlFor="att-from" className="text-xs">
            From Date
          </Label>
          <Input
            id="att-from"
            type="date"
            value={dateFrom}
            onChange={(e) => {
              setPage(1);
              setDateFrom(e.target.value);
            }}
          />
        </div>
        <div className="sm:col-span-3 space-y-1">
          <Label htmlFor="att-to" className="text-xs">
            To Date
          </Label>
          <Input
            id="att-to"
            type="date"
            value={dateTo}
            onChange={(e) => {
              setPage(1);
              setDateTo(e.target.value);
            }}
          />
        </div>
        <div className="sm:col-span-2 space-y-1">
          <Label htmlFor="att-meal" className="text-xs">
            Meal
          </Label>
          <select
            id="att-meal"
            value={mealType}
            onChange={(e) => {
              setPage(1);
              setMealType(e.target.value);
            }}
            className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
          >
            <option value="ALL">All Meals</option>
            <option value="BREAKFAST">BREAKFAST</option>
            <option value="LUNCH">LUNCH</option>
            <option value="EVENING_SNACKS">EVENING_SNACKS</option>
            <option value="DINNER">DINNER</option>
          </select>
        </div>
        <div className="sm:col-span-3 space-y-1">
          <Label htmlFor="att-q" className="text-xs">
            Student Search
          </Label>
          <div className="relative">
            <Search className="h-4 w-4 text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2" />
            <Input
              id="att-q"
              placeholder="Name or email..."
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              className="pl-9"
            />
          </div>
        </div>
        <div className="sm:col-span-1">
          <Button type="submit" className="w-full">
            Go
          </Button>
        </div>
      </form>

      <DataTable
        columns={columns}
        rows={data?.items || []}
        rowKey={(r) => r.id}
        isLoading={isLoading}
        errorMessage={isError ? 'Failed to fetch attendance history.' : null}
        emptyTitle="No attendance records match filters"
        page={data?.page || 1}
        pages={data?.pages || 1}
        total={data?.total}
        onPageChange={setPage}
      />
    </div>
  );
}
