import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertCircle, CalendarDays, CheckCircle2, Sparkles, UtensilsCrossed } from 'lucide-react';
import { menuPlanService } from '@/services/menuPlanService';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { LoadingSpinner } from '@/components/common/LoadingSpinner';

interface StudentMenuBrowserProps {
  hotelId: string;
  allowSelection?: boolean;
}

function formatDateISO(d: Date): string {
  return d.toISOString().slice(0, 10);
}

function addDaysISO(baseIso: string, days: number): string {
  const dt = new Date(`${baseIso}T00:00:00Z`);
  if (Number.isNaN(dt.getTime())) return baseIso;
  dt.setUTCDate(dt.getUTCDate() + days);
  return dt.toISOString().slice(0, 10);
}

export function StudentMenuBrowser({ hotelId, allowSelection = false }: StudentMenuBrowserProps) {
  const queryClient = useQueryClient();
  const [selectedDate, setSelectedDate] = useState<string>(() => formatDateISO(new Date()));
  const [viewMode, setViewMode] = useState<'daily' | 'weekly'>('daily');
  const [mealFilter, setMealFilter] = useState<string>('ALL');
  const [selectionNotice, setSelectionNotice] = useState<string | null>(null);
  const [selectionError, setSelectionError] = useState<string | null>(null);
  const [customChoices, setCustomChoices] = useState<Record<string, Record<string, string>>>({});

  const effectiveEndDate =
    selectedDate && viewMode === 'weekly' ? addDaysISO(selectedDate, 6) : selectedDate || undefined;

  const { data: menus = [], isLoading } = useQuery({
    queryKey: ['public-hotel-menus', hotelId, selectedDate, viewMode, mealFilter],
    queryFn: () =>
      menuPlanService.browsePublicMenus(hotelId, {
        start_date: selectedDate || undefined,
        end_date: effectiveEndDate,
        meal_type: mealFilter === 'ALL' ? undefined : mealFilter,
      }),
    enabled: Boolean(hotelId),
  });

  const selectMutation = useMutation({
    mutationFn: (vars: { menuId: string; menuItemId: string; customizations: Record<string, string> }) =>
      menuPlanService.createMealSelection(hotelId, {
        menu_id: vars.menuId,
        menu_item_id: vars.menuItemId,
        selection_mode: 'DAILY_SELECTION',
        selected_customizations: vars.customizations,
      }),
    onSuccess: () => {
      setSelectionError(null);
      setSelectionNotice('Meal selection recorded for this dining slot.');
      void queryClient.invalidateQueries({ queryKey: ['public-hotel-menus', hotelId] });
    },
    onError: (err: any) => {
      setSelectionNotice(null);
      setSelectionError(err?.response?.data?.message || 'Unable to select this meal item.');
    },
  });

  const mealTypes = ['ALL', 'BREAKFAST', 'LUNCH', 'EVENING_SNACKS', 'DINNER'];

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <CalendarDays className="h-4 w-4 text-primary" />
          <Input
            type="date"
            aria-label="Menu date"
            value={selectedDate}
            onChange={(e) => setSelectedDate(e.target.value)}
            className="h-9 w-40 text-xs"
          />
          <Button
            type="button"
            variant={viewMode === 'daily' && selectedDate ? 'default' : 'outline'}
            size="sm"
            onClick={() => {
              setViewMode('daily');
              if (!selectedDate) setSelectedDate(formatDateISO(new Date()));
            }}
            className="text-xs h-8"
          >
            Daily
          </Button>
          <Button
            type="button"
            variant={viewMode === 'weekly' && selectedDate ? 'default' : 'outline'}
            size="sm"
            onClick={() => {
              setViewMode('weekly');
              if (!selectedDate) setSelectedDate(formatDateISO(new Date()));
            }}
            className="text-xs h-8"
          >
            Weekly (7 Days)
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => setSelectedDate('')}
            className="text-xs h-8"
          >
            All Upcoming Dates
          </Button>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {mealTypes.map((mt) => (
            <Button
              key={mt}
              size="sm"
              variant={mealFilter === mt ? 'default' : 'outline'}
              onClick={() => setMealFilter(mt)}
              className="text-xs h-8"
            >
              {mt === 'ALL' ? 'All Meals' : mt.replace(/_/g, ' ')}
            </Button>
          ))}
        </div>
      </div>

      {selectionNotice && (
        <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-700 flex items-center gap-2">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{selectionNotice}</span>
        </div>
      )}
      {selectionError && (
        <div
          role="alert"
          className="p-3 rounded-lg bg-destructive/10 border border-destructive/30 text-xs text-destructive flex items-center gap-2"
        >
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{selectionError}</span>
        </div>
      )}

      {isLoading ? (
        <div className="py-8 flex justify-center">
          <LoadingSpinner />
        </div>
      ) : menus.length === 0 ? (
        <Card className="p-6 text-center text-xs text-muted-foreground">
          No published menus found for the selected date and meal filter.
        </Card>
      ) : (
        <div className="space-y-4">
          {menus.map((menu) => (
            <Card key={menu.id} className="overflow-hidden">
              <CardHeader className="pb-3 bg-muted/20 border-b">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <CardTitle className="text-base flex items-center gap-2">
                      <UtensilsCrossed className="h-4 w-4 text-primary" />
                      <span>{menu.title || menu.meal_type.replace(/_/g, ' ')}</span>
                    </CardTitle>
                    <CardDescription className="text-xs">
                      {menu.menu_date} &bull; {menu.meal_type.replace(/_/g, ' ')}
                      {menu.notes ? ` — ${menu.notes}` : ''}
                    </CardDescription>
                  </div>
                  <Badge variant="outline" className="text-[10px]">
                    {menu.items.length} item(s)
                  </Badge>
                </div>
              </CardHeader>
              <CardContent className="pt-4">
                {menu.items.length === 0 ? (
                  <p className="text-xs text-muted-foreground">{menu.items_summary}</p>
                ) : (
                  <div className="grid gap-3 sm:grid-cols-2">
                    {menu.items.map((item) => {
                      const soldOut =
                        item.portions_remaining !== null && item.portions_remaining <= 0;
                      const unavailable = !item.is_available || soldOut;
                      const itemChoices = customChoices[item.id] || {};
                      return (
                        <div
                          key={item.id}
                          className={`p-3 rounded-lg border flex flex-col justify-between gap-3 ${
                            unavailable ? 'bg-muted/40 opacity-75' : 'bg-card'
                          }`}
                        >
                          <div className="flex items-start gap-3">
                            {item.image_url && (
                              <img
                                src={item.image_url}
                                alt={item.item_name}
                                className="h-14 w-14 rounded-md object-cover border shrink-0"
                              />
                            )}
                            <div className="flex-1 min-w-0 space-y-1">
                              <div className="flex items-center justify-between gap-2">
                                <div className="flex items-center gap-1.5">
                                  <span
                                    title={item.is_vegetarian ? 'Vegetarian' : 'Non-Vegetarian'}
                                    className={`inline-block h-2.5 w-2.5 rounded-full ${
                                      item.is_vegetarian ? 'bg-emerald-600' : 'bg-rose-600'
                                    }`}
                                  />
                                  <span className="font-semibold text-sm truncate">
                                    {item.item_name}
                                  </span>
                                </div>
                                <Badge
                                  variant="outline"
                                  className={
                                    unavailable
                                      ? 'text-[10px] text-destructive border-destructive/30'
                                      : 'text-[10px] text-emerald-600 border-emerald-500/30'
                                  }
                                >
                                  {soldOut ? 'Sold Out' : unavailable ? 'Unavailable' : 'Available'}
                                </Badge>
                              </div>
                              {item.item_description && (
                                <p className="text-xs text-muted-foreground line-clamp-2">
                                  {item.item_description}
                                </p>
                              )}
                              <div className="flex items-center gap-2 text-[11px] text-muted-foreground">
                                {item.price_paise > 0 && (
                                  <span>₹{(item.price_paise / 100).toFixed(0)}</span>
                                )}
                                {item.portions_remaining !== null && (
                                  <span>&bull; {item.portions_remaining} portions left</span>
                                )}
                              </div>
                            </div>
                          </div>

                          {item.customization_options && item.customization_options.length > 0 && (
                            <div className="space-y-1.5 pt-1 border-t text-[11px]">
                              {item.customization_options.map((opt) => (
                                <div key={opt.name} className="flex items-center justify-between gap-2">
                                  <span className="text-muted-foreground flex items-center gap-1">
                                    <Sparkles className="h-3 w-3 text-primary" />
                                    {opt.name}
                                  </span>
                                  {allowSelection ? (
                                    <select
                                      aria-label={`${item.item_name} ${opt.name}`}
                                      value={itemChoices[opt.name] || ''}
                                      disabled={unavailable}
                                      onChange={(e) =>
                                        setCustomChoices({
                                          ...customChoices,
                                          [item.id]: {
                                            ...itemChoices,
                                            [opt.name]: e.target.value,
                                          },
                                        })
                                      }
                                      className="rounded border bg-background px-2 py-0.5 text-[11px]"
                                    >
                                      <option value="">Default</option>
                                      {opt.choices.map((c) => (
                                        <option key={c} value={c}>
                                          {c}
                                        </option>
                                      ))}
                                    </select>
                                  ) : (
                                    <span className="font-mono">{opt.choices.join(' / ')}</span>
                                  )}
                                </div>
                              ))}
                            </div>
                          )}

                          {allowSelection && (
                            <Button
                              size="sm"
                              variant={unavailable ? 'outline' : 'default'}
                              disabled={unavailable || selectMutation.isPending}
                              onClick={() =>
                                selectMutation.mutate({
                                  menuId: menu.id,
                                  menuItemId: item.id,
                                  customizations: itemChoices,
                                })
                              }
                              className="w-full h-8 text-xs"
                            >
                              {unavailable ? 'Unavailable for Selection' : 'Select Meal'}
                            </Button>
                          )}
                        </div>
                      );
                    })}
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
