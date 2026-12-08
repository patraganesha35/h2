import { useQuery } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  CreditCard,
  RefreshCw,
} from 'lucide-react';
import { subscriptionPaymentService } from '@/services/subscriptionPaymentService';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { LoadingSpinner } from '@/components/common/LoadingSpinner';

export function PaymentStatusPage() {
  const { subscriptionId } = useParams<{ subscriptionId: string }>();

  const {
    data: sub,
    isLoading,
    refetch,
    isFetching,
  } = useQuery({
    queryKey: ['payment-status', subscriptionId],
    queryFn: () => subscriptionPaymentService.getSubscriptionDetail(subscriptionId!),
    enabled: Boolean(subscriptionId),
  });

  if (isLoading || !sub) {
    return (
      <div className="py-12 flex justify-center">
        <LoadingSpinner size={32} />
      </div>
    );
  }

  const latestPayment = sub.payments[0] || null;
  const isPaid = sub.status === 'ACTIVE';
  const isFailed = latestPayment?.status === 'FAILED' || sub.latest_order?.status === 'FAILED';

  return (
    <div className="max-w-2xl mx-auto space-y-6">
      <Card>
        <CardHeader>
          <div className="flex items-center justify-between">
            <CardTitle className="text-xl flex items-center gap-2">
              {isPaid ? (
                <CheckCircle2 className="h-6 w-6 text-emerald-600" />
              ) : isFailed ? (
                <AlertCircle className="h-6 w-6 text-destructive" />
              ) : (
                <Clock className="h-6 w-6 text-amber-600" />
              )}
              Payment Status
            </CardTitle>
            <Badge variant="outline">{sub.status}</Badge>
          </div>
          <CardDescription className="text-xs">
            Subscription {sub.id} &bull; {sub.hotel_name || 'Partner Hotel'}
          </CardDescription>
        </CardHeader>

        <CardContent className="space-y-4 text-xs">
          <div className="p-4 rounded-lg border bg-muted/20 space-y-2">
            <div className="flex justify-between">
              <span className="text-muted-foreground">Order Reference</span>
              <span className="font-mono font-semibold">
                {sub.latest_order?.provider_order_id || 'Offline / Pending'}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-muted-foreground">Amount</span>
              <span className="font-bold">₹{(sub.amount_paise / 100).toFixed(0)}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-muted-foreground">Credits Issued</span>
              <span className="font-semibold">
                {sub.credits_issued ? `${sub.total_credits} credits issued` : 'Pending verified payment'}
              </span>
            </div>
            {latestPayment?.failure_reason && (
              <div className="pt-2 border-t text-destructive">
                Failure Reason: {latestPayment.failure_reason}
              </div>
            )}
          </div>

          {sub.payments.length > 0 && (
            <div className="space-y-2">
              <p className="font-semibold uppercase tracking-wider text-[10px] text-muted-foreground">
                Immutable Payment History
              </p>
              {sub.payments.map((p) => (
                <div key={p.id} className="p-2.5 rounded border flex justify-between items-center">
                  <div>
                    <p className="font-mono font-semibold">{p.reference}</p>
                    <p className="text-muted-foreground">
                      {p.payment_method} &bull; {new Date(p.created_at).toLocaleString()}
                    </p>
                  </div>
                  <Badge variant="outline">{p.status}</Badge>
                </div>
              ))}
            </div>
          )}

          <div className="flex flex-wrap gap-2 pt-2">
            <Button
              size="sm"
              variant="outline"
              disabled={isFetching}
              onClick={() => void refetch()}
              className="gap-1.5"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh Status
            </Button>

            {isPaid ? (
              <Link to={`/subscriptions/${sub.id}/confirmation`}>
                <Button size="sm" className="gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  View Confirmation
                </Button>
              </Link>
            ) : (
              <Link to={`/checkout?hotelId=${sub.hotel_id}&planId=${sub.meal_plan_id}`}>
                <Button size="sm" className="gap-1.5">
                  <CreditCard className="h-3.5 w-3.5" />
                  Retry Checkout
                </Button>
              </Link>
            )}

            <Link to="/student/subscriptions">
              <Button size="sm" variant="ghost">
                My Subscriptions
              </Button>
            </Link>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
