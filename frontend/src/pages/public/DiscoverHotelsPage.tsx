import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  Building2,
  Clock,
  MapPin,
  Phone,
  Search,
  UtensilsCrossed,
  X,
} from 'lucide-react';
import { hotelService } from '@/services/hotelService';
import { menuPlanService } from '@/services/menuPlanService';
import { StudentMenuBrowser } from '@/components/hotel/StudentMenuBrowser';
import { SubscriptionPlanCard } from '@/components/hotel/SubscriptionPlanCard';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { LoadingSpinner } from '@/components/common/LoadingSpinner';
import { WEEKDAYS } from '@/types/hotel';

export function DiscoverHotelsPage() {
  const navigate = useNavigate();
  const [searchInput, setSearchInput] = useState('');
  const [appliedQuery, setAppliedQuery] = useState('');
  const [selectedCity, setSelectedCity] = useState('');
  const [page, setPage] = useState(1);
  const [selectedHotelId, setSelectedHotelId] = useState<string | null>(null);

  const { data: cities = [] } = useQuery({
    queryKey: ['discovery-cities'],
    queryFn: hotelService.listCities,
  });

  const { data: results, isLoading } = useQuery({
    queryKey: ['discover-hotels', appliedQuery, selectedCity, page],
    queryFn: () =>
      hotelService.browseHotels({
        q: appliedQuery || undefined,
        city: selectedCity || undefined,
        page,
        page_size: 9,
      }),
  });

  const { data: hotelDetail, isLoading: detailLoading } = useQuery({
    queryKey: ['discover-hotel-detail', selectedHotelId],
    queryFn: () => hotelService.getPublicHotelDetail(selectedHotelId!),
    enabled: Boolean(selectedHotelId),
  });

  const { data: detailedPlans = [] } = useQuery({
    queryKey: ['discover-hotel-plans-v4', selectedHotelId],
    queryFn: async () => {
      try {
        return await menuPlanService.browsePublicPlans(selectedHotelId!);
      } catch {
        return [];
      }
    },
    enabled: Boolean(selectedHotelId),
    retry: false,
  });

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setPage(1);
    setAppliedQuery(searchInput.trim());
  };

  return (
    <div className="container mx-auto px-4 sm:px-6 py-8 space-y-8 max-w-6xl">
      <div className="space-y-2">
        <Badge variant="outline" className="text-primary border-primary/30">
          Student Discovery
        </Badge>
        <h1 className="text-3xl font-bold tracking-tight">Discover Approved Partner Hotels</h1>
        <p className="text-sm text-muted-foreground max-w-2xl">
          Browse verified campus dining halls, filter by city, inspect daily operating hours, and compare published meal plans.
        </p>
      </div>

      {/* Search & Filter Controls */}
      <form
        onSubmit={handleSearchSubmit}
        className="grid gap-3 sm:grid-cols-12 items-center p-4 rounded-xl border bg-card shadow-sm"
      >
        <div className="sm:col-span-6 relative">
          <Search className="h-4 w-4 text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2" />
          <Input
            aria-label="Search hotels by name"
            placeholder="Search by hotel or mess name..."
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            className="pl-9"
          />
        </div>
        <div className="sm:col-span-4">
          <select
            aria-label="Filter by city"
            value={selectedCity}
            onChange={(e) => {
              setSelectedCity(e.target.value);
              setPage(1);
            }}
            className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <option value="">All Cities</option>
            {cities.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </div>
        <div className="sm:col-span-2 flex gap-2">
          <Button type="submit" className="w-full">
            Search
          </Button>
        </div>
      </form>

      {/* Hotel Grid */}
      {isLoading ? (
        <div className="py-16 flex justify-center">
          <LoadingSpinner size={32} />
        </div>
      ) : !results || results.items.length === 0 ? (
        <Card className="p-10 text-center space-y-2">
          <Building2 className="h-8 w-8 text-muted-foreground mx-auto" />
          <p className="font-semibold">No approved hotels found</p>
          <p className="text-xs text-muted-foreground">
            Try clearing your search filter or selecting another city.
          </p>
        </Card>
      ) : (
        <>
          <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
            {results.items.map((hotel) => (
              <Card key={hotel.id} className="flex flex-col justify-between hover:border-primary/40 transition-colors">
                <CardHeader className="space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      {hotel.logo_url ? (
                        <img
                          src={hotel.logo_url}
                          alt={hotel.name}
                          className="h-10 w-10 rounded-lg object-cover border"
                        />
                      ) : (
                        <div className="h-10 w-10 rounded-lg bg-primary/10 text-primary flex items-center justify-center">
                          <UtensilsCrossed className="h-5 w-5" />
                        </div>
                      )}
                      <div>
                        <CardTitle className="text-base">{hotel.name}</CardTitle>
                        <p className="text-xs text-muted-foreground flex items-center gap-1">
                          <MapPin className="h-3 w-3" />
                          {hotel.city || 'Campus'}{hotel.state ? `, ${hotel.state}` : ''}
                        </p>
                      </div>
                    </div>
                    <div className="flex flex-col items-end gap-1 shrink-0">
                      <Badge variant="secondary" className="text-[10px]">
                        {hotel.published_meal_plans_count} plans
                      </Badge>
                      {hotel.min_plan_price_paise != null && (
                        <span className="text-[11px] font-semibold text-primary font-mono">
                          From ₹{(hotel.min_plan_price_paise / 100).toFixed(0)}
                        </span>
                      )}
                    </div>
                  </div>
                  {hotel.images && hotel.images.length > 0 && (
                    <img
                      src={hotel.images[0]}
                      alt={`${hotel.name} cover`}
                      className="w-full h-32 object-cover rounded-lg border"
                    />
                  )}
                  <CardDescription className="text-xs line-clamp-2">
                    {hotel.description || 'Verified campus dining partner.'}
                  </CardDescription>
                </CardHeader>
                <CardContent className="pt-0 space-y-3">
                  {hotel.address_line && (
                    <p className="text-[11px] text-muted-foreground truncate">
                      {hotel.address_line} {hotel.pin_code ? `- ${hotel.pin_code}` : ''}
                    </p>
                  )}
                  <Button
                    variant="outline"
                    size="sm"
                    className="w-full"
                    onClick={() => setSelectedHotelId(hotel.id)}
                  >
                    View Profile &amp; Meal Plans
                  </Button>
                </CardContent>
              </Card>
            ))}
          </div>

          {/* Pagination */}
          {results.pages > 1 && (
            <div className="flex items-center justify-between border-t pt-4 text-xs text-muted-foreground">
              <span>
                Page {results.page} of {results.pages} ({results.total} approved hotels)
              </span>
              <div className="flex gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  Previous
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={page >= results.pages}
                  onClick={() => setPage((p) => p + 1)}
                >
                  Next
                </Button>
              </div>
            </div>
          )}
        </>
      )}

      {/* Selected Hotel Detail Panel */}
      {selectedHotelId && (
        <Card className="border-primary/40 shadow-lg">
          <CardHeader className="flex flex-row items-start justify-between gap-4 border-b">
            <div>
              <CardTitle className="text-xl">
                {hotelDetail?.name || 'Loading hotel profile...'}
              </CardTitle>
              {hotelDetail && (
                <CardDescription className="text-xs mt-1 space-y-0.5">
                  <span className="flex items-center gap-1.5">
                    <MapPin className="h-3.5 w-3.5" />
                    {hotelDetail.address_line}, {hotelDetail.city}, {hotelDetail.state}{' '}
                    {hotelDetail.pin_code}
                  </span>
                  {hotelDetail.phone_number && (
                    <span className="flex items-center gap-1.5">
                      <Phone className="h-3.5 w-3.5" />
                      {hotelDetail.phone_number}
                    </span>
                  )}
                </CardDescription>
              )}
            </div>
            <Button
              variant="ghost"
              size="sm"
              aria-label="Close hotel profile"
              onClick={() => setSelectedHotelId(null)}
            >
              <X className="h-4 w-4" />
            </Button>
          </CardHeader>
          <CardContent className="pt-6 space-y-6">
            {detailLoading || !hotelDetail ? (
              <LoadingSpinner />
            ) : (
              <>
                <p className="text-sm text-muted-foreground">{hotelDetail.description}</p>

                {(hotelDetail.logo_url || (hotelDetail.images && hotelDetail.images.length > 0)) && (
                  <div className="space-y-2">
                    <h3 className="text-sm font-semibold">Photos</h3>
                    <div className="grid gap-3 grid-cols-2 sm:grid-cols-4">
                      {hotelDetail.logo_url && (
                        <img
                          src={hotelDetail.logo_url}
                          alt={`${hotelDetail.name} logo`}
                          className="h-24 w-full rounded-lg object-cover border"
                        />
                      )}
                      {(hotelDetail.images || []).map((imgUrl, idx) => (
                        <img
                          key={`${hotelDetail.id}-img-${idx}`}
                          src={imgUrl}
                          alt={`${hotelDetail.name} photo ${idx + 1}`}
                          className="h-24 w-full rounded-lg object-cover border"
                        />
                      ))}
                    </div>
                  </div>
                )}

                <div className="grid gap-6 md:grid-cols-2">
                  {/* Operating Hours */}
                  <div className="space-y-2">
                    <h3 className="text-sm font-semibold flex items-center gap-1.5">
                      <Clock className="h-4 w-4 text-primary" />
                      Operating Hours
                    </h3>
                    <div className="rounded-lg border divide-y text-xs">
                      {WEEKDAYS.map((day) => {
                        const slot = hotelDetail.operating_hours?.[day];
                        return (
                          <div key={day} className="flex justify-between px-3 py-2">
                            <span className="capitalize font-medium">{day}</span>
                            <span className="font-mono text-muted-foreground">
                              {!slot || slot.is_closed ? 'Closed' : `${slot.open} – ${slot.close}`}
                            </span>
                          </div>
                        );
                      })}
                    </div>
                  </div>

                  {/* Published Meal Plans */}
                  <div className="space-y-2">
                    <h3 className="text-sm font-semibold flex items-center gap-1.5">
                      <UtensilsCrossed className="h-4 w-4 text-primary" />
                      Published Meal Plans
                    </h3>
                    {detailedPlans.length > 0 ? (
                      <div className="space-y-3">
                        {detailedPlans.map((plan) => (
                          <SubscriptionPlanCard
                            key={plan.id}
                            plan={plan}
                            onSubscribe={(selected) =>
                              navigate(`/checkout?hotelId=${hotelDetail.id}&planId=${selected.id}`)
                            }
                          />
                        ))}
                      </div>
                    ) : hotelDetail.meal_plans.length === 0 ? (
                      <p className="text-xs text-muted-foreground p-3 rounded-lg border">
                        No meal plans published yet.
                      </p>
                    ) : (
                      <div className="space-y-2.5">
                        {hotelDetail.meal_plans.map((plan) => (
                          <div key={plan.id} className="p-3 rounded-lg border bg-muted/20 space-y-1">
                            <div className="flex items-center justify-between">
                              <span className="font-semibold text-sm">{plan.name}</span>
                              <Badge variant="outline">
                                ₹{(plan.price_paise / 100).toFixed(0)} / {plan.duration_days}d
                              </Badge>
                            </div>
                            {plan.description && (
                              <p className="text-xs text-muted-foreground">{plan.description}</p>
                            )}
                            <p className="text-[11px] text-muted-foreground">
                              {plan.meals_per_day} meal(s) per day
                            </p>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>

                {hotelDetail.food_options && hotelDetail.food_options.length > 0 && (
                  <div className="pt-4 border-t space-y-3">
                    <h3 className="text-sm font-semibold flex items-center gap-1.5">
                      <UtensilsCrossed className="h-4 w-4 text-primary" />
                      Food Options ({hotelDetail.food_options.length})
                    </h3>
                    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                      {hotelDetail.food_options.map((food) => (
                        <div
                          key={food.id}
                          className="p-3 rounded-lg border flex items-start gap-3 text-xs bg-card"
                        >
                          {food.image_url && (
                            <img
                              src={food.image_url}
                              alt={food.name}
                              className="h-12 w-12 rounded-md object-cover border shrink-0"
                            />
                          )}
                          <div className="min-w-0 flex-1 space-y-0.5">
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-semibold truncate">{food.name}</span>
                              <span className="font-mono font-semibold text-primary shrink-0">
                                ₹{(food.price_paise / 100).toFixed(0)}
                              </span>
                            </div>
                            <div className="flex items-center gap-1.5">
                              <Badge variant="outline" className="text-[10px] py-0">
                                {food.is_vegetarian ? 'Veg' : 'Non-Veg'}
                              </Badge>
                              {!food.is_available && (
                                <Badge variant="outline" className="text-[10px] py-0 text-destructive">
                                  Unavailable
                                </Badge>
                              )}
                            </div>
                            {food.description && (
                              <p className="text-muted-foreground line-clamp-2">{food.description}</p>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div className="pt-4 border-t space-y-3">
                  <h3 className="text-sm font-semibold">Published Menus</h3>
                  <StudentMenuBrowser hotelId={hotelDetail.id} allowSelection={false} />
                </div>
              </>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
