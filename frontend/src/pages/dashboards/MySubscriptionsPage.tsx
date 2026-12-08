import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Calendar, CreditCard, Plus, UtensilsCrossed } from 'lucide-react';
import { subscriptionPaymentService } from '@/services/subscriptionPaymentService';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { LoadingSpinner } from '@/components/common/LoadingSpinner';

const STATUS_BADGES: Record<string, string> = {
  ACTIVE: 'text-emerald-700 border-emerald-500/30 bg-emerald-500/10',
  PENDING_PAYMENT: 'text-amber-700 border-amber-500/30 bg-amber-500/10',
  EXPIRED: 'text-muted-foreground border-muted',
  CANCELLED: 'text-destructive border-destructive/30',
  SUSPENDED: 'text-destructive border-destructive/30',
  REFUNDED: 'text-blue-700 border-blue-500/30 bg-blue-500/10',
};

export function MySubscriptionsPage() {
  const queryClient = useQueryClient();

  const { data: subscriptions = [], isLoading } = useQuery({
    queryKey: ['my-subscriptions'],
    queryFn: subscriptionPaymentService.listMySubscriptions,
  });

  const cancelMutation = useMutation({
    mutationFn: (subscriptionId: string) =>
      subscriptionPaymentService.cancelSubscription(subscriptionId, 'Cancelled by student'),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['my-subscriptions'] });
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">My Meal Subscriptions</h1>
          <p className="text-sm text-muted-foreground">
            Track active passes, remaining credits, payment status, and validity periods across partner hotels.
          </p>
        </div>
        <Link to="/discover">
          <Button size="sm" className="gap-1.5">
            <Plus className="h-4 w-4" />
            New Subscription
          </Button>
        </Link>
      </div>

      {isLoading ? (
        <div className="py-12 flex justify-center">
          <LoadingSpinner size={32} />
        </div>
      ) : subscriptions.length === 0 ? (
        <Card className="p-8 text-center space-y-3">
          <CreditCard className="h-9 w-9 text-primary mx-auto" />
          <p className="font-semibold">No subscriptions yet</p>
          <p className="text-xs text-muted-foreground">
            Discover approved hotels and choose a weekly, monthly, or custom meal plan.
          </p>
          <Link to="/discover">
            <Button size="sm">Explore Hotels</Button>
          </Link>
        </Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {subscriptions.map((sub) => {
            const planName = String(sub.plan_snapshot?.name || 'Meal Plan');
            return (
              <Card key={sub.id} className="flex flex-col justify-between">
                <CardHeader className="pb-3">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <CardTitle className="text-base">{planName}</CardTitle>
                      <CardDescription className="text-xs">
                        {sub.hotel_name || sub.hotel_id}
                      </CardDescription>
                    </div>
                    <Badge variant="outline" className={STATUS_BADGES[sub.status] || ''}>
                      {sub.status}
                    </Badge>
                  </div>
                </CardHeader>
                <CardContent className="space-y-3 text-xs">
                  <div className="flex justify-between py-1 border-b">
                    <span className="text-muted-foreground flex items-center gap-1">
                      <UtensilsCrossed className="h-3.5 w-3.5 text-primary" />
                      Meals Remaining
                    </span>
                    <span className="font-bold">
                      {sub.meals_remaining} / {sub.total_credits}
                    </span>
                  </div>
                  <div className="flex justify-between py-1 border-b">
                    <span className="text-muted-foreground flex items-center gap-1">
                      <Calendar className="h-3.5 w-3.5 text-primary" />
                      Validity
                    </span>
                    <span className="font-mono">
                      {sub.starts_at.slice(0, 10)} → {sub.ends_at.slice(0, 10)}
                    </span>
                  </div>
                  <div className="flex justify-between py-1">
                    <span className="text-muted-foreground">Amount</span>
                    <span className="font-semibold">₹{(sub.amount_paise / 100).toFixed(0)}</span>
                  </div>

                  <div className="flex flex-wrap gap-2 pt-2">
                    {sub.status === 'PENDING_PAYMENT' && (
                      <Link to={`/payments/status/${sub.id}`}>
                        <Button size="sm">Complete / Check Payment</Button>
                      </Link>
                    )}
                    {sub.status === 'ACTIVE' && (
                      <>
                        <Link to="/student/wallet">
                          <Button size="sm">Meal Wallet &amp; Cancel</Button>
                        </Link>
                        <Link to={`/subscriptions/${sub.id}/confirmation`}>
                          <Button size="sm" variant="outline">
                            Pass Confirmation
                          </Button>
                        </Link>
                      </>
                    )}
                    {(sub.status === 'PENDING_PAYMENT' || sub.status === 'ACTIVE') && (
                      <Button
                        size="sm"
                        variant="ghost"
                        className="text-destructive"
                        disabled={cancelMutation.isPending}
                        onClick={() => cancelMutation.mutate(sub.id)}
                      >
                        Cancel
                      </Button>
                    )}
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
