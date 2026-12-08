import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertCircle, CheckCircle2, CreditCard, Plus } from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { menuPlanService } from '@/services/menuPlanService';
import { SubscriptionPlanCard } from '@/components/hotel/SubscriptionPlanCard';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import type {
  BillingModel,
  CreditExpiryPolicy,
  MealSelectionPolicy,
  PlanType,
  RolloverPolicy,
} from '@/types/menuPlan';

const ALL_WEEKDAYS = [
  'monday',
  'tuesday',
  'wednesday',
  'thursday',
  'friday',
  'saturday',
  'sunday',
];

export function MealPlansPage() {
  const { activeMembership } = useAuth();
  const queryClient = useQueryClient();
  const hotelId = activeMembership?.hotel_id;
  const canEdit =
    activeMembership?.role === 'HOTEL_OWNER' || activeMembership?.role === 'HOTEL_MANAGER';

  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [form, setForm] = useState({
    name: '',
    description: '',
    priceRupees: '3000',
    plan_type: 'MONTHLY' as PlanType,
    billing_model: 'FIXED_CREDIT' as BillingModel,
    included_meal_types: ['LUNCH', 'DINNER'] as string[],
    included_credits: '60',
    eligible_days: [...ALL_WEEKDAYS],
    duration_days: '30',
    meals_per_day: '2',
    credit_expiry_policy: 'EXPIRE_ON_END' as CreditExpiryPolicy,
    credit_grace_days: '0',
    rollover_policy: 'NO_ROLLOVER' as RolloverPolicy,
    max_rollover_credits: '0',
    cancellation_deadline_hours: '4',
    meal_selection_policy: 'DAILY_SELECTION' as MealSelectionPolicy,
    is_published: true,
  });

  const { data: mealTypes = [] } = useQuery({
    queryKey: ['hotel-meal-types', hotelId],
    queryFn: () => menuPlanService.listMealTypes(hotelId!),
    enabled: Boolean(hotelId),
  });

  const { data: plansPage } = useQuery({
    queryKey: ['hotel-plans-v4', hotelId],
    queryFn: () => menuPlanService.listPlans(hotelId!, { page_size: 50 }),
    enabled: Boolean(hotelId),
  });

  const createMutation = useMutation({
    mutationFn: () =>
      menuPlanService.createPlan(hotelId!, {
        name: form.name.trim(),
        description: form.description.trim(),
        price_paise: Math.max(100, Math.round(Number(form.priceRupees || 0) * 100)),
        plan_type: form.plan_type,
        billing_model: form.billing_model,
        included_meal_types: form.included_meal_types,
        included_credits:
          form.billing_model === 'FIXED_CREDIT' ? Number(form.included_credits || 1) : null,
        eligible_days: form.eligible_days,
        duration_days: Number(form.duration_days || 30),
        meals_per_day: Number(form.meals_per_day || 2),
        credit_expiry_policy: form.credit_expiry_policy,
        credit_grace_days:
          form.credit_expiry_policy === 'EXPIRE_AFTER_GRACE_DAYS'
            ? Number(form.credit_grace_days || 1)
            : 0,
        rollover_policy: form.rollover_policy,
        max_rollover_credits:
          form.rollover_policy === 'PARTIAL_ROLLOVER'
            ? Number(form.max_rollover_credits || 1)
            : 0,
        cancellation_deadline_hours: Number(form.cancellation_deadline_hours || 0),
        meal_selection_policy: form.meal_selection_policy,
        is_published: form.is_published,
      }),
    onSuccess: () => {
      setErrorMsg(null);
      setFeedback('Subscription meal plan created.');
      setForm((prev) => ({ ...prev, name: '', description: '' }));
      void queryClient.invalidateQueries({ queryKey: ['hotel-plans-v4', hotelId] });
    },
    onError: (err: any) => {
      setFeedback(null);
      const detail = err?.response?.data?.detail;
      const detailMsg = Array.isArray(detail) ? detail[0]?.msg : null;
      setErrorMsg(detailMsg || err?.response?.data?.message || 'Unable to create meal plan.');
    },
  });

  const togglePublishMutation = useMutation({
    mutationFn: ({ planId, nextPublished }: { planId: string; nextPublished: boolean }) =>
      menuPlanService.togglePlanPublish(hotelId!, planId, nextPublished),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['hotel-plans-v4', hotelId] });
    },
  });

  const handlePlanTypeChange = (nextType: PlanType) => {
    setForm((prev) => ({
      ...prev,
      plan_type: nextType,
      duration_days: nextType === 'WEEKLY' ? '7' : nextType === 'MONTHLY' ? '30' : '15',
    }));
  };

  const toggleSelection = (list: string[], value: string): string[] =>
    list.includes(value) ? list.filter((x) => x !== value) : [...list, value];

  if (!hotelId) {
    return (
      <Card className="p-8 text-center text-sm text-muted-foreground">
        Select an active hotel workspace to manage meal subscription plans.
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Meal Subscription Plans</h1>
        <p className="text-sm text-muted-foreground">
          Configure weekly, monthly, custom, fixed-credit, or calendar-based plans with rollover, expiry, cancellation, and meal selection policies.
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

      {canEdit && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base flex items-center gap-2">
              <Plus className="h-4 w-4 text-primary" />
              Create Subscription Plan
            </CardTitle>
            <CardDescription className="text-xs">
              Payment checkout is deferred to a later phase; plans defined here govern meal entitlements and discovery.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                createMutation.mutate();
              }}
              className="space-y-4"
            >
              <div className="grid gap-4 sm:grid-cols-3">
                <div className="space-y-1.5">
                  <Label htmlFor="plan-name">Plan Name</Label>
                  <Input
                    id="plan-name"
                    required
                    placeholder="Monthly Lunch & Dinner"
                    value={form.name}
                    onChange={(e) => setForm({ ...form, name: e.target.value })}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="plan-price">Price (₹)</Label>
                  <Input
                    id="plan-price"
                    type="number"
                    min="1"
                    value={form.priceRupees}
                    onChange={(e) => setForm({ ...form, priceRupees: e.target.value })}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="plan-type">Plan Cadence</Label>
                  <select
                    id="plan-type"
                    value={form.plan_type}
                    onChange={(e) => handlePlanTypeChange(e.target.value as PlanType)}
                    className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                  >
                    <option value="WEEKLY">Weekly</option>
                    <option value="MONTHLY">Monthly</option>
                    <option value="CUSTOM">Custom</option>
                  </select>
                </div>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="plan-desc">Description</Label>
                <Input
                  id="plan-desc"
                  required
                  placeholder="Includes lunch & dinner with daily meal customization."
                  value={form.description}
                  onChange={(e) => setForm({ ...form, description: e.target.value })}
                />
              </div>

              <div className="grid gap-4 sm:grid-cols-4">
                <div className="space-y-1.5">
                  <Label htmlFor="plan-billing">Billing Model</Label>
                  <select
                    id="plan-billing"
                    value={form.billing_model}
                    onChange={(e) =>
                      setForm({ ...form, billing_model: e.target.value as BillingModel })
                    }
                    className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                  >
                    <option value="FIXED_CREDIT">Fixed-Credit</option>
                    <option value="CALENDAR_BASED">Calendar-Based</option>
                  </select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="plan-validity">Validity (Days)</Label>
                  <Input
                    id="plan-validity"
                    type="number"
                    min="1"
                    max="365"
                    value={form.duration_days}
                    onChange={(e) => setForm({ ...form, duration_days: e.target.value })}
                  />
                </div>
                {form.billing_model === 'FIXED_CREDIT' && (
                  <div className="space-y-1.5">
                    <Label htmlFor="plan-credits">Included Credits</Label>
                    <Input
                      id="plan-credits"
                      type="number"
                      min="1"
                      value={form.included_credits}
                      onChange={(e) => setForm({ ...form, included_credits: e.target.value })}
                    />
                  </div>
                )}
                <div className="space-y-1.5">
                  <Label htmlFor="plan-cancel">Cancel Cutoff (Hours)</Label>
                  <Input
                    id="plan-cancel"
                    type="number"
                    min="0"
                    max="168"
                    value={form.cancellation_deadline_hours}
                    onChange={(e) =>
                      setForm({ ...form, cancellation_deadline_hours: e.target.value })
                    }
                  />
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-3">
                <div className="space-y-1.5">
                  <Label htmlFor="plan-expiry">Credit Expiry Policy</Label>
                  <select
                    id="plan-expiry"
                    value={form.credit_expiry_policy}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        credit_expiry_policy: e.target.value as CreditExpiryPolicy,
                      })
                    }
                    className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                  >
                    <option value="EXPIRE_ON_END">Expire on Period End</option>
                    <option value="EXPIRE_AFTER_GRACE_DAYS">Expire After Grace Days</option>
                    <option value="CARRY_FORWARD_LIMITED">Carry Forward Limited</option>
                  </select>
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="plan-rollover">Rollover Policy</Label>
                  <select
                    id="plan-rollover"
                    value={form.rollover_policy}
                    onChange={(e) =>
                      setForm({ ...form, rollover_policy: e.target.value as RolloverPolicy })
                    }
                    className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                  >
                    <option value="NO_ROLLOVER">No Rollover</option>
                    <option value="PARTIAL_ROLLOVER">Partial Rollover</option>
                    <option value="FULL_ROLLOVER">Full Rollover</option>
                  </select>
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="plan-selection">Meal Selection Policy</Label>
                  <select
                    id="plan-selection"
                    value={form.meal_selection_policy}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        meal_selection_policy: e.target.value as MealSelectionPolicy,
                      })
                    }
                    className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                  >
                    <option value="DAILY_SELECTION">Daily Meal Selection</option>
                    <option value="WEEKLY_SELECTION">Weekly Meal Selection</option>
                    <option value="FIXED_HOTEL_MENU">Fixed Hotel Menu</option>
                    <option value="HYBRID_SELECTION">Hybrid Selection</option>
                  </select>
                </div>
              </div>

              {form.credit_expiry_policy === 'EXPIRE_AFTER_GRACE_DAYS' && (
                <div className="max-w-xs space-y-1.5">
                  <Label htmlFor="plan-grace">Grace Days</Label>
                  <Input
                    id="plan-grace"
                    type="number"
                    min="1"
                    value={form.credit_grace_days}
                    onChange={(e) => setForm({ ...form, credit_grace_days: e.target.value })}
                  />
                </div>
              )}

              {form.rollover_policy === 'PARTIAL_ROLLOVER' && (
                <div className="max-w-xs space-y-1.5">
                  <Label htmlFor="plan-max-rollover">Max Rollover Credits</Label>
                  <Input
                    id="plan-max-rollover"
                    type="number"
                    min="1"
                    value={form.max_rollover_credits}
                    onChange={(e) =>
                      setForm({ ...form, max_rollover_credits: e.target.value })
                    }
                  />
                </div>
              )}

              <div className="space-y-1.5">
                <Label>Included Meal Types</Label>
                <div className="flex flex-wrap gap-2">
                  {(mealTypes.length > 0
                    ? mealTypes
                    : [
                        { code: 'BREAKFAST', name: 'Breakfast' },
                        { code: 'LUNCH', name: 'Lunch' },
                        { code: 'EVENING_SNACKS', name: 'Evening Snacks' },
                        { code: 'DINNER', name: 'Dinner' },
                      ]
                  ).map((mt) => {
                    const active = form.included_meal_types.includes(mt.code);
                    return (
                      <button
                        key={mt.code}
                        type="button"
                        onClick={() =>
                          setForm({
                            ...form,
                            included_meal_types: toggleSelection(form.included_meal_types, mt.code),
                          })
                        }
                        className={`px-2.5 py-1 rounded-md border text-xs ${
                          active
                            ? 'bg-primary text-primary-foreground border-primary'
                            : 'bg-background text-muted-foreground'
                        }`}
                      >
                        {mt.name}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="space-y-1.5">
                <Label>Eligible Service Days</Label>
                <div className="flex flex-wrap gap-1.5">
                  {ALL_WEEKDAYS.map((day) => {
                    const active = form.eligible_days.includes(day);
                    return (
                      <button
                        key={day}
                        type="button"
                        onClick={() =>
                          setForm({
                            ...form,
                            eligible_days: toggleSelection(form.eligible_days, day),
                          })
                        }
                        className={`px-2.5 py-1 rounded-md border text-xs capitalize ${
                          active
                            ? 'bg-primary/15 text-primary border-primary/40 font-semibold'
                            : 'bg-background text-muted-foreground'
                        }`}
                      >
                        {day.slice(0, 3)}
                      </button>
                    );
                  })}
                </div>
              </div>

              <Button
                type="submit"
                disabled={createMutation.isPending || !form.name.trim() || !form.description.trim()}
                className="gap-1.5"
              >
                <CreditCard className="h-4 w-4" />
                {createMutation.isPending ? 'Creating Plan...' : 'Create Meal Plan'}
              </Button>
            </form>
          </CardContent>
        </Card>
      )}

      {/* Plan Cards Grid */}
      <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
        {(plansPage?.items || []).map((plan) => (
          <SubscriptionPlanCard
            key={plan.id}
            plan={plan}
            canManage={canEdit}
            onTogglePublish={(planId, nextPublished) =>
              togglePublishMutation.mutate({ planId, nextPublished })
            }
          />
        ))}
      </div>
    </div>
  );
}
