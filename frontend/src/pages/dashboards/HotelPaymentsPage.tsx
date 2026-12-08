import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertCircle,
  Banknote,
  CheckCircle2,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
} from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { subscriptionPaymentService } from '@/services/subscriptionPaymentService';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';

export function HotelPaymentsPage() {
  const { activeMembership } = useAuth();
  const queryClient = useQueryClient();
  const hotelId = activeMembership?.hotel_id;
  const isOwner = activeMembership?.role === 'HOTEL_OWNER';

  const [subId, setSubId] = useState('');
  const [amountRupees, setAmountRupees] = useState('3000');
  const [method, setMethod] = useState<'CASH' | 'UPI_OFFLINE' | 'BANK_TRANSFER' | 'CHEQUE' | 'CARD_POS'>('CASH');
  const [reference, setReference] = useState('');
  const [notes, setNotes] = useState('');
  const [refundReasons, setRefundReasons] = useState<Record<string, string>>({});
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const { data: paymentsPage } = useQuery({
    queryKey: ['hotel-payments-ledger', hotelId],
    queryFn: () => subscriptionPaymentService.listHotelPayments(hotelId!, 1, 50),
    enabled: Boolean(hotelId) && isOwner,
    retry: false,
  });

  const { data: hotelSubsPage } = useQuery({
    queryKey: ['hotel-subscriptions-for-manual', hotelId],
    queryFn: () => subscriptionPaymentService.listHotelSubscriptions(hotelId!),
    enabled: Boolean(hotelId) && isOwner,
    retry: false,
  });

  const { data: refunds = [] } = useQuery({
    queryKey: ['hotel-refunds', hotelId],
    queryFn: () => subscriptionPaymentService.listRefunds(hotelId!),
    enabled: Boolean(hotelId) && isOwner,
    retry: false,
  });

  const refreshPayments = () => {
    void queryClient.invalidateQueries({ queryKey: ['hotel-payments-ledger', hotelId] });
    void queryClient.invalidateQueries({ queryKey: ['hotel-subscriptions-for-manual', hotelId] });
    void queryClient.invalidateQueries({ queryKey: ['hotel-refunds', hotelId] });
  };

  const manualMutation = useMutation({
    mutationFn: () =>
      subscriptionPaymentService.recordManualPayment(hotelId!, {
        subscription_id: subId || undefined,
        amount_paise: Math.max(100, Math.round(Number(amountRupees || 0) * 100)),
        payment_method: method,
        reference: reference.trim(),
        notes: notes.trim() || undefined,
      }),
    onSuccess: () => {
      setErrorMsg(null);
      setFeedback('Manual offline payment recorded in immutable ledger.');
      setReference('');
      setNotes('');
      refreshPayments();
    },
    onError: (err: any) => {
      setFeedback(null);
      setErrorMsg(err?.response?.data?.message || 'Unable to record manual payment.');
    },
  });

  const reconcileMutation = useMutation({
    mutationFn: () => subscriptionPaymentService.reconcilePayments(hotelId!),
    onSuccess: (res) => {
      setErrorMsg(null);
      setFeedback(
        `Reconciliation complete: checked ${res.checked}, paid ${res.reconciled_paid}, failed ${res.reconciled_failed}.`
      );
      refreshPayments();
    },
    onError: () => setErrorMsg('Reconciliation failed.'),
  });

  const refundMutation = useMutation({
    mutationFn: ({ paymentId, reason }: { paymentId: string; reason: string }) =>
      subscriptionPaymentService.issueRefund(hotelId!, paymentId, { reason }),
    onSuccess: () => {
      setErrorMsg(null);
      setFeedback('Refund recorded and linked subscription updated to REFUNDED.');
      refreshPayments();
    },
    onError: (err: any) => {
      setErrorMsg(err?.response?.data?.message || 'Unable to process refund.');
    },
  });

  if (!hotelId || !isOwner) {
    return (
      <Card className="p-8 text-center space-y-3">
        <ShieldAlert className="h-8 w-8 text-amber-600 mx-auto" />
        <h1 className="text-lg font-bold">Owner-Only Payment Management</h1>
        <p className="text-xs text-muted-foreground">
          Payment ledgers, manual offline confirmations, refunds, and reconciliation are strictly restricted to HOTEL_OWNER accounts.
        </p>
      </Card>
    );
  }

  const pendingSubs = (hotelSubsPage?.items || []).filter(
    (s) => s.status === 'PENDING_PAYMENT'
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Hotel Payment Management</h1>
          <p className="text-sm text-muted-foreground">
            Immutable payment ledger, authorized manual offline confirmations, provider reconciliation, and refunds.
          </p>
        </div>
        <Button
          size="sm"
          variant="outline"
          disabled={reconcileMutation.isPending}
          onClick={() => reconcileMutation.mutate()}
          className="gap-1.5"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Reconcile Pending Orders
        </Button>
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

      {/* Manual Offline Payment Form */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base flex items-center gap-2">
            <Banknote className="h-4 w-4 text-primary" />
            Record Manual Offline Payment
          </CardTitle>
          <CardDescription className="text-xs">
            Records amount, payment method, owner user ID, timestamp, and reference. Activates a linked PENDING_PAYMENT subscription atomically.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              manualMutation.mutate();
            }}
            className="grid gap-4 sm:grid-cols-2"
          >
            <div className="space-y-1.5">
              <Label htmlFor="man-sub">Pending Subscription (optional)</Label>
              <select
                id="man-sub"
                value={subId}
                onChange={(e) => setSubId(e.target.value)}
                className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
              >
                <option value="">Standalone offline receipt</option>
                {pendingSubs.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.id.slice(0, 8)} — Pending
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="man-method">Payment Method</Label>
              <select
                id="man-method"
                value={method}
                onChange={(e) => setMethod(e.target.value as any)}
                className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
              >
                <option value="CASH">Cash</option>
                <option value="UPI_OFFLINE">Offline UPI</option>
                <option value="BANK_TRANSFER">Bank Transfer</option>
                <option value="CHEQUE">Cheque</option>
                <option value="CARD_POS">POS Card</option>
              </select>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="man-amount">Amount (₹)</Label>
              <Input
                id="man-amount"
                type="number"
                min="1"
                value={amountRupees}
                onChange={(e) => setAmountRupees(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="man-ref">Reference / Receipt Number</Label>
              <Input
                id="man-ref"
                required
                placeholder="CASH-RCPT-1042"
                value={reference}
                onChange={(e) => setReference(e.target.value)}
              />
            </div>

            <div className="space-y-1.5 sm:col-span-2">
              <Label htmlFor="man-notes">Notes (optional)</Label>
              <Input
                id="man-notes"
                placeholder="Received at main dining counter"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
              />
            </div>

            <div className="sm:col-span-2">
              <Button type="submit" disabled={!reference.trim() || manualMutation.isPending}>
                {manualMutation.isPending ? 'Recording...' : 'Record Offline Payment'}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Immutable Payment History Ledger */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Immutable Payment Ledger</CardTitle>
          <CardDescription className="text-xs">
            Captured online transactions, failed payment attempts, and owner-verified offline payments.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3 text-xs">
          {!paymentsPage || paymentsPage.items.length === 0 ? (
            <p className="text-muted-foreground">No payments recorded yet.</p>
          ) : (
            paymentsPage.items.map((p) => {
              const canRefund =
                p.status === 'CAPTURED' ||
                p.status === 'RECORDED_OFFLINE' ||
                p.status === 'PAID';
              return (
                <div
                  key={p.id}
                  className="p-3 rounded-lg border bg-muted/20 flex flex-col lg:flex-row lg:items-center justify-between gap-3"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-bold text-sm">
                        ₹{(p.amount_paise / 100).toFixed(0)}
                      </span>
                      <Badge variant="outline">{p.status}</Badge>
                      <Badge variant="secondary">{p.payment_method}</Badge>
                      {p.is_manual && <Badge variant="outline">Manual Offline</Badge>}
                    </div>
                    <p className="font-mono text-[11px] text-muted-foreground">
                      Ref: {p.reference} &bull; {new Date(p.created_at).toLocaleString()}
                    </p>
                    {p.recorded_by_email && (
                      <p className="text-[11px] text-muted-foreground">
                        Recorded by: {p.recorded_by_email}
                      </p>
                    )}
                    {p.failure_reason && (
                      <p className="text-destructive">Reason: {p.failure_reason}</p>
                    )}
                  </div>

                  {canRefund && (
                    <div className="flex items-center gap-2">
                      <Input
                        placeholder="Refund reason"
                        value={refundReasons[p.id] || ''}
                        onChange={(e) =>
                          setRefundReasons({ ...refundReasons, [p.id]: e.target.value })
                        }
                        className="h-8 w-44 text-xs"
                      />
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() =>
                          refundMutation.mutate({
                            paymentId: p.id,
                            reason: refundReasons[p.id]?.trim() || 'Owner initiated refund',
                          })
                        }
                        className="gap-1"
                      >
                        <RotateCcw className="h-3.5 w-3.5" />
                        Refund
                      </Button>
                    </div>
                  )}
                </div>
              );
            })
          )}
        </CardContent>
      </Card>

      {refunds.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Refund Records</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-xs">
            {refunds.map((r) => (
              <div key={r.id} className="p-2.5 rounded border flex justify-between items-center">
                <div>
                  <p className="font-semibold">
                    ₹{(r.amount_paise / 100).toFixed(0)} &bull; {r.reason}
                  </p>
                  <p className="font-mono text-[11px] text-muted-foreground">
                    {r.provider_refund_id} &bull; {new Date(r.created_at).toLocaleString()}
                  </p>
                </div>
                <Badge variant="outline">{r.status}</Badge>
              </div>
            ))}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
