import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertCircle, CheckCircle2, Coins, ShieldAlert } from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { creditService } from '@/services/creditService';
import { DataTable, type DataTableColumn } from '@/components/dashboard/DataTable';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import type { CreditAccountSummary } from '@/types/credit';

export function HotelCreditsPage() {
  const { activeMembership } = useAuth();
  const queryClient = useQueryClient();
  const hotelId = activeMembership?.hotel_id;
  const role = activeMembership?.role;
  const isOwner = role === 'HOTEL_OWNER';
  const canView = isOwner || role === 'HOTEL_MANAGER';

  const [page, setPage] = useState(1);
  const [subId, setSubId] = useState('');
  const [adjAmount, setAdjAmount] = useState('1');
  const [adjDesc, setAdjDesc] = useState('');
  const [closureDate, setClosureDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [closureMeal, setClosureMeal] = useState('ALL');
  const [closureReason, setClosureReason] = useState('');
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const { data, isLoading, isError } = useQuery({
    queryKey: ['hotel-credit-accounts', hotelId, page],
    queryFn: () => creditService.listHotelCreditAccounts(hotelId!, page, 20),
    enabled: Boolean(hotelId && canView),
    retry: false,
  });

  const adjustMutation = useMutation({
    mutationFn: () =>
      creditService.adjustCredits(hotelId!, subId, {
        amount: Number(adjAmount),
        description: adjDesc.trim(),
      }),
    onSuccess: (res) => {
      setErrorMsg(null);
      setFeedback(
        `Adjusted subscription ${res.account.subscription_id.slice(0, 8)} balance to ${res.account.current_balance}.`
      );
      setAdjDesc('');
      void queryClient.invalidateQueries({ queryKey: ['hotel-credit-accounts', hotelId] });
    },
    onError: (err: any) => {
      setFeedback(null);
      setErrorMsg(err?.response?.data?.message || 'Unable to adjust credits.');
    },
  });

  const closureMutation = useMutation({
    mutationFn: () =>
      creditService.declareHotelClosure(hotelId!, {
        closure_date: closureDate,
        meal_type: closureMeal,
        reason: closureReason.trim(),
      }),
    onSuccess: (res) => {
      setErrorMsg(null);
      setFeedback(
        `Hotel closure recorded for ${res.closure_date} (${res.meal_type}). Compensated ${res.compensated_accounts} credit accounts.`
      );
      setClosureReason('');
      void queryClient.invalidateQueries({ queryKey: ['hotel-credit-accounts', hotelId] });
    },
    onError: (err: any) => {
      setFeedback(null);
      setErrorMsg(err?.response?.data?.message || 'Unable to record hotel closure.');
    },
  });

  if (!hotelId || !canView) {
    return (
      <Card className="p-8 text-center space-y-2">
        <ShieldAlert className="h-8 w-8 text-amber-600 mx-auto" />
        <h1 className="text-lg font-bold">Manager or Owner Access Required</h1>
        <p className="text-xs text-muted-foreground">
          Credit accounting controls are restricted to HOTEL_OWNER and HOTEL_MANAGER accounts.
        </p>
      </Card>
    );
  }

  const columns: DataTableColumn<CreditAccountSummary>[] = [
    {
      key: 'plan',
      header: 'Plan & Account',
      render: (r) => (
        <div>
          <p className="font-semibold">{r.plan_name}</p>
          <p className="text-[11px] font-mono text-muted-foreground">
            Sub {r.subscription_id.slice(0, 8)}
          </p>
        </div>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (r) => <Badge variant="outline">{r.status}</Badge>,
    },
    {
      key: 'balance',
      header: 'Current / Initial',
      render: (r) => (
        <span className="font-mono font-semibold">
          {r.current_balance} / {r.initial_credits}
        </span>
      ),
    },
    {
      key: 'available',
      header: 'Available (Reserved)',
      render: (r) => (
        <span className="font-mono">
          <strong className="text-primary">{r.available_credits}</strong> ({r.reserved_credits} held)
        </span>
      ),
    },
    {
      key: 'reconciled',
      header: 'Ledger Integrity',
      render: (r) => (
        <Badge
          variant="outline"
          className={
            r.is_reconciled
              ? 'border-emerald-500/30 text-emerald-700'
              : 'border-destructive/40 text-destructive'
          }
        >
          {r.is_reconciled ? 'Reconciled' : 'Mismatch'}
        </Badge>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
          <Coins className="h-6 w-6 text-primary" />
          Meal Credit Accounts &amp; Closures
        </h1>
        <p className="text-sm text-muted-foreground">
          Audit subscription wallets, issue hotel closure credits, and perform owner-authorized ledger adjustments.
        </p>
      </div>

      {feedback && (
        <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-700 flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{feedback}</span>
        </div>
      )}
      {errorMsg && (
        <div
          role="alert"
          className="p-3 rounded-lg bg-destructive/10 border border-destructive/30 text-xs text-destructive flex items-center gap-2"
        >
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      <div className="grid gap-6 md:grid-cols-2">
        {isOwner ? (
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Owner Credit Adjustment</CardTitle>
              <CardDescription className="text-xs">
                Appends an immutable ADMIN_ADJUSTMENT transaction with your user ID.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  adjustMutation.mutate();
                }}
                className="space-y-3 text-xs"
              >
                <div className="space-y-1">
                  <Label htmlFor="adj-sub">Credit Account</Label>
                  <select
                    id="adj-sub"
                    required
                    value={subId}
                    onChange={(e) => setSubId(e.target.value)}
                    className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                  >
                    <option value="">Select student subscription</option>
                    {(data?.items || []).map((a) => (
                      <option key={a.id} value={a.subscription_id}>
                        {a.plan_name} — Bal {a.current_balance} ({a.subscription_id.slice(0, 8)})
                      </option>
                    ))}
                  </select>
                </div>
                <div className="grid grid-cols-3 gap-2">
                  <div className="space-y-1">
                    <Label htmlFor="adj-amt">Delta (+/-)</Label>
                    <Input
                      id="adj-amt"
                      type="number"
                      value={adjAmount}
                      onChange={(e) => setAdjAmount(e.target.value)}
                    />
                  </div>
                  <div className="col-span-2 space-y-1">
                    <Label htmlFor="adj-desc">Reason</Label>
                    <Input
                      id="adj-desc"
                      required
                      placeholder="Bonus or manual correction"
                      value={adjDesc}
                      onChange={(e) => setAdjDesc(e.target.value)}
                    />
                  </div>
                </div>
                <Button
                  type="submit"
                  size="sm"
                  disabled={!subId || !adjDesc.trim() || adjustMutation.isPending}
                >
                  Apply Ledger Adjustment
                </Button>
              </form>
            </CardContent>
          </Card>
        ) : (
          <Card className="p-6 flex items-center gap-3 text-xs text-amber-800 bg-amber-500/5 border-amber-500/30">
            <ShieldAlert className="h-5 w-5 shrink-0" />
            <span>Manual credit adjustments are restricted to HOTEL_OWNER accounts.</span>
          </Card>
        )}

        <Card>
          <CardHeader>
            <CardTitle className="text-base">Declare Hotel Closure</CardTitle>
            <CardDescription className="text-xs">
              Closes meal service on a date and grants +1 HOTEL_CLOSED compensation credit to eligible subscribers.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                closureMutation.mutate();
              }}
              className="space-y-3 text-xs"
            >
              <div className="grid grid-cols-2 gap-2">
                <div className="space-y-1">
                  <Label htmlFor="cl-date">Closure Date</Label>
                  <Input
                    id="cl-date"
                    type="date"
                    value={closureDate}
                    onChange={(e) => setClosureDate(e.target.value)}
                  />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="cl-meal">Meal Service</Label>
                  <select
                    id="cl-meal"
                    value={closureMeal}
                    onChange={(e) => setClosureMeal(e.target.value)}
                    className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                  >
                    <option value="ALL">ALL</option>
                    <option value="BREAKFAST">BREAKFAST</option>
                    <option value="LUNCH">LUNCH</option>
                    <option value="DINNER">DINNER</option>
                  </select>
                </div>
              </div>
              <div className="space-y-1">
                <Label htmlFor="cl-reason">Closure Reason</Label>
                <Input
                  id="cl-reason"
                  required
                  placeholder="Festival holiday or kitchen maintenance"
                  value={closureReason}
                  onChange={(e) => setClosureReason(e.target.value)}
                />
              </div>
              <Button
                type="submit"
                size="sm"
                variant="outline"
                disabled={!closureReason.trim() || closureMutation.isPending}
              >
                Declare Closure &amp; Issue Credits
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>

      <DataTable
        columns={columns}
        rows={data?.items || []}
        rowKey={(r) => r.id}
        isLoading={isLoading}
        errorMessage={isError ? 'Unable to load hotel credit accounts.' : null}
        emptyTitle="No credit accounts initialized yet"
        page={data?.page || 1}
        pages={data?.pages || 1}
        total={data?.total}
        onPageChange={setPage}
      />
    </div>
  );
}
