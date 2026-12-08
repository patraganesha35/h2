import { Calendar, CheckCircle2, Clock, RefreshCw, ShieldCheck, Utensils } from 'lucide-react';
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import type { MealPlanV4 } from '@/types/menuPlan';

interface SubscriptionPlanCardProps {
  plan: MealPlanV4;
  canManage?: boolean;
  onTogglePublish?: (planId: string, nextPublished: boolean) => void;
  onSubscribe?: (plan: MealPlanV4) => void;
}

const LABEL_MAP: Record<string, string> = {
  WEEKLY: 'Weekly Plan',
  MONTHLY: 'Monthly Plan',
  CUSTOM: 'Custom Plan',
  FIXED_CREDIT: 'Fixed-Credit',
  CALENDAR_BASED: 'Calendar-Based',
  EXPIRE_ON_END: 'Expires at period end',
  EXPIRE_AFTER_GRACE_DAYS: 'Grace period expiry',
  CARRY_FORWARD_LIMITED: 'Limited carry-forward',
  NO_ROLLOVER: 'No rollover',
  PARTIAL_ROLLOVER: 'Partial rollover',
  FULL_ROLLOVER: 'Full rollover',
  DAILY_SELECTION: 'Daily selection',
  WEEKLY_SELECTION: 'Weekly selection',
  FIXED_HOTEL_MENU: 'Fixed hotel menu',
  HYBRID_SELECTION: 'Hybrid selection',
};

export function SubscriptionPlanCard({
  plan,
  canManage,
  onTogglePublish,
  onSubscribe,
}: SubscriptionPlanCardProps) {
  const priceRupees = (plan.price_paise / 100).toLocaleString('en-IN', {
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  });

  return (
    <Card className="flex flex-col justify-between border-primary/20 hover:border-primary/40 transition-all shadow-sm">
      <CardHeader className="space-y-3">
        <div className="flex items-start justify-between gap-2">
          <div className="flex flex-wrap gap-1.5">
            <Badge variant="outline" className="text-[10px] border-primary/30 text-primary">
              {LABEL_MAP[plan.plan_type] || plan.plan_type}
            </Badge>
            <Badge variant="secondary" className="text-[10px]">
              {LABEL_MAP[plan.billing_model] || plan.billing_model}
            </Badge>
          </div>
          {canManage && (
            <Badge
              variant="outline"
              className={
                plan.is_published
                  ? 'text-[10px] text-emerald-600 border-emerald-500/30'
                  : 'text-[10px] text-amber-600 border-amber-500/30'
              }
            >
              {plan.is_published ? 'Published' : 'Draft'}
            </Badge>
          )}
        </div>

        <div>
          <CardTitle className="text-lg">{plan.name}</CardTitle>
          {plan.description && (
            <CardDescription className="text-xs mt-1">{plan.description}</CardDescription>
          )}
        </div>

        <div className="flex items-baseline gap-1.5 pt-1">
          <span className="text-3xl font-extrabold tracking-tight">₹{priceRupees}</span>
          <span className="text-xs text-muted-foreground">/ {plan.duration_days} days</span>
        </div>
      </CardHeader>

      <CardContent className="space-y-3 text-xs">
        <div className="space-y-1.5">
          <p className="font-semibold text-muted-foreground uppercase tracking-wider text-[10px]">
            Included Meal Types
          </p>
          <div className="flex flex-wrap gap-1.5">
            {plan.included_meal_types.map((mt) => (
              <Badge key={mt} variant="outline" className="text-[10px] font-mono">
                {mt.replace(/_/g, ' ')}
              </Badge>
            ))}
          </div>
        </div>

        <div className="rounded-lg border bg-muted/20 p-3 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-muted-foreground flex items-center gap-1.5">
              <Utensils className="h-3.5 w-3.5 text-primary" />
              Allowance
            </span>
            <span className="font-semibold">
              {plan.billing_model === 'FIXED_CREDIT'
                ? `${plan.included_credits ?? 0} meal credits`
                : `${plan.eligible_days.length} service days/wk`}
            </span>
          </div>

          <div className="flex items-center justify-between">
            <span className="text-muted-foreground flex items-center gap-1.5">
              <Calendar className="h-3.5 w-3.5 text-primary" />
              Selection Mode
            </span>
            <span className="font-medium">
              {LABEL_MAP[plan.meal_selection_policy] || plan.meal_selection_policy}
            </span>
          </div>

          <div className="flex items-center justify-between">
            <span className="text-muted-foreground flex items-center gap-1.5">
              <ShieldCheck className="h-3.5 w-3.5 text-primary" />
              Credit Expiry
            </span>
            <span className="font-medium">
              {LABEL_MAP[plan.credit_expiry_policy] || plan.credit_expiry_policy}
              {plan.credit_grace_days > 0 ? ` (+${plan.credit_grace_days}d)` : ''}
            </span>
          </div>

          <div className="flex items-center justify-between">
            <span className="text-muted-foreground flex items-center gap-1.5">
              <RefreshCw className="h-3.5 w-3.5 text-primary" />
              Rollover
            </span>
            <span className="font-medium">
              {LABEL_MAP[plan.rollover_policy] || plan.rollover_policy}
              {plan.rollover_policy === 'PARTIAL_ROLLOVER'
                ? ` (max ${plan.max_rollover_credits})`
                : ''}
            </span>
          </div>

          <div className="flex items-center justify-between">
            <span className="text-muted-foreground flex items-center gap-1.5">
              <Clock className="h-3.5 w-3.5 text-primary" />
              Cancel Cutoff
            </span>
            <span className="font-medium">{plan.cancellation_deadline_hours}h before meal</span>
          </div>
        </div>
      </CardContent>

      {(canManage && onTogglePublish) || onSubscribe ? (
        <CardFooter className="pt-0 flex flex-col gap-2">
          {onSubscribe && plan.is_published && (
            <Button
              size="sm"
              className="w-full"
              onClick={() => onSubscribe(plan)}
            >
              Subscribe to Plan
            </Button>
          )}
          {canManage && onTogglePublish && (
            <Button
              variant={plan.is_published ? 'outline' : 'default'}
              size="sm"
              className="w-full gap-1.5"
              onClick={() => onTogglePublish(plan.id, !plan.is_published)}
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              {plan.is_published ? 'Unpublish Plan' : 'Publish Plan'}
            </Button>
          )}
        </CardFooter>
      ) : null}
    </Card>
  );
}
