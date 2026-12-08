import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertCircle,
  Calendar,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Lock,
  Plus,
  Sparkles,
} from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { menuPlanService } from '@/services/menuPlanService';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import type { CustomizationOption } from '@/types/menuPlan';

function toISODate(d: Date): string {
  return d.toISOString().slice(0, 10);
}

function addDays(base: Date, days: number): Date {
  const copy = new Date(base);
  copy.setDate(copy.getDate() + days);
  return copy;
}

interface DraftSlotItem {
  food_item_id: string;
  is_available: boolean;
  max_portions: string;
  customization_name: string;
  customization_choices: string;
}

export function MenuCalendarPage() {
  const { activeMembership } = useAuth();
  const queryClient = useQueryClient();
  const hotelId = activeMembership?.hotel_id;
  const canEdit =
    activeMembership?.role === 'HOTEL_OWNER' || activeMembership?.role === 'HOTEL_MANAGER';

  const todayISO = toISODate(new Date());
  const [weekStart, setWeekStart] = useState<Date>(() => new Date());
  const [selectedDate, setSelectedDate] = useState<string>(todayISO);
  const [selectedMealType, setSelectedMealType] = useState<string>('LUNCH');
  const [title, setTitle] = useState('');
  const [notes, setNotes] = useState('');
  const [isPublished, setIsPublished] = useState(true);
  const [applyToWeek, setApplyToWeek] = useState(false);
  const [selectedItems, setSelectedItems] = useState<DraftSlotItem[]>([]);
  const [customMealName, setCustomMealName] = useState('');
  const [customMealCode, setCustomMealCode] = useState('');
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const weekDates = useMemo(
    () => Array.from({ length: 7 }, (_, i) => toISODate(addDays(weekStart, i))),
    [weekStart]
  );

  const { data: mealTypes = [] } = useQuery({
    queryKey: ['hotel-meal-types', hotelId],
    queryFn: () => menuPlanService.listMealTypes(hotelId!),
    enabled: Boolean(hotelId),
  });

  const { data: foodPage } = useQuery({
    queryKey: ['hotel-food-items-active', hotelId],
    queryFn: () =>
      menuPlanService.listFoodItems(hotelId!, { include_archived: false, page_size: 100 }),
    enabled: Boolean(hotelId),
  });

  const { data: calendarMenus = [] } = useQuery({
    queryKey: ['hotel-menu-calendar', hotelId, weekDates[0], weekDates[6]],
    queryFn: () =>
      menuPlanService.getMenuCalendar(hotelId!, {
        start_date: weekDates[0],
        end_date: weekDates[6],
      }),
    enabled: Boolean(hotelId),
  });

  const isSelectedDatePast = selectedDate < todayISO;

  const customMealMutation = useMutation({
    mutationFn: () =>
      menuPlanService.createMealType(hotelId!, {
        code: customMealCode || customMealName,
        name: customMealName,
      }),
    onSuccess: (created) => {
      setCustomMealName('');
      setCustomMealCode('');
      setSelectedMealType(created.code);
      setErrorMsg(null);
      setFeedback(`Added custom meal type "${created.name}".`);
      void queryClient.invalidateQueries({ queryKey: ['hotel-meal-types', hotelId] });
    },
    onError: (err: any) => {
      setErrorMsg(err?.response?.data?.message || 'Unable to add custom meal type.');
    },
  });

  const publishMutation = useMutation({
    mutationFn: async () => {
      const itemsPayload = selectedItems.map((si, idx) => {
        const customOptions: CustomizationOption[] =
          si.customization_name.trim() && si.customization_choices.trim()
            ? [
                {
                  name: si.customization_name.trim(),
                  choices: si.customization_choices
                    .split(',')
                    .map((s) => s.trim())
                    .filter(Boolean),
                  required: false,
                  max_select: 1,
                },
              ]
            : [];

        return {
          food_item_id: si.food_item_id,
          is_available: si.is_available,
          max_portions: si.max_portions ? Number(si.max_portions) : null,
          customization_options: customOptions,
          sort_order: idx,
        };
      });

      if (applyToWeek) {
        return menuPlanService.createWeeklyMenus(hotelId!, {
          start_date: selectedDate,
          slots: Array.from({ length: 7 }, (_, dayOffset) => ({
            day_offset: dayOffset,
            meal_type: selectedMealType,
            title: title.trim() || undefined,
            notes: notes.trim() || undefined,
            is_published: isPublished,
            items: itemsPayload,
          })),
        });
      }

      return menuPlanService.upsertDailyMenu(hotelId!, {
        menu_date: selectedDate,
        meal_type: selectedMealType,
        title: title.trim() || undefined,
        notes: notes.trim() || undefined,
        is_published: isPublished,
        items: itemsPayload,
      });
    },
    onSuccess: () => {
      setErrorMsg(null);
      setFeedback(
        applyToWeek ? '7-day weekly menu published!' : 'Daily menu published successfully!'
      );
      void queryClient.invalidateQueries({ queryKey: ['hotel-menu-calendar', hotelId] });
    },
    onError: (err: any) => {
      setFeedback(null);
      setErrorMsg(err?.response?.data?.message || 'Unable to publish menu.');
    },
  });

  const addFoodToDraft = (foodId: string) => {
    if (selectedItems.some((s) => s.food_item_id === foodId)) return;
    setSelectedItems([
      ...selectedItems,
      {
        food_item_id: foodId,
        is_available: true,
        max_portions: '',
        customization_name: '',
        customization_choices: '',
      },
    ]);
  };

  const foodsById = useMemo(() => {
    const map: Record<string, { name: string; is_vegetarian: boolean }> = {};
    for (const f of foodPage?.items || []) {
      map[f.id] = { name: f.name, is_vegetarian: f.is_vegetarian };
    }
    return map;
  }, [foodPage]);

  if (!hotelId) {
    return (
      <Card className="p-8 text-center text-sm text-muted-foreground">
        Select an active hotel workspace to manage menus.
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Menu Calendar &amp; Meal Types</h1>
          <p className="text-sm text-muted-foreground">
            Publish daily or 7-day weekly menus. Past published menus remain locked for historical accuracy.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Button
            size="sm"
            variant="outline"
            onClick={() => setWeekStart((d) => addDays(d, -7))}
          >
            <ChevronLeft className="h-4 w-4" />
          </Button>
          <Button size="sm" variant="outline" onClick={() => setWeekStart(new Date())}>
            This Week
          </Button>
          <Button
            size="sm"
            variant="outline"
            onClick={() => setWeekStart((d) => addDays(d, 7))}
          >
            <ChevronRight className="h-4 w-4" />
          </Button>
        </div>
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

      {/* 7-Day Calendar Grid */}
      <div className="grid gap-3 md:grid-cols-7">
        {weekDates.map((d) => {
          const dayMenus = calendarMenus.filter((m) => m.menu_date === d);
          const isPast = d < todayISO;
          const isSelected = d === selectedDate;
          return (
            <Card
              key={d}
              onClick={() => setSelectedDate(d)}
              className={`cursor-pointer transition-all ${
                isSelected ? 'border-primary ring-1 ring-primary' : 'hover:border-primary/40'
              } ${isPast ? 'bg-muted/30' : ''}`}
            >
              <CardHeader className="p-3 pb-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold">{d.slice(5)}</span>
                  {isPast && <Lock className="h-3 w-3 text-muted-foreground" />}
                </div>
                <p className="text-[10px] text-muted-foreground">
                  {new Date(`${d}T00:00:00`).toLocaleDateString('en-US', { weekday: 'short' })}
                </p>
              </CardHeader>
              <CardContent className="p-3 pt-0 space-y-1.5">
                {dayMenus.length === 0 ? (
                  <p className="text-[10px] text-muted-foreground">No menus</p>
                ) : (
                  dayMenus.map((m) => (
                    <div
                      key={m.id}
                      className="p-1.5 rounded bg-primary/10 text-[10px] space-y-0.5 border border-primary/20"
                    >
                      <div className="font-semibold truncate">{m.meal_type}</div>
                      <div className="text-muted-foreground truncate">
                        {m.items.length} item(s)
                      </div>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
          );
        })}
      </div>

      {/* Composer + Custom Meal Types */}
      {canEdit && (
        <div className="grid gap-6 lg:grid-cols-12">
          <Card className="lg:col-span-8">
            <CardHeader>
              <div className="flex items-center justify-between">
                <CardTitle className="text-base flex items-center gap-2">
                  <Calendar className="h-4 w-4 text-primary" />
                  Menu Composer ({selectedDate})
                </CardTitle>
                {isSelectedDatePast && (
                  <Badge variant="outline" className="gap-1 text-amber-700 border-amber-500/30">
                    <Lock className="h-3 w-3" />
                    Historical Date Locked
                  </Badge>
                )}
              </div>
              <CardDescription className="text-xs">
                Add multiple food items, toggle per-menu availability, and attach optional customizations.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-3">
                <div className="space-y-1.5">
                  <Label htmlFor="menu-date">Menu Date</Label>
                  <Input
                    id="menu-date"
                    type="date"
                    value={selectedDate}
                    onChange={(e) => setSelectedDate(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="menu-meal-type">Meal Type</Label>
                  <select
                    id="menu-meal-type"
                    value={selectedMealType}
                    onChange={(e) => setSelectedMealType(e.target.value)}
                    className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                  >
                    {(mealTypes.length > 0
                      ? mealTypes
                      : [
                          { code: 'BREAKFAST', name: 'Breakfast' },
                          { code: 'LUNCH', name: 'Lunch' },
                          { code: 'EVENING_SNACKS', name: 'Evening Snacks' },
                          { code: 'DINNER', name: 'Dinner' },
                        ]
                    ).map((mt) => (
                      <option key={mt.code} value={mt.code}>
                        {mt.name} ({mt.code})
                      </option>
                    ))}
                  </select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="menu-title">Menu Title (optional)</Label>
                  <Input
                    id="menu-title"
                    placeholder="Chef's Special Thali"
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                  />
                </div>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="menu-notes">Notes (optional)</Label>
                <Input
                  id="menu-notes"
                  placeholder="Jain / low-spice options available on request."
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                />
              </div>

              {/* Add Food Items from Catalog */}
              <div className="space-y-2">
                <Label>Add Food Items from Catalog</Label>
                <div className="flex flex-wrap gap-1.5">
                  {(foodPage?.items || []).map((food) => (
                    <Button
                      key={food.id}
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={isSelectedDatePast}
                      onClick={() => addFoodToDraft(food.id)}
                      className="text-xs h-8 gap-1"
                    >
                      <Plus className="h-3 w-3" />
                      {food.name}
                    </Button>
                  ))}
                </div>
              </div>

              {/* Draft Items Configuration */}
              {selectedItems.length > 0 && (
                <div className="space-y-2">
                  {selectedItems.map((si, idx) => {
                    const meta = foodsById[si.food_item_id];
                    return (
                      <div
                        key={si.food_item_id}
                        className="p-3 rounded-lg border bg-muted/20 space-y-2 text-xs"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-semibold">{meta?.name || si.food_item_id}</span>
                          <Button
                            type="button"
                            size="sm"
                            variant="ghost"
                            onClick={() =>
                              setSelectedItems(selectedItems.filter((_, i) => i !== idx))
                            }
                            className="h-6 text-[11px] text-destructive"
                          >
                            Remove
                          </Button>
                        </div>
                        <div className="grid gap-2 sm:grid-cols-3">
                          <label className="flex items-center gap-1.5 cursor-pointer">
                            <input
                              type="checkbox"
                              checked={si.is_available}
                              onChange={(e) => {
                                const next = [...selectedItems];
                                next[idx] = { ...si, is_available: e.target.checked };
                                setSelectedItems(next);
                              }}
                            />
                            <span>Available in slot</span>
                          </label>
                          <Input
                            type="number"
                            placeholder="Max portions (optional)"
                            value={si.max_portions}
                            onChange={(e) => {
                              const next = [...selectedItems];
                              next[idx] = { ...si, max_portions: e.target.value };
                              setSelectedItems(next);
                            }}
                            className="h-8 text-xs"
                          />
                          <Input
                            placeholder="Customization e.g. Spice Level"
                            value={si.customization_name}
                            onChange={(e) => {
                              const next = [...selectedItems];
                              next[idx] = { ...si, customization_name: e.target.value };
                              setSelectedItems(next);
                            }}
                            className="h-8 text-xs"
                          />
                        </div>
                        {si.customization_name && (
                          <Input
                            placeholder="Choices (comma-separated, e.g. Mild, Medium, Spicy)"
                            value={si.customization_choices}
                            onChange={(e) => {
                              const next = [...selectedItems];
                              next[idx] = { ...si, customization_choices: e.target.value };
                              setSelectedItems(next);
                            }}
                            className="h-8 text-xs"
                          />
                        )}
                      </div>
                    );
                  })}
                </div>
              )}

              <div className="flex flex-wrap gap-4 text-xs">
                <label className="flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={isPublished}
                    onChange={(e) => setIsPublished(e.target.checked)}
                  />
                  <span>Publish immediately for students</span>
                </label>
                <label className="flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={applyToWeek}
                    onChange={(e) => setApplyToWeek(e.target.checked)}
                  />
                  <span>Apply across 7-day week starting {selectedDate}</span>
                </label>
              </div>

              <Button
                disabled={
                  isSelectedDatePast ||
                  selectedItems.length === 0 ||
                  publishMutation.isPending
                }
                onClick={() => publishMutation.mutate()}
                className="w-full"
              >
                {publishMutation.isPending
                  ? 'Publishing...'
                  : applyToWeek
                  ? 'Publish 7-Day Weekly Menu'
                  : 'Publish Daily Menu'}
              </Button>
            </CardContent>
          </Card>

          {/* Custom Meal Types Panel */}
          <Card className="lg:col-span-4 h-fit">
            <CardHeader>
              <CardTitle className="text-base flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-primary" />
                Meal Types
              </CardTitle>
              <CardDescription className="text-xs">
                Standard Breakfast, Lunch, Evening Snacks, Dinner plus custom meal windows.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-1.5 text-xs">
                {mealTypes.map((mt) => (
                  <div
                    key={mt.id}
                    className="flex items-center justify-between p-2 rounded border bg-muted/20"
                  >
                    <div>
                      <p className="font-semibold">{mt.name}</p>
                      <p className="text-[10px] text-muted-foreground font-mono">{mt.code}</p>
                    </div>
                    <Badge variant="outline" className="text-[10px]">
                      {mt.is_default ? 'Standard' : 'Custom'}
                    </Badge>
                  </div>
                ))}
              </div>

              <div className="pt-3 border-t space-y-2.5">
                <Label htmlFor="custom-mt-name">Add Custom Meal Type</Label>
                <Input
                  id="custom-mt-name"
                  placeholder="Late Night Tiffin"
                  value={customMealName}
                  onChange={(e) => setCustomMealName(e.target.value)}
                />
                <Input
                  placeholder="Code (e.g. LATE_NIGHT)"
                  value={customMealCode}
                  onChange={(e) => setCustomMealCode(e.target.value)}
                />
                <Button
                  size="sm"
                  variant="outline"
                  disabled={!customMealName.trim() || customMealMutation.isPending}
                  onClick={() => customMealMutation.mutate()}
                  className="w-full"
                >
                  Add Custom Meal Type
                </Button>
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
