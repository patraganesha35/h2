import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  CalendarClock,
  CheckCircle2,
  Coins,
  History,
  RotateCcw,
  ShieldCheck,
  UtensilsCrossed,
  XCircle,
} from 'lucide-react';
import { creditService } from '@/services/creditService';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { LoadingSpinner } from '@/components/common/LoadingSpinner';
import type { MealCancellationConfirmation, UpcomingMealSlot } from '@/types/credit';

const TX_BADGE_STYLES: Record<string, string> = {
  INITIAL_CREDIT: 'text-emerald-700 border-emerald-500/30 bg-emerald-500/10',
  MEAL_CONSUMED: 'text-amber-700 border-amber-500/30 bg-amber-500/10',
  MEAL_CANCELLED: 'text-blue-700 border-blue-500/30 bg-blue-500/10',
  HOTEL_CLOSED: 'text-indigo-700 border-indigo-500/30 bg-indigo-500/10',
  ADMIN_ADJUSTMENT: 'text-purple-700 border-purple-500/30 bg-purple-500/10',
  REFUND_ADJUSTMENT: 'text-destructive border-destructive/30 bg-destructive/10',
  EXPIRY: 'text-muted-foreground border-muted',
};

const SLOT_STATUS_STYLES: Record<string, string> = {
  AVAILABLE: 'text-muted-foreground border-border',
  RESERVED: 'text-primary border-primary/40 bg-primary/10',
  CANCELLED: 'text-blue-700 border-blue-500/30 bg-blue-500/10',
  CONSUMED: 'text-emerald-700 border-emerald-500/30 bg-emerald-500/10',
  HOTEL_CLOSED: 'text-amber-700 border-amber-500/30 bg-amber-500/10',
};

export function MealWalletPage() {
  const queryClient = useQueryClient();
  const [confirmingSlot, setConfirmingSlot] = useState<UpcomingMealSlot | null>(null);
  const [cancelReason, setCancelReason] = useState('');
  const [cancelResult, setCancelResult] = useState<MealCancellationConfirmation | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const { data: wallet, isLoading: walletLoading } = useQuery({
    queryKey: ['student-meal-wallet'],
    queryFn: creditService.getMyWallet,
  });

  const { data: upcomingMeals = [], isLoading: mealsLoading } = useQuery({
    queryKey: ['student-upcoming-meals'],
    queryFn: () => creditService.listUpcomingMeals(7),
  });

  const refreshAll = () => {
    void queryClient.invalidateQueries({ queryKey: ['student-meal-wallet'] });
    void queryClient.invalidateQueries({ queryKey: ['student-upcoming-meals'] });
    void queryClient.invalidateQueries({ queryKey: ['my-subscriptions'] });
  };

  const bookMutation = useMutation({
    mutationFn: (slot: UpcomingMealSlot) =>
      creditService.bookUpcomingMeal({
        subscription_id: slot.subscription_id,
        meal_date: slot.meal_date,
        meal_type: slot.meal_type,
      }),
    onSuccess: (slot) => {
      setErrorMsg(null);
      setActionMsg(
        `Reserved ${slot.meal_type} on ${slot.meal_date} (${slot.hotel_name}). 1 meal credit held.`
      );
      refreshAll();
    },
    onError: (err: any) => {
      setActionMsg(null);
      setErrorMsg(err?.response?.data?.message || 'Unable to book meal slot.');
    },
  });

  const cancelMutation = useMutation({
    mutationFn: (slot: UpcomingMealSlot) =>
      creditService.cancelUpcomingMeal({
        subscription_id: slot.subscription_id,
        meal_date: slot.meal_date,
        meal_type: slot.meal_type,
        reason: cancelReason.trim() || 'Student cancelled before deadline',
      }),
    onSuccess: (res) => {
      setErrorMsg(null);
      setConfirmingSlot(null);
      setCancelReason('');
      setCancelResult(res);
      setActionMsg(null);
      refreshAll();
    },
    onError: (err: any) => {
      setCancelResult(null);
      setActionMsg(null);
      setErrorMsg(err?.response?.data?.message || 'Unable to cancel meal.');
    },
  });

  if (walletLoading) {
    return (
      <div className="py-12 flex justify-center">
        <LoadingSpinner size={32} />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Coins className="h-6 w-6 text-primary" />
            Meal Wallet &amp; Credit Ledger
          </h1>
          <p className="text-sm text-muted-foreground">
            Track your meal credits, immutable ledger transactions, and cancel upcoming meals before the hotel&apos;s local deadline.
          </p>
        </div>
        <Link to="/student/subscriptions">
          <Button variant="outline" size="sm">
            My Subscriptions
          </Button>
        </Link>
      </div>

      {/* Wallet KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="border-primary/30 bg-primary/5">
          <CardHeader className="pb-2">
            <CardDescription className="text-xs">Available Credits</CardDescription>
            <CardTitle className="text-3xl font-extrabold text-primary">
              {wallet?.total_available_credits ?? 0}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Ready to use &bull; Held: {wallet?.total_reserved_credits ?? 0} &bull; Rollover:{' '}
            {wallet?.total_rollover_credits ?? 0}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription className="text-xs">Consumed Credits</CardDescription>
            <CardTitle className="text-3xl font-extrabold">
              {wallet?.total_consumed_credits ?? 0}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Meals redeemed via permanent hotel QR
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription className="text-xs">Restored Credits</CardDescription>
            <CardTitle className="text-3xl font-extrabold text-emerald-700">
              {wallet?.total_restored_credits ?? 0}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Pre-deadline cancellations &amp; hotel closures
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription className="text-xs">Expired Credits</CardDescription>
            <CardTitle className="text-3xl font-extrabold text-muted-foreground">
              {wallet?.total_expired_credits ?? 0}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Expired after validity / grace end
          </CardContent>
        </Card>
      </div>

      <div className="flex flex-wrap gap-2 text-xs">
        <Badge variant="outline">
          Reserved / Held Credits: {wallet?.total_reserved_credits ?? 0}
        </Badge>
        <Badge variant="outline">
          Rollover Credits: {wallet?.total_rollover_credits ?? 0}
        </Badge>
      </div>

      {/* Cancellation + Credit Restoration Confirmation */}
      {cancelResult && (
        <div
          role="status"
          className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/30 space-y-2 text-xs text-emerald-900 dark:text-emerald-200"
        >
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 font-bold text-sm">
              <CheckCircle2 className="h-5 w-5 text-emerald-600 shrink-0" />
              Cancellation &amp; Credit Restoration Confirmed
            </div>
            <Badge variant="outline" className="border-emerald-500/40 text-emerald-700">
              +{cancelResult.credits_restored} Credit Restored
            </Badge>
          </div>
          <p>{cancelResult.message}</p>
          <div className="flex flex-wrap gap-4 pt-1 text-[11px] font-mono">
            <span>
              Meal: {cancelResult.meal_date} ({cancelResult.meal_type})
            </span>
            <span>Available Balance: {cancelResult.new_available_balance}</span>
            <span>Hotel Expected Count: {cancelResult.expected_meal_count}</span>
            <span>Cancellation ID: {cancelResult.cancellation_id.slice(0, 8)}</span>
          </div>
        </div>
      )}

      {actionMsg && (
        <div className="p-3 rounded-lg bg-primary/10 border border-primary/30 text-xs flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 text-primary shrink-0" />
          <span>{actionMsg}</span>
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

      {/* Pending Cancellation Confirmation Panel */}
      {confirmingSlot && (
        <Card className="border-amber-500/40 bg-amber-500/5">
          <CardHeader className="pb-2">
            <CardTitle className="text-base flex items-center gap-2">
              <RotateCcw className="h-4 w-4 text-amber-600" />
              Confirm Meal Cancellation
            </CardTitle>
            <CardDescription className="text-xs">
              Cancel {confirmingSlot.meal_type} on {confirmingSlot.meal_date} at{' '}
              {confirmingSlot.hotel_name}? Deadline: {confirmingSlot.deadline_local_display}.
              One meal credit will be restored to your wallet.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <Input
              aria-label="Cancellation reason"
              placeholder="Optional reason (e.g. Travelling off-campus)"
              value={cancelReason}
              onChange={(e) => setCancelReason(e.target.value)}
            />
            <div className="flex flex-wrap gap-2">
              <Button
                size="sm"
                variant="destructive"
                disabled={cancelMutation.isPending}
                onClick={() => cancelMutation.mutate(confirmingSlot)}
              >
                {cancelMutation.isPending
                  ? 'Processing Cancellation...'
                  : 'Confirm Cancellation & Restore Credit'}
              </Button>
              <Button
                size="sm"
                variant="outline"
                onClick={() => setConfirmingSlot(null)}
              >
                Keep Meal
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Credit Accounts */}
      {(wallet?.accounts || []).length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-primary" />
              Credit Accounts
            </CardTitle>
            <CardDescription className="text-xs">
              Each active credit subscription maintains a reconciled, tamper-evident credit account.
            </CardDescription>
          </CardHeader>
          <CardContent className="grid gap-3 md:grid-cols-2">
            {(wallet?.accounts || []).map((acc) => (
              <div key={acc.id} className="p-3 rounded-lg border space-y-1.5 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <p className="font-semibold text-sm">{acc.plan_name}</p>
                    <p className="text-muted-foreground">
                      {acc.hotel_name || acc.hotel_id} &bull; {acc.hotel_timezone}
                    </p>
                  </div>
                  <Badge variant="outline">{acc.status}</Badge>
                </div>
                <div className="grid grid-cols-3 gap-2 pt-2 border-t font-mono">
                  <div>
                    <span className="text-muted-foreground block text-[10px]">Initial</span>
                    <strong>{acc.initial_credits}</strong>
                  </div>
                  <div>
                    <span className="text-muted-foreground block text-[10px]">Balance</span>
                    <strong>{acc.current_balance}</strong>
                  </div>
                  <div>
                    <span className="text-muted-foreground block text-[10px]">Available</span>
                    <strong className="text-primary">{acc.available_credits}</strong>
                  </div>
                </div>
                <div className="flex items-center justify-between text-[11px] text-muted-foreground pt-1">
                  <span>Expires: {acc.expires_at.slice(0, 10)}</span>
                  <span>
                    {acc.is_reconciled ? 'Ledger Reconciled' : 'Reconciliation Needed'}
                  </span>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      {/* Upcoming Meals */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base flex items-center gap-2">
            <CalendarClock className="h-4 w-4 text-primary" />
            Upcoming Meals &amp; Cancellation Deadlines
          </CardTitle>
          <CardDescription className="text-xs">
            Deadlines are enforced in the hotel&apos;s local timezone before service starts.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {mealsLoading ? (
            <div className="py-6 flex justify-center">
              <LoadingSpinner size={24} />
            </div>
          ) : upcomingMeals.length === 0 ? (
            <div className="text-center py-6 text-xs text-muted-foreground space-y-2">
              <UtensilsCrossed className="h-7 w-7 mx-auto text-muted-foreground/70" />
              <p>No upcoming eligible meals found for active subscriptions.</p>
              <Link to="/discover">
                <Button size="sm" variant="outline">
                  Browse Meal Plans
                </Button>
              </Link>
            </div>
          ) : (
            <div className="space-y-2.5">
              {upcomingMeals.map((slot) => (
                <div
                  key={`${slot.subscription_id}-${slot.meal_date}-${slot.meal_type}`}
                  className="p-3 rounded-lg border flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-sm">
                        {slot.meal_date} &bull; {slot.meal_type}
                      </span>
                      <Badge
                        variant="outline"
                        className={SLOT_STATUS_STYLES[slot.status] || ''}
                      >
                        {slot.status}
                      </Badge>
                    </div>
                    <p className="text-muted-foreground">
                      {slot.hotel_name} &bull; Service {slot.service_start}–{slot.service_end}{' '}
                      ({slot.hotel_timezone}) &bull; Cutoff: {slot.deadline_local_display}
                    </p>
                    {slot.block_reason && (
                      <p className="text-[11px] text-amber-700">{slot.block_reason}</p>
                    )}
                  </div>

                  <div className="flex items-center gap-2 shrink-0">
                    {slot.can_book && (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={bookMutation.isPending}
                        onClick={() => bookMutation.mutate(slot)}
                      >
                        Reserve Slot
                      </Button>
                    )}
                    {slot.can_cancel && (
                      <Button
                        size="sm"
                        variant="outline"
                        className="text-destructive border-destructive/30 hover:bg-destructive/10 gap-1"
                        onClick={() => {
                          setConfirmingSlot(slot);
                          setCancelResult(null);
                          setErrorMsg(null);
                        }}
                      >
                        <XCircle className="h-3.5 w-3.5" />
                        Cancel Meal
                      </Button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Immutable Credit Transaction Ledger */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base flex items-center gap-2">
            <History className="h-4 w-4 text-primary" />
            Credit Transaction History (Immutable Ledger)
          </CardTitle>
          <CardDescription className="text-xs">
            Append-only audit log of all issuances, meal consumptions, cancellations, hotel closures, adjustments, refunds, and expiries.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {(wallet?.recent_transactions || []).length === 0 ? (
            <p className="text-xs text-muted-foreground">No credit transactions recorded yet.</p>
          ) : (
            <div className="space-y-2">
              {(wallet?.recent_transactions || []).map((tx) => (
                <div
                  key={tx.id}
                  className="p-3 rounded-lg border flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs"
                >
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <Badge
                        variant="outline"
                        className={TX_BADGE_STYLES[tx.transaction_type] || ''}
                      >
                        {tx.transaction_type}
                      </Badge>
                      <span className="font-medium">{tx.description}</span>
                    </div>
                    <p className="text-[11px] text-muted-foreground font-mono">
                      Account {tx.account_id.slice(0, 8)}
                      {tx.reference_id ? ` • Ref ${tx.reference_id}` : ''}
                      {tx.created_by_email ? ` • By ${tx.created_by_email}` : ''}
                    </p>
                  </div>
                  <div className="text-right font-mono shrink-0">
                    <span
                      className={`font-bold text-sm ${
                        tx.amount > 0
                          ? 'text-emerald-600'
                          : tx.amount < 0
                            ? 'text-destructive'
                            : 'text-blue-600'
                      }`}
                    >
                      {tx.amount > 0 ? `+${tx.amount}` : tx.amount}
                    </span>
                    <span className="block text-[11px] text-muted-foreground">
                      Bal: {tx.balance_after} &bull; {tx.created_at.slice(0, 16).replace('T', ' ')}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
