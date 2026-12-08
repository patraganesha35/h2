import { useQuery } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import { CheckCircle2, CreditCard, UtensilsCrossed } from 'lucide-react';
import { subscriptionPaymentService } from '@/services/subscriptionPaymentService';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { LoadingSpinner } from '@/components/common/LoadingSpinner';

export function SubscriptionConfirmationPage() {
  const { subscriptionId } = useParams<{ subscriptionId: string }>();

  const { data: sub, isLoading } = useQuery({
    queryKey: ['subscription-confirmation', subscriptionId],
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

  const planName = String(sub.plan_snapshot?.name || 'Meal Subscription Plan');
  const mealTypes = (sub.plan_snapshot?.included_meal_types as string[]) || [];

  return (
    <div className="max-w-2xl mx-auto space-y-6">
      <Card className="border-emerald-500/40 bg-emerald-500/5">
        <CardHeader className="text-center space-y-2">
          <div className="h-12 w-12 rounded-2xl bg-emerald-500/15 text-emerald-600 flex items-center justify-center mx-auto">
            <CheckCircle2 className="h-7 w-7" />
          </div>
          <CardTitle className="text-2xl">Subscription Confirmed</CardTitle>
          <CardDescription className="text-xs">
            Your meal pass at {sub.hotel_name || 'partner hotel'} is verified and active.
          </CardDescription>
        </CardHeader>

        <CardContent className="space-y-4 text-xs">
          <div className="p-4 rounded-lg border bg-card space-y-2.5">
            <div className="flex justify-between">
              <span className="text-muted-foreground">Status</span>
              <Badge variant="outline" className="text-emerald-600 border-emerald-500/30">
                {sub.status}
              </Badge>
            </div>
            <div className="flex justify-between">
              <span className="text-muted-foreground">Plan</span>
              <span className="font-semibold">{planName}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-muted-foreground">Meals Remaining</span>
              <span className="font-bold text-sm">
                {sub.meals_remaining} / {sub.total_credits}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-muted-foreground">Validity Period</span>
              <span className="font-mono">
                {sub.starts_at.slice(0, 10)} → {sub.ends_at.slice(0, 10)}
              </span>
            </div>
            {mealTypes.length > 0 && (
              <div className="flex justify-between items-center">
                <span className="text-muted-foreground">Included Meals</span>
                <div className="flex gap-1">
                  {mealTypes.map((mt) => (
                    <Badge key={mt} variant="secondary" className="text-[10px]">
                      {mt}
                    </Badge>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div className="flex flex-wrap justify-center gap-3 pt-2">
            <Link to="/student/subscriptions">
              <Button className="gap-1.5">
                <CreditCard className="h-4 w-4" />
                View My Subscriptions
              </Button>
            </Link>
            <Link to="/student/menus">
              <Button variant="outline" className="gap-1.5">
                <UtensilsCrossed className="h-4 w-4" />
                Browse Daily Menus
              </Button>
            </Link>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
