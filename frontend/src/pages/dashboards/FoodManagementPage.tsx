import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertCircle,
  Archive,
  CheckCircle2,
  Edit3,
  ImagePlus,
  Plus,
  RotateCcw,
  Search,
  UtensilsCrossed,
} from 'lucide-react';
import { useAuth } from '@/context/AuthContext';
import { menuPlanService } from '@/services/menuPlanService';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Badge } from '@/components/ui/badge';
import type { FoodItem } from '@/types/menuPlan';

export function FoodManagementPage() {
  const { activeMembership } = useAuth();
  const queryClient = useQueryClient();
  const hotelId = activeMembership?.hotel_id;
  const canEdit =
    activeMembership?.role === 'HOTEL_OWNER' || activeMembership?.role === 'HOTEL_MANAGER';

  const [includeArchived, setIncludeArchived] = useState(false);
  const [vegFilter, setVegFilter] = useState<'ALL' | 'VEG' | 'NON_VEG'>('ALL');
  const [searchTerm, setSearchTerm] = useState('');
  const [editingId, setEditingId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [formState, setFormState] = useState({
    name: '',
    description: '',
    priceRupees: '80',
    image_url: '',
    is_vegetarian: true,
    is_available: true,
    availability_notes: '',
    available_meal_types: ['LUNCH', 'DINNER'] as string[],
  });

  const { data: mealTypes = [] } = useQuery({
    queryKey: ['hotel-meal-types', hotelId],
    queryFn: () => menuPlanService.listMealTypes(hotelId!),
    enabled: Boolean(hotelId),
  });

  const { data: foodPage } = useQuery({
    queryKey: ['hotel-food-items', hotelId, includeArchived, vegFilter, searchTerm],
    queryFn: () =>
      menuPlanService.listFoodItems(hotelId!, {
        include_archived: includeArchived,
        is_vegetarian: vegFilter === 'ALL' ? undefined : vegFilter === 'VEG',
        q: searchTerm || undefined,
        page: 1,
        page_size: 50,
      }),
    enabled: Boolean(hotelId),
  });

  const refreshFoods = () => {
    void queryClient.invalidateQueries({ queryKey: ['hotel-food-items', hotelId] });
  };

  const resetForm = () => {
    setEditingId(null);
    setFormState({
      name: '',
      description: '',
      priceRupees: '80',
      image_url: '',
      is_vegetarian: true,
      is_available: true,
      availability_notes: '',
      available_meal_types: ['LUNCH', 'DINNER'],
    });
  };

  const saveMutation = useMutation({
    mutationFn: async () => {
      const pricePaise = Math.max(0, Math.round(Number(formState.priceRupees || 0) * 100));
      const payload = {
        name: formState.name.trim(),
        description: formState.description.trim() || undefined,
        image_url: formState.image_url.trim() || null,
        price_paise: pricePaise,
        is_vegetarian: formState.is_vegetarian,
        is_available: formState.is_available,
        availability_notes: formState.availability_notes.trim() || undefined,
        available_meal_types: formState.available_meal_types,
      };
      if (editingId) {
        return menuPlanService.updateFoodItem(hotelId!, editingId, payload);
      }
      return menuPlanService.createFoodItem(hotelId!, payload);
    },
    onSuccess: () => {
      setErrorMsg(null);
      setFeedback(editingId ? 'Food item updated.' : 'Food item created.');
      resetForm();
      refreshFoods();
    },
    onError: (err: any) => {
      setFeedback(null);
      setErrorMsg(err?.response?.data?.message || 'Unable to save food item.');
    },
  });

  const archiveMutation = useMutation({
    mutationFn: ({ id, archive }: { id: string; archive: boolean }) =>
      archive
        ? menuPlanService.archiveFoodItem(hotelId!, id)
        : menuPlanService.restoreFoodItem(hotelId!, id),
    onSuccess: () => {
      setErrorMsg(null);
      setFeedback('Food item status updated.');
      refreshFoods();
    },
  });

  const handleImageUpload = async (file: File) => {
    if (!hotelId) return;
    try {
      setErrorMsg(null);
      const res = await menuPlanService.uploadFoodImage(hotelId, file);
      setFormState((prev) => ({ ...prev, image_url: res.image_url }));
      setFeedback('Image uploaded and attached.');
    } catch (err: any) {
      setErrorMsg(err?.response?.data?.message || 'Failed to upload image.');
    }
  };

  const startEdit = (item: FoodItem) => {
    setEditingId(item.id);
    setFormState({
      name: item.name,
      description: item.description || '',
      priceRupees: String(item.price_paise / 100),
      image_url: item.image_url || '',
      is_vegetarian: item.is_vegetarian,
      is_available: item.is_available,
      availability_notes: item.availability_notes || '',
      available_meal_types:
        item.available_meal_types.length > 0 ? item.available_meal_types : ['LUNCH', 'DINNER'],
    });
  };

  const toggleMealType = (code: string) => {
    setFormState((prev) => {
      const exists = prev.available_meal_types.includes(code);
      return {
        ...prev,
        available_meal_types: exists
          ? prev.available_meal_types.filter((c) => c !== code)
          : [...prev.available_meal_types, code],
      };
    });
  };

  if (!hotelId) {
    return (
      <Card className="p-8 text-center text-sm text-muted-foreground">
        Select an active hotel workspace to manage food items.
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Food Item Catalog</h1>
        <p className="text-sm text-muted-foreground">
          Create dishes, upload images, tag vegetarian/non-vegetarian options, and archive unavailable items.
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

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Create / Edit Form */}
        {canEdit && (
          <Card className="lg:col-span-5 h-fit">
            <CardHeader>
              <CardTitle className="text-base flex items-center gap-2">
                <Plus className="h-4 w-4 text-primary" />
                {editingId ? 'Edit Food Item' : 'Add Food Item'}
              </CardTitle>
              <CardDescription className="text-xs">
                Edits never alter past published menus, preserving historical records.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  saveMutation.mutate();
                }}
                className="space-y-4"
              >
                <div className="space-y-1.5">
                  <Label htmlFor="food-name">Item Name</Label>
                  <Input
                    id="food-name"
                    required
                    placeholder="Paneer Butter Masala Thali"
                    value={formState.name}
                    onChange={(e) => setFormState({ ...formState, name: e.target.value })}
                  />
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="food-desc">Description</Label>
                  <textarea
                    id="food-desc"
                    rows={2}
                    placeholder="Served with 3 butter rotis, jeera rice, dal tadka, and salad."
                    value={formState.description}
                    onChange={(e) => setFormState({ ...formState, description: e.target.value })}
                    className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                  />
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div className="space-y-1.5">
                    <Label htmlFor="food-price">Price (₹)</Label>
                    <Input
                      id="food-price"
                      type="number"
                      min="0"
                      step="1"
                      value={formState.priceRupees}
                      onChange={(e) =>
                        setFormState({ ...formState, priceRupees: e.target.value })
                      }
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="food-diet">Dietary Type</Label>
                    <select
                      id="food-diet"
                      value={formState.is_vegetarian ? 'VEG' : 'NON_VEG'}
                      onChange={(e) =>
                        setFormState({ ...formState, is_vegetarian: e.target.value === 'VEG' })
                      }
                      className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                    >
                      <option value="VEG">Vegetarian</option>
                      <option value="NON_VEG">Non-Vegetarian</option>
                    </select>
                  </div>
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="food-image-url">Image URL or Upload</Label>
                  <Input
                    id="food-image-url"
                    placeholder="https://... or upload below"
                    value={formState.image_url}
                    onChange={(e) => setFormState({ ...formState, image_url: e.target.value })}
                  />
                  <label className="inline-flex items-center gap-2 text-xs text-primary cursor-pointer pt-1">
                    <ImagePlus className="h-3.5 w-3.5" />
                    <span>Upload image file (PNG/JPEG/WebP)</span>
                    <input
                      type="file"
                      accept="image/png,image/jpeg,image/webp"
                      className="hidden"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) void handleImageUpload(f);
                      }}
                    />
                  </label>
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="food-notes">Availability Notes</Label>
                  <Input
                    id="food-notes"
                    placeholder="Available Mon-Sat; limited 80 plates"
                    value={formState.availability_notes}
                    onChange={(e) =>
                      setFormState({ ...formState, availability_notes: e.target.value })
                    }
                  />
                </div>

                <div className="space-y-1.5">
                  <Label>Eligible Meal Types</Label>
                  <div className="flex flex-wrap gap-2 pt-1">
                    {(mealTypes.length > 0
                      ? mealTypes
                      : [
                          { code: 'BREAKFAST', name: 'Breakfast' },
                          { code: 'LUNCH', name: 'Lunch' },
                          { code: 'EVENING_SNACKS', name: 'Evening Snacks' },
                          { code: 'DINNER', name: 'Dinner' },
                        ]
                    ).map((mt) => {
                      const active = formState.available_meal_types.includes(mt.code);
                      return (
                        <button
                          key={mt.code}
                          type="button"
                          onClick={() => toggleMealType(mt.code)}
                          className={`px-2.5 py-1 rounded-md border text-xs transition-colors ${
                            active
                              ? 'bg-primary text-primary-foreground border-primary'
                              : 'bg-background text-muted-foreground hover:bg-muted'
                          }`}
                        >
                          {mt.name}
                        </button>
                      );
                    })}
                  </div>
                </div>

                <label className="flex items-center gap-2 text-xs cursor-pointer">
                  <input
                    type="checkbox"
                    checked={formState.is_available}
                    onChange={(e) =>
                      setFormState({ ...formState, is_available: e.target.checked })
                    }
                  />
                  <span>Currently available for menus</span>
                </label>

                <div className="flex gap-2">
                  <Button
                    type="submit"
                    disabled={saveMutation.isPending || !formState.name.trim()}
                    className="flex-1"
                  >
                    {saveMutation.isPending
                      ? 'Saving...'
                      : editingId
                      ? 'Update Food Item'
                      : 'Create Food Item'}
                  </Button>
                  {editingId && (
                    <Button type="button" variant="outline" onClick={resetForm}>
                      Cancel
                    </Button>
                  )}
                </div>
              </form>
            </CardContent>
          </Card>
        )}

        {/* Food Catalog List */}
        <div className={`${canEdit ? 'lg:col-span-7' : 'lg:col-span-12'} space-y-4`}>
          <Card className="p-4 flex flex-wrap items-center justify-between gap-3">
            <div className="relative flex-1 min-w-[200px]">
              <Search className="h-4 w-4 text-muted-foreground absolute left-3 top-1/2 -translate-y-1/2" />
              <Input
                placeholder="Search catalog..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="pl-9 h-9 text-xs"
              />
            </div>

            <div className="flex items-center gap-2 text-xs">
              <select
                aria-label="Filter dietary"
                value={vegFilter}
                onChange={(e) => setVegFilter(e.target.value as 'ALL' | 'VEG' | 'NON_VEG')}
                className="h-9 rounded-md border border-input bg-background px-2.5"
              >
                <option value="ALL">All Items</option>
                <option value="VEG">Vegetarian</option>
                <option value="NON_VEG">Non-Vegetarian</option>
              </select>

              <label className="flex items-center gap-1.5 cursor-pointer px-2">
                <input
                  type="checkbox"
                  checked={includeArchived}
                  onChange={(e) => setIncludeArchived(e.target.checked)}
                />
                <span>Show Archived</span>
              </label>
            </div>
          </Card>

          {!foodPage || foodPage.items.length === 0 ? (
            <Card className="p-8 text-center space-y-2">
              <UtensilsCrossed className="h-8 w-8 text-muted-foreground mx-auto" />
              <p className="font-semibold text-sm">No food items in catalog</p>
              <p className="text-xs text-muted-foreground">
                Add dishes on the left to start publishing daily and weekly menus.
              </p>
            </Card>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              {foodPage.items.map((item) => (
                <Card
                  key={item.id}
                  className={item.is_archived ? 'opacity-65 bg-muted/30' : ''}
                >
                  <CardContent className="p-4 space-y-3">
                    <div className="flex items-start gap-3">
                      {item.image_url ? (
                        <img
                          src={item.image_url}
                          alt={item.name}
                          className="h-14 w-14 rounded-lg object-cover border shrink-0"
                        />
                      ) : (
                        <div className="h-14 w-14 rounded-lg bg-primary/10 text-primary flex items-center justify-center shrink-0">
                          <UtensilsCrossed className="h-5 w-5" />
                        </div>
                      )}
                      <div className="flex-1 min-w-0 space-y-1">
                        <div className="flex items-center justify-between gap-2">
                          <div className="flex items-center gap-1.5 min-w-0">
                            <span
                              className={`h-2.5 w-2.5 rounded-full shrink-0 ${
                                item.is_vegetarian ? 'bg-emerald-600' : 'bg-rose-600'
                              }`}
                            />
                            <h3 className="font-semibold text-sm truncate">{item.name}</h3>
                          </div>
                          <span className="font-bold text-xs">
                            ₹{(item.price_paise / 100).toFixed(0)}
                          </span>
                        </div>
                        {item.description && (
                          <p className="text-xs text-muted-foreground line-clamp-2">
                            {item.description}
                          </p>
                        )}
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge variant="outline" className="text-[10px]">
                        {item.is_vegetarian ? 'Veg' : 'Non-Veg'}
                      </Badge>
                      <Badge
                        variant="outline"
                        className={`text-[10px] ${
                          item.is_available && !item.is_archived
                            ? 'text-emerald-600 border-emerald-500/30'
                            : 'text-destructive border-destructive/30'
                        }`}
                      >
                        {item.is_archived
                          ? 'Archived'
                          : item.is_available
                          ? 'Available'
                          : 'Unavailable'}
                      </Badge>
                      {item.available_meal_types.map((mt) => (
                        <Badge key={mt} variant="secondary" className="text-[10px]">
                          {mt}
                        </Badge>
                      ))}
                    </div>

                    {item.availability_notes && (
                      <p className="text-[11px] text-muted-foreground">{item.availability_notes}</p>
                    )}

                    {canEdit && (
                      <div className="flex gap-2 pt-1">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => startEdit(item)}
                          className="flex-1 h-8 text-xs gap-1"
                        >
                          <Edit3 className="h-3 w-3" />
                          Edit
                        </Button>
                        <Button
                          size="sm"
                          variant={item.is_archived ? 'outline' : 'destructive'}
                          onClick={() =>
                            archiveMutation.mutate({ id: item.id, archive: !item.is_archived })
                          }
                          className="h-8 text-xs gap-1"
                        >
                          {item.is_archived ? (
                            <>
                              <RotateCcw className="h-3 w-3" />
                              Restore
                            </>
                          ) : (
                            <>
                              <Archive className="h-3 w-3" />
                              Archive
                            </>
                          )}
                        </Button>
                      </div>
                    )}
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
