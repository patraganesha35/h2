import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import {
  CheckCircle2,
  CreditCard,
  ExternalLink,
  Receipt,
  RotateCcw,
  XCircle,
} from 'lucide-react';
import { subscriptionPaymentService } from '@/services/subscriptionPaymentService';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { LoadingSpinner } from '@/components/common/LoadingSpinner';

const PAYMENT_STATUS_STYLE: Record<string, string> = {
  CAPTURED: 'text-emerald-700 border-emerald-500/30 bg-emerald-500/10',
  PAID: 'text-emerald-700 border-emerald-500/30 bg-emerald-500/10',
  RECORDED_OFFLINE: 'text-blue-700 border-blue-500/30 bg-blue-500/10',
  FAILED: 'text-destructive border-destructive/30 bg-destructive/10',
};

export function StudentPaymentsPage() {
  const { data: payments = [], isLoading, isError } = useQuery({
    queryKey: ['student-my-payments'],
    queryFn: subscriptionPaymentService.listMyPayments,
    retry: false,
  });

  const totalSpentPaise = payments
    .filter((p) => p.status !== 'FAILED')
    .reduce((sum, p) => sum + p.amount_paise, 0);

  return (
    <div className="space-y-6 max-w-5xl mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <CreditCard className="h-6 w-6 text-primary" />
            Payments &amp; Receipts
          </h1>
          <p className="text-sm text-muted-foreground">
            Immutable history of your Razorpay checkouts, hotel offline payments, and processed refunds.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <div className="px-3 py-1.5 rounded-lg border bg-card text-xs">
            <span className="text-muted-foreground mr-1.5">Total Paid:</span>
            <strong className="font-mono text-foreground">
              ₹{(totalSpentPaise / 100).toLocaleString('en-IN', { minimumFractionDigits: 2 })}
            </strong>
          </div>
          <Link to="/student/explore">
            <Button size="sm">Browse Plans</Button>
          </Link>
        </div>
      </div>

      {isLoading ? (
        <div className="py-12 flex justify-center">
          <LoadingSpinner size={32} />
        </div>
      ) : isError ? (
        <Card className="p-6 text-center text-xs text-destructive">
          Unable to load your payment records right now.
        </Card>
      ) : payments.length === 0 ? (
        <Card className="p-10 text-center space-y-3">
          <Receipt className="h-9 w-9 text-muted-foreground mx-auto" />
          <p className="font-semibold text-sm">No payment records found</p>
          <p className="text-xs text-muted-foreground max-w-md mx-auto">
            Once you subscribe to a meal plan, all online and offline payment receipts appear here automatically.
          </p>
          <Link to="/student/explore">
            <Button size="sm" variant="outline">
              Explore Hotels &amp; Plans
            </Button>
          </Link>
        </Card>
      ) : (
        <div className="space-y-3">
          {payments.map((pay) => (
            <Card key={pay.id}>
              <CardHeader className="pb-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div>
                  <CardTitle className="text-base flex items-center gap-2">
                    <span>{pay.hotel_name}</span>
                    {pay.plan_name && (
                      <Badge variant="secondary" className="text-[11px]">
                        {pay.plan_name}
                      </Badge>
                    )}
                  </CardTitle>
                  <CardDescription className="text-xs font-mono mt-0.5">
                    Ref: {pay.reference} &bull; Method: {pay.payment_method}
                    {pay.is_manual ? ' (Offline)' : ` (${pay.provider})`}
                  </CardDescription>
                </div>
                <div className="flex items-center gap-2 self-start sm:self-center">
                  <span className="text-base font-bold font-mono">
                    ₹{(pay.amount_paise / 100).toFixed(2)}
                  </span>
                  <Badge
                    variant="outline"
                    className={`gap-1 ${PAYMENT_STATUS_STYLE[pay.status] || ''}`}
                  >
                    {pay.status === 'FAILED' ? (
                      <XCircle className="h-3 w-3" />
                    ) : (
                      <CheckCircle2 className="h-3 w-3" />
                    )}
                    {pay.status}
                  </Badge>
                </div>
              </CardHeader>
              <CardContent className="pt-0 space-y-2 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2 text-muted-foreground">
                  <span>{new Date(pay.created_at).toLocaleString()}</span>
                  {pay.subscription_id && (
                    <Link
                      to={`/payments/status/${pay.subscription_id}`}
                      className="inline-flex items-center gap-1 text-primary hover:underline font-medium"
                    >
                      View Order Status
                      <ExternalLink className="h-3 w-3" />
                    </Link>
                  )}
                </div>
                {pay.failure_reason && (
                  <p className="text-destructive">Failure Reason: {pay.failure_reason}</p>
                )}
                {pay.refunds && pay.refunds.length > 0 && (
                  <div className="pt-2 border-t space-y-1">
                    {pay.refunds.map((rf) => (
                      <div
                        key={rf.id}
                        className="flex items-center justify-between p-2 rounded bg-muted/40 font-mono text-[11px]"
                      >
                        <span className="inline-flex items-center gap-1 text-amber-700">
                          <RotateCcw className="h-3 w-3" />
                          Refund ({rf.status}): {rf.reason}
                        </span>
                        <strong>-₹{(rf.amount_paise / 100).toFixed(2)}</strong>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
