import { useEffect, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  AlertCircle,
  ArrowRight,
  Calendar,
  CheckCircle2,
  CreditCard,
  ShieldCheck,
} from 'lucide-react';
import { hotelService } from '@/services/hotelService';
import { menuPlanService } from '@/services/menuPlanService';
import { subscriptionPaymentService } from '@/services/subscriptionPaymentService';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import type { CheckoutOrderResponse } from '@/types/subscriptionPayment';

declare global {
  interface Window {
    Razorpay?: new (options: Record<string, unknown>) => { open: () => void };
  }
}

function loadRazorpayScript(): Promise<boolean> {
  if (window.Razorpay) return Promise.resolve(true);
  return new Promise((resolve) => {
    const script = document.createElement('script');
    script.src = 'https://checkout.razorpay.com/v1/checkout.js';
    script.onload = () => resolve(true);
    script.onerror = () => resolve(false);
    document.body.appendChild(script);
  });
}

export function CheckoutPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const initialHotelId = searchParams.get('hotelId') || '';
  const initialPlanId = searchParams.get('planId') || '';

  const [hotelId, setHotelId] = useState(initialHotelId);
  const [planId, setPlanId] = useState(initialPlanId);
  const [startDate, setStartDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [confirmTerms, setConfirmTerms] = useState(false);
  const [checkoutOrder, setCheckoutOrder] = useState<CheckoutOrderResponse | null>(null);
  const [rzpPaymentId, setRzpPaymentId] = useState('');
  const [rzpSignature, setRzpSignature] = useState('');
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const { data: hotelsPage } = useQuery({
    queryKey: ['checkout-approved-hotels'],
    queryFn: () => hotelService.browseHotels({ page: 1, page_size: 50 }),
  });

  const { data: plans = [] } = useQuery({
    queryKey: ['checkout-hotel-plans', hotelId],
    queryFn: () => menuPlanService.browsePublicPlans(hotelId),
    enabled: Boolean(hotelId),
  });

  useEffect(() => {
    if (!planId && plans.length > 0) {
      setPlanId(plans[0].id);
    }
  }, [plans, planId]);

  const selectedHotel = hotelsPage?.items.find((h) => h.id === hotelId) || null;
  const selectedPlan = plans.find((p) => p.id === planId) || null;

  const createOrderMutation = useMutation({
    mutationFn: () =>
      subscriptionPaymentService.createSubscriptionOrder({
        hotel_id: hotelId,
        meal_plan_id: planId,
        start_date: startDate,
        confirm_terms: confirmTerms,
      }),
    onSuccess: async (orderRes) => {
      setErrorMsg(null);
      setCheckoutOrder(orderRes);

      if (orderRes.razorpay_mode === 'razorpay_test_api') {
        const loaded = await loadRazorpayScript();
        if (loaded && window.Razorpay) {
          const rzp = new window.Razorpay({
            key: orderRes.razorpay_key_id,
            amount: orderRes.payment_order.amount_paise,
            currency: orderRes.payment_order.currency,
            name: selectedHotel?.name || 'MealPass',
            description: selectedPlan?.name || 'Meal Subscription',
            order_id: orderRes.payment_order.provider_order_id,
            handler: async (response: {
              razorpay_order_id: string;
              razorpay_payment_id: string;
              razorpay_signature: string;
            }) => {
              try {
                await subscriptionPaymentService.verifyCheckoutPayment(
                  orderRes.subscription.id,
                  response
                );
                navigate(`/subscriptions/${orderRes.subscription.id}/confirmation`);
              } catch {
                navigate(`/payments/status/${orderRes.subscription.id}`);
              }
            },
            modal: {
              ondismiss: () => navigate(`/payments/status/${orderRes.subscription.id}`),
            },
          });
          rzp.open();
        }
      }
    },
    onError: (err: any) => {
      setErrorMsg(err?.response?.data?.message || 'Unable to create subscription order.');
    },
  });

  const verifyMutation = useMutation({
    mutationFn: () =>
      subscriptionPaymentService.verifyCheckoutPayment(checkoutOrder!.subscription.id, {
        razorpay_order_id: checkoutOrder!.payment_order.provider_order_id,
        razorpay_payment_id: rzpPaymentId.trim(),
        razorpay_signature: rzpSignature.trim(),
      }),
    onSuccess: (sub) => {
      setErrorMsg(null);
      navigate(`/subscriptions/${sub.id}/confirmation`, { replace: true });
    },
    onError: (err: any) => {
      setErrorMsg(
        err?.response?.data?.message ||
          'Server-side payment verification failed. Subscription remains pending.'
      );
    },
  });

  const sandboxPayMutation = useMutation({
    mutationFn: () =>
      subscriptionPaymentService.sandboxSimulatePayment(checkoutOrder!.subscription.id),
    onSuccess: (sub) => {
      setErrorMsg(null);
      navigate(`/subscriptions/${sub.id}/confirmation`, { replace: true });
    },
    onError: (err: any) => {
      setErrorMsg(
        err?.response?.data?.message || 'Unable to complete local sandbox payment.'
      );
    },
  });

  const estimatedEnd = (() => {
    if (!selectedPlan || !startDate) return '—';
    const d = new Date(`${startDate}T00:00:00Z`);
    d.setUTCDate(d.getUTCDate() + selectedPlan.duration_days);
    return d.toISOString().slice(0, 10);
  })();

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Subscription Checkout</h1>
          <p className="text-sm text-muted-foreground">
            Review plan rules, select your start date, and complete server-verified Razorpay test payment.
          </p>
        </div>
        <Badge variant="outline" className="gap-1.5 text-primary border-primary/30">
          <ShieldCheck className="h-3.5 w-3.5" />
          Test Mode Only
        </Badge>
      </div>

      {errorMsg && (
        <div
          role="alert"
          className="p-3 rounded-lg bg-destructive/10 border border-destructive/30 text-xs text-destructive flex items-center gap-2"
        >
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {!checkoutOrder ? (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">1. Configure Subscription Order</CardTitle>
            <CardDescription className="text-xs">
              Subscriptions start in PENDING_PAYMENT and activate only upon verified payment or owner-confirmed offline payment.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="chk-hotel">Partner Hotel</Label>
                <select
                  id="chk-hotel"
                  value={hotelId}
                  onChange={(e) => {
                    setHotelId(e.target.value);
                    setPlanId('');
                  }}
                  className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                >
                  <option value="">Select approved hotel</option>
                  {(hotelsPage?.items || []).map((h) => (
                    <option key={h.id} value={h.id}>
                      {h.name} ({h.city})
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="chk-plan">Published Meal Plan</Label>
                <select
                  id="chk-plan"
                  value={planId}
                  disabled={!hotelId}
                  onChange={(e) => setPlanId(e.target.value)}
                  className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                >
                  <option value="">Select meal plan</option>
                  {plans.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} — ₹{(p.price_paise / 100).toFixed(0)}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {selectedPlan && (
              <div className="p-4 rounded-lg border bg-muted/20 space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-sm">{selectedPlan.name}</span>
                  <span className="text-lg font-bold text-primary">
                    ₹{(selectedPlan.price_paise / 100).toFixed(0)}
                  </span>
                </div>
                <p className="text-muted-foreground">{selectedPlan.description}</p>
                <div className="grid grid-cols-2 gap-2 pt-2 border-t">
                  <div>
                    <span className="text-muted-foreground">Meal Quantity / Credits:</span>{' '}
                    <strong>
                      {selectedPlan.billing_model === 'FIXED_CREDIT'
                        ? `${selectedPlan.included_credits} credits`
                        : `${selectedPlan.meals_per_day}/day (${selectedPlan.eligible_days.length} days/wk)`}
                    </strong>
                  </div>
                  <div>
                    <span className="text-muted-foreground">Validity:</span>{' '}
                    <strong>{selectedPlan.duration_days} days</strong>
                  </div>
                  <div>
                    <span className="text-muted-foreground">Expiry Policy:</span>{' '}
                    <strong>{selectedPlan.credit_expiry_policy}</strong>
                  </div>
                  <div>
                    <span className="text-muted-foreground">Rollover Policy:</span>{' '}
                    <strong>{selectedPlan.rollover_policy}</strong>
                  </div>
                  <div>
                    <span className="text-muted-foreground">Cancellation Cutoff:</span>{' '}
                    <strong>{selectedPlan.cancellation_deadline_hours}h before meal</strong>
                  </div>
                  <div>
                    <span className="text-muted-foreground">Selection Policy:</span>{' '}
                    <strong>{selectedPlan.meal_selection_policy}</strong>
                  </div>
                </div>
              </div>
            )}

            <div className="grid gap-4 sm:grid-cols-2 items-end">
              <div className="space-y-1.5">
                <Label htmlFor="chk-start">Start Date</Label>
                <Input
                  id="chk-start"
                  type="date"
                  min={new Date().toISOString().slice(0, 10)}
                  value={startDate}
                  onChange={(e) => setStartDate(e.target.value)}
                />
              </div>
              <div className="p-2.5 rounded-lg border bg-muted/20 text-xs flex items-center gap-2">
                <Calendar className="h-4 w-4 text-primary shrink-0" />
                <span>
                  Valid until <strong>{estimatedEnd}</strong>
                </span>
              </div>
            </div>

            <label className="flex items-start gap-2.5 text-xs cursor-pointer pt-1">
              <input
                type="checkbox"
                checked={confirmTerms}
                onChange={(e) => setConfirmTerms(e.target.checked)}
                className="mt-0.5"
              />
              <span>
                I have reviewed the subscription rules, included meal quantity, validity dates, rollover, and cancellation deadline.
              </span>
            </label>

            <Button
              disabled={!hotelId || !planId || !confirmTerms || createOrderMutation.isPending}
              onClick={() => createOrderMutation.mutate()}
              className="w-full gap-1.5"
            >
              <CreditCard className="h-4 w-4" />
              {createOrderMutation.isPending
                ? 'Creating Subscription Order...'
                : 'Confirm & Create Subscription Order'}
            </Button>
          </CardContent>
        </Card>
      ) : (
        <Card className="border-primary/40">
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle className="text-base flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                Order Created — Complete Razorpay Verification
              </CardTitle>
              <Badge variant="outline">{checkoutOrder.subscription.status}</Badge>
            </div>
            <CardDescription className="text-xs font-mono">
              Order ID: {checkoutOrder.payment_order.provider_order_id} &bull; Amount: ₹
              {(checkoutOrder.payment_order.amount_paise / 100).toFixed(0)}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4 text-xs">
            <p className="text-muted-foreground">
              Client-side success is never trusted alone. Submit the Razorpay payment ID and HMAC signature for server-side verification, or pay offline at the hotel counter.
            </p>

            <div className="space-y-1.5">
              <Label htmlFor="rzp-pid">Razorpay Payment ID</Label>
              <Input
                id="rzp-pid"
                placeholder="pay_test_..."
                value={rzpPaymentId}
                onChange={(e) => setRzpPaymentId(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="rzp-sig">Razorpay HMAC Signature</Label>
              <Input
                id="rzp-sig"
                placeholder="HMAC-SHA256 hex signature"
                value={rzpSignature}
                onChange={(e) => setRzpSignature(e.target.value)}
              />
            </div>

            <div className="flex flex-wrap gap-2">
              {checkoutOrder.razorpay_mode === 'sandbox_local' && (
                <Button
                  disabled={sandboxPayMutation.isPending}
                  onClick={() => sandboxPayMutation.mutate()}
                  className="gap-1.5"
                >
                  {sandboxPayMutation.isPending
                    ? 'Completing Test Payment...'
                    : 'Complete Test Payment (Local Sandbox)'}
                  <ArrowRight className="h-4 w-4" />
                </Button>
              )}
              <Button
                variant={checkoutOrder.razorpay_mode === 'sandbox_local' ? 'outline' : 'default'}
                disabled={!rzpPaymentId.trim() || !rzpSignature.trim() || verifyMutation.isPending}
                onClick={() => verifyMutation.mutate()}
                className="gap-1.5"
              >
                {verifyMutation.isPending ? 'Verifying Signature...' : 'Verify Payment Server-Side'}
                <ArrowRight className="h-4 w-4" />
              </Button>
              <Button
                variant="outline"
                onClick={() =>
                  navigate(`/payments/status/${checkoutOrder.subscription.id}`)
                }
              >
                Check Payment Status
              </Button>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
