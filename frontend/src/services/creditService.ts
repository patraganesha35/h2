import { apiClient } from './api';
import type { PaginatedResponse } from '@/types/hotel';
import type {
  CreditAccountDetail,
  CreditAccountSummary,
  ExpectedMealCountItem,
  HotelClosureItem,
  MealCancellationConfirmation,
  MealWalletData,
  UpcomingMealSlot,
} from '@/types/credit';

export const creditService = {
  async getMyWallet(): Promise<MealWalletData> {
    const { data } = await apiClient.get<MealWalletData>('/credits/wallet');
    return data;
  },

  async getAccountDetail(subscriptionId: string): Promise<CreditAccountDetail> {
    const { data } = await apiClient.get<CreditAccountDetail>(
      `/credits/accounts/${subscriptionId}`
    );
    return data;
  },

  async listUpcomingMeals(daysAhead = 7): Promise<UpcomingMealSlot[]> {
    const { data } = await apiClient.get<UpcomingMealSlot[]>('/credits/upcoming-meals', {
      params: { days_ahead: daysAhead },
    });
    return data;
  },

  async bookUpcomingMeal(payload: {
    subscription_id: string;
    meal_date: string;
    meal_type: string;
    menu_id?: string;
  }): Promise<UpcomingMealSlot> {
    const { data } = await apiClient.post<UpcomingMealSlot>(
      '/credits/upcoming-meals/book',
      payload
    );
    return data;
  },

  async cancelUpcomingMeal(payload: {
    subscription_id: string;
    meal_date: string;
    meal_type: string;
    reason?: string;
  }): Promise<MealCancellationConfirmation> {
    const { data } = await apiClient.post<MealCancellationConfirmation>(
      '/credits/cancellations',
      payload
    );
    return data;
  },

  // Hotel Management Credit Operations
  async listHotelCreditAccounts(
    hotelId: string,
    page = 1,
    pageSize = 20
  ): Promise<PaginatedResponse<CreditAccountSummary>> {
    const { data } = await apiClient.get<PaginatedResponse<CreditAccountSummary>>(
      `/hotels/${hotelId}/credits/accounts`,
      { params: { page, page_size: pageSize } }
    );
    return data;
  },

  async adjustCredits(
    hotelId: string,
    subscriptionId: string,
    payload: { amount: number; description: string; reference_id?: string }
  ): Promise<CreditAccountDetail> {
    const { data } = await apiClient.post<CreditAccountDetail>(
      `/hotels/${hotelId}/credits/accounts/${subscriptionId}/adjust`,
      payload
    );
    return data;
  },

  async declareHotelClosure(
    hotelId: string,
    payload: { closure_date: string; meal_type: string; reason: string }
  ): Promise<HotelClosureItem> {
    const { data } = await apiClient.post<HotelClosureItem>(
      `/hotels/${hotelId}/credits/closures`,
      payload
    );
    return data;
  },

  async getExpectedMeals(
    hotelId: string,
    targetDate?: string
  ): Promise<ExpectedMealCountItem[]> {
    const { data } = await apiClient.get<ExpectedMealCountItem[]>(
      `/hotels/${hotelId}/credits/expected-meals`,
      { params: targetDate ? { target_date: targetDate } : undefined }
    );
    return data;
  },
};
