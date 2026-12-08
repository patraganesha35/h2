import { apiClient } from './api';
import type { PaginatedResponse } from '@/types/hotel';
import type {
  DailyMenuDetail,
  FoodItem,
  FoodItemPayload,
  MealPlanCreateV4Payload,
  MealPlanV4,
  MealSelectionPolicy,
  MealSelectionRecord,
  MealTypeConfig,
  MenuItemInput,
} from '@/types/menuPlan';

export const menuPlanService = {
  // Food Items & Upload
  async uploadFoodImage(hotelId: string, file: File): Promise<{ image_url: string }> {
    const formData = new FormData();
    formData.append('file', file);
    const { data } = await apiClient.post<{ image_url: string }>(
      `/hotels/${hotelId}/uploads/image`,
      formData,
      { headers: { 'Content-Type': 'multipart/form-data' } }
    );
    return data;
  },

  async listFoodItems(
    hotelId: string,
    params?: {
      include_archived?: boolean;
      is_vegetarian?: boolean;
      q?: string;
      page?: number;
      page_size?: number;
    }
  ): Promise<PaginatedResponse<FoodItem>> {
    const { data } = await apiClient.get<PaginatedResponse<FoodItem>>(
      `/hotels/${hotelId}/food-items`,
      { params }
    );
    return data;
  },

  async createFoodItem(hotelId: string, payload: FoodItemPayload): Promise<FoodItem> {
    const { data } = await apiClient.post<FoodItem>(`/hotels/${hotelId}/food-items`, payload);
    return data;
  },

  async updateFoodItem(
    hotelId: string,
    itemId: string,
    payload: Partial<FoodItemPayload>
  ): Promise<FoodItem> {
    const { data } = await apiClient.patch<FoodItem>(
      `/hotels/${hotelId}/food-items/${itemId}`,
      payload
    );
    return data;
  },

  async archiveFoodItem(hotelId: string, itemId: string): Promise<FoodItem> {
    const { data } = await apiClient.post<FoodItem>(
      `/hotels/${hotelId}/food-items/${itemId}/archive`
    );
    return data;
  },

  async restoreFoodItem(hotelId: string, itemId: string): Promise<FoodItem> {
    const { data } = await apiClient.post<FoodItem>(
      `/hotels/${hotelId}/food-items/${itemId}/restore`
    );
    return data;
  },

  // Meal Types
  async listMealTypes(hotelId: string): Promise<MealTypeConfig[]> {
    const { data } = await apiClient.get<MealTypeConfig[]>(`/hotels/${hotelId}/meal-types`);
    return data;
  },

  async createMealType(
    hotelId: string,
    payload: {
      code: string;
      name: string;
      default_start_time?: string;
      default_end_time?: string;
      display_order?: number;
    }
  ): Promise<MealTypeConfig> {
    const { data } = await apiClient.post<MealTypeConfig>(
      `/hotels/${hotelId}/meal-types`,
      payload
    );
    return data;
  },

  // Daily & Weekly Menus
  async getMenuCalendar(
    hotelId: string,
    params?: {
      start_date?: string;
      end_date?: string;
      meal_type?: string;
      published_only?: boolean;
    }
  ): Promise<DailyMenuDetail[]> {
    const { data } = await apiClient.get<DailyMenuDetail[]>(
      `/hotels/${hotelId}/menus/calendar`,
      { params }
    );
    return data;
  },

  async upsertDailyMenu(
    hotelId: string,
    payload: {
      menu_date: string;
      meal_type: string;
      title?: string;
      notes?: string;
      is_published: boolean;
      items: MenuItemInput[];
    }
  ): Promise<DailyMenuDetail> {
    const { data } = await apiClient.put<DailyMenuDetail>(
      `/hotels/${hotelId}/menus/daily`,
      payload
    );
    return data;
  },

  async createWeeklyMenus(
    hotelId: string,
    payload: {
      start_date: string;
      slots: Array<{
        day_offset: number;
        meal_type: string;
        title?: string;
        notes?: string;
        is_published: boolean;
        items: MenuItemInput[];
      }>;
    }
  ): Promise<DailyMenuDetail[]> {
    const { data } = await apiClient.post<DailyMenuDetail[]>(
      `/hotels/${hotelId}/menus/weekly`,
      payload
    );
    return data;
  },

  // Meal Plans V4
  async listPlans(
    hotelId: string,
    params?: { published_only?: boolean; page?: number; page_size?: number }
  ): Promise<PaginatedResponse<MealPlanV4>> {
    const { data } = await apiClient.get<PaginatedResponse<MealPlanV4>>(
      `/hotels/${hotelId}/plans`,
      { params }
    );
    return data;
  },

  async createPlan(hotelId: string, payload: MealPlanCreateV4Payload): Promise<MealPlanV4> {
    const { data } = await apiClient.post<MealPlanV4>(`/hotels/${hotelId}/plans`, payload);
    return data;
  },

  async togglePlanPublish(
    hotelId: string,
    planId: string,
    is_published: boolean
  ): Promise<MealPlanV4> {
    const { data } = await apiClient.patch<MealPlanV4>(
      `/hotels/${hotelId}/plans/${planId}/publish`,
      null,
      { params: { is_published } }
    );
    return data;
  },

  // Public Discovery (Approved Hotels)
  async browsePublicMenus(
    hotelId: string,
    params?: { start_date?: string; end_date?: string; meal_type?: string }
  ): Promise<DailyMenuDetail[]> {
    const { data } = await apiClient.get<DailyMenuDetail[]>(
      `/discover/hotels/${hotelId}/menus`,
      { params }
    );
    return data;
  },

  async browsePublicPlans(hotelId: string): Promise<MealPlanV4[]> {
    const { data } = await apiClient.get<MealPlanV4[]>(`/discover/hotels/${hotelId}/plans`);
    return data;
  },

  // Student Meal Selections
  async listMealSelections(hotelId: string): Promise<MealSelectionRecord[]> {
    const { data } = await apiClient.get<MealSelectionRecord[]>(
      `/hotels/${hotelId}/meal-selections`
    );
    return data;
  },

  async createMealSelection(
    hotelId: string,
    payload: {
      menu_id: string;
      menu_item_id?: string | null;
      selection_mode: MealSelectionPolicy;
      selected_customizations: Record<string, unknown>;
    }
  ): Promise<MealSelectionRecord> {
    const { data } = await apiClient.post<MealSelectionRecord>(
      `/hotels/${hotelId}/meal-selections`,
      payload
    );
    return data;
  },
};
