import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertCircle,
  CalendarClock,
  CheckCircle2,
  RotateCcw,
  Search,
  UtensilsCrossed,
  XCircle,
} from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { menuPlanService } from '@/services/menuPlanService';
import { creditService } from '@/services/creditService';
import { StudentMenuBrowser } from '@/components/hotel/StudentMenuBrowser';
import { SubscriptionPlanCard } from '@/components/hotel/SubscriptionPlanCard';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { LoadingSpinner } from '@/components/common/LoadingSpinner';
import type { MealCancellationConfirmation, UpcomingMealSlot } from '@/types/credit';

const MEAL_STATUS_STYLE: Record<string, string> = {
  AVAILABLE: 'text-muted-foreground border-border',
  RESERVED: 'text-primary border-primary/40 bg-primary/10',
  CANCELLED: 'text-blue-700 border-blue-500/30 bg-blue-500/10',
  CONSUMED: 'text-emerald-700 border-emerald-500/30 bg-emerald-500/10',
  HOTEL_CLOSED: 'text-amber-700 border-amber-500/30 bg-amber-500/10',
};

export function StudentMenusPage() {
  const { user, activeMembership } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const studentMemberships = (user?.memberships || []).filter(
    (m) => m.is_active && m.role === 'STUDENT'
  );
  const defaultHotelId = activeMembership?.hotel_id || studentMemberships[0]?.hotel_id || '';
  const [selectedHotelId, setSelectedHotelId] = useState(defaultHotelId);
  const hotelId = selectedHotelId || defaultHotelId;

  const [confirmingSlot, setConfirmingSlot] = useState<UpcomingMealSlot | null>(null);
  const [cancelReason, setCancelReason] = useState('');
  const [cancelResult, setCancelResult] = useState<MealCancellationConfirmation | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [actionErr, setActionErr] = useState<string | null>(null);

  const { data: plans = [] } = useQuery({
    queryKey: ['student-hotel-plans', hotelId],
    queryFn: () => menuPlanService.browsePublicPlans(hotelId),
    enabled: Boolean(hotelId),
    retry: false,
  });

  const { data: upcomingMeals = [], isLoading: slotsLoading } = useQuery({
    queryKey: ['student-my-meals-upcoming'],
    queryFn: async () => {
      try {
        return await creditService.listUpcomingMeals(7);
      } catch {
        return [];
      }
    },
    retry: false,
  });

  const refreshMealState = () => {
    void queryClient.invalidateQueries({ queryKey: ['student-my-meals-upcoming'] });
    void queryClient.invalidateQueries({ queryKey: ['student-upcoming-meals'] });
    void queryClient.invalidateQueries({ queryKey: ['student-meal-wallet'] });
    void queryClient.invalidateQueries({ queryKey: ['student-home-upcoming-meals'] });
  };

  const bookMutation = useMutation({
    mutationFn: (slot: UpcomingMealSlot) =>
      creditService.bookUpcomingMeal({
        subscription_id: slot.subscription_id,
        meal_date: slot.meal_date,
        meal_type: slot.meal_type,
      }),
    onSuccess: (res) => {
      setActionErr(null);
      setActionMsg(
        `Meal selected for ${res.meal_type.replace(/_/g, ' ')} on ${res.meal_date} (${res.hotel_name}).`
      );
      refreshMealState();
    },
    onError: (err: any) => {
      setActionMsg(null);
      setActionErr(err?.response?.data?.message || 'Unable to select this meal slot.');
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
      setActionErr(null);
      setActionMsg(null);
      setConfirmingSlot(null);
      setCancelReason('');
      setCancelResult(res);
      refreshMealState();
    },
    onError: (err: any) => {
      setCancelResult(null);
      setActionErr(err?.response?.data?.message || 'Unable to cancel meal.');
    },
  });

  if (!hotelId) {
    return (
      <Card className="p-8 text-center space-y-4">
        <UtensilsCrossed className="h-10 w-10 text-primary mx-auto" />
        <h1 className="text-xl font-bold">No Active Hotel Membership</h1>
        <p className="text-sm text-muted-foreground max-w-md mx-auto">
          Explore approved partner hotels to subscribe to a meal plan and manage your daily &amp; weekly meals.
        </p>
        <Link to="/student/explore">
          <Button className="gap-1.5">
            <Search className="h-4 w-4" />
            Explore Hotels
          </Button>
        </Link>
      </Card>
    );
  }

  const activeHotelName =
    studentMemberships.find((m) => m.hotel_id === hotelId)?.hotel_name ||
    activeMembership?.hotel_name ||
    'Partner Hotel';

  return (
    <div className="space-y-8 max-w-6xl mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">
            {activeHotelName} — My Meals &amp; Menus
          </h1>
          <p className="text-sm text-muted-foreground">
            Switch between daily and weekly menus, select meals, track deadlines, and cancel meals before cutoff.
          </p>
        </div>

        {studentMemberships.length > 1 && (
          <select
            aria-label="Select subscribed hotel"
            value={hotelId}
            onChange={(e) => setSelectedHotelId(e.target.value)}
            className="flex h-9 rounded-md border border-input bg-background px-3 text-xs font-medium"
          >
            {studentMemberships.map((m) => (
              <option key={m.id} value={m.hotel_id}>
                {m.hotel_name}
              </option>
            ))}
          </select>
        )}
      </div>

      {/* My Upcoming & Selected Meals with Cancellation Deadlines */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base flex items-center gap-2">
            <CalendarClock className="h-4 w-4 text-primary" />
            Selected &amp; Upcoming Meals (Next 7 Days)
          </CardTitle>
          <CardDescription className="text-xs">
            View meal status, hotel-local cancellation deadlines, reserve slots, or cancel before cutoff to restore 1 credit.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3 text-xs">
          {cancelResult && (
            <div
              role="status"
              className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-emerald-800 space-y-1"
            >
              <div className="font-semibold flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                Meal Cancelled &bull; +{cancelResult.credits_restored} Credit Restored
              </div>
              <p>{cancelResult.message}</p>
            </div>
          )}

          {actionMsg && (
            <div className="p-3 rounded-lg bg-primary/10 border border-primary/30 flex items-center gap-2">
              <CheckCircle2 className="h-4 w-4 text-primary shrink-0" />
              <span>{actionMsg}</span>
            </div>
          )}

          {actionErr && (
            <div
              role="alert"
              className="p-3 rounded-lg bg-destructive/10 border border-destructive/30 text-destructive flex items-center gap-2"
            >
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{actionErr}</span>
            </div>
          )}

          {confirmingSlot && (
            <div className="p-4 rounded-xl border border-amber-500/40 bg-amber-500/5 space-y-3">
              <div className="flex items-center gap-2 font-semibold text-sm">
                <RotateCcw className="h-4 w-4 text-amber-600" />
                Cancel {confirmingSlot.meal_type.replace(/_/g, ' ')} on {confirmingSlot.meal_date}
              </div>
              <p className="text-muted-foreground">
                Deadline: {confirmingSlot.deadline_local_display} ({confirmingSlot.hotel_timezone}).
                Cancelling before cutoff restores 1 credit immediately.
              </p>
              <div className="flex flex-col sm:flex-row gap-2">
                <Input
                  placeholder="Optional cancellation reason..."
                  value={cancelReason}
                  onChange={(e) => setCancelReason(e.target.value)}
                />
                <Button
                  size="sm"
                  variant="destructive"
                  disabled={cancelMutation.isPending}
                  onClick={() => cancelMutation.mutate(confirmingSlot)}
                >
                  Confirm Cancellation
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    setConfirmingSlot(null);
                    setCancelReason('');
                  }}
                >
                  Keep Meal
                </Button>
              </div>
            </div>
          )}

          {slotsLoading ? (
            <LoadingSpinner size={24} />
          ) : upcomingMeals.length === 0 ? (
            <p className="text-muted-foreground py-3">
              No scheduled meal slots yet. Select a daily/weekly menu dish below or subscribe to an eligible plan.
            </p>
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {upcomingMeals.map((slot) => (
                <div
                  key={`${slot.subscription_id}-${slot.meal_date}-${slot.meal_type}`}
                  className="p-3 rounded-lg border flex flex-col justify-between gap-2.5"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="space-y-0.5">
                      <p className="font-semibold text-sm">
                        {slot.hotel_name} &bull; {slot.meal_type.replace(/_/g, ' ')}
                      </p>
                      <p className="text-muted-foreground font-mono text-[11px]">
                        {slot.meal_date} ({slot.service_start}–{slot.service_end})
                      </p>
                      <p className="text-muted-foreground text-[11px]">
                        Cancel deadline: <strong>{slot.deadline_local_display}</strong>
                      </p>
                    </div>
                    <Badge
                      variant="outline"
                      className={`text-[10px] shrink-0 ${MEAL_STATUS_STYLE[slot.status] || ''}`}
                    >
                      {slot.status}
                    </Badge>
                  </div>

                  {slot.block_reason && (
                    <p className="text-[11px] text-amber-700">{slot.block_reason}</p>
                  )}

                  <div className="flex flex-wrap gap-2">
                    {slot.can_book && (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={bookMutation.isPending}
                        onClick={() => bookMutation.mutate(slot)}
                        className="h-7 text-xs"
                      >
                        Select Slot
                      </Button>
                    )}
                    {slot.can_cancel && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => {
                          setActionErr(null);
                          setCancelResult(null);
                          setConfirmingSlot(slot);
                        }}
                        className="h-7 text-xs gap-1 text-destructive border-destructive/30 hover:bg-destructive/10"
                      >
                        <XCircle className="h-3 w-3" />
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

      {/* Daily & Weekly Menu Browser + Dish Selection */}
      <StudentMenuBrowser hotelId={hotelId} allowSelection={true} />

      {plans.length > 0 && (
        <div className="space-y-4">
          <h2 className="text-lg font-bold tracking-tight">Available Subscription Plans</h2>
          <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
            {plans.map((plan) => (
              <SubscriptionPlanCard
                key={plan.id}
                plan={plan}
                onSubscribe={(selected) =>
                  navigate(`/checkout?hotelId=${hotelId}&planId=${selected.id}`)
                }
              />
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
