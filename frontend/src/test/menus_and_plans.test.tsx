import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider } from '@/context/AuthContext';
import { AppRoutes } from '@/routes/AppRoutes';
import { authService } from '@/services/authService';
import { menuPlanService } from '@/services/menuPlanService';
import * as apiModule from '@/services/api';
import type { UserProfile } from '@/types/auth';
import type { FoodItem, MealPlanV4 } from '@/types/menuPlan';

vi.mock('@/services/healthService', () => ({
  useHealthCheck: () => ({
    data: { status: 'healthy', database: 'connected', version: '0.4.0', environment: 'test' },
    isSuccess: true,
    isError: false,
    isLoading: false,
  }),
}));

function renderApp(initialEntries: string[]) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={initialEntries}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

const ownerUser: UserProfile = {
  id: 'u-owner',
  full_name: 'Owner Chef',
  email: 'owner@spicegarden.in',
  phone_number: '+919800000001',
  is_active: true,
  is_superuser: false,
  platform_roles: [],
  memberships: [
    {
      id: 'm-1',
      hotel_id: 'h-1',
      hotel_name: 'Spice Garden Mess',
      hotel_slug: 'spice-garden',
      hotel_status: 'APPROVED',
      role: 'HOTEL_OWNER',
      is_active: true,
    },
  ],
  created_at: new Date().toISOString(),
};

const studentUser: UserProfile = {
  ...ownerUser,
  id: 'u-student',
  full_name: 'Student Diner',
  email: 'student@mealpass.edu',
  memberships: [
    {
      ...ownerUser.memberships[0],
      id: 'm-2',
      role: 'STUDENT',
    },
  ],
};

const sampleFood: FoodItem = {
  id: 'food-1',
  hotel_id: 'h-1',
  name: 'Paneer Tikka Thali',
  description: 'Paneer tikka, dal makhani, rotis',
  image_url: null,
  price_paise: 12000,
  is_vegetarian: true,
  is_available: true,
  availability_notes: 'Lunch & Dinner',
  available_meal_types: ['LUNCH', 'DINNER'],
  is_archived: false,
  created_at: new Date().toISOString(),
  updated_at: new Date().toISOString(),
};

const samplePlan: MealPlanV4 = {
  id: 'plan-1',
  hotel_id: 'h-1',
  name: 'Monthly Lunch & Dinner Pass',
  description: '60 meals with flexible daily selection',
  price_paise: 320000,
  plan_type: 'MONTHLY',
  billing_model: 'FIXED_CREDIT',
  included_meal_types: ['LUNCH', 'DINNER'],
  included_credits: 60,
  eligible_days: ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'],
  duration_days: 30,
  meals_per_day: 2,
  credit_expiry_policy: 'EXPIRE_ON_END',
  credit_grace_days: 0,
  rollover_policy: 'NO_ROLLOVER',
  max_rollover_credits: 0,
  cancellation_deadline_hours: 4,
  meal_selection_policy: 'DAILY_SELECTION',
  is_published: true,
  is_active: true,
  created_at: new Date().toISOString(),
};

describe('MealPass Phase 4 Food, Menus & Meal Plans Frontend', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    apiModule.setAuthTokens(null, null);
    vi.spyOn(apiModule, 'getCsrfToken').mockReturnValue('csrf-p4');
  });

  it('creates and archives food items on FoodManagementPage', async () => {
    const user = userEvent.setup();
    vi.spyOn(authService, 'refresh').mockResolvedValue({
      access_token: 'acc-1',
      token_type: 'bearer',
      expires_in: 900,
      csrf_token: 'csrf-p4',
      user: ownerUser,
    });
    vi.spyOn(menuPlanService, 'listMealTypes').mockResolvedValue([]);
    vi.spyOn(menuPlanService, 'listFoodItems').mockResolvedValue({
      items: [sampleFood],
      total: 1,
      page: 1,
      page_size: 50,
      pages: 1,
    });
    const createSpy = vi.spyOn(menuPlanService, 'createFoodItem').mockResolvedValue(sampleFood);
    const archiveSpy = vi
      .spyOn(menuPlanService, 'archiveFoodItem')
      .mockResolvedValue({ ...sampleFood, is_archived: true });

    renderApp(['/hotel/foods']);

    expect(await screen.findByRole('heading', { name: /Food Item Catalog/i })).toBeInTheDocument();
    expect(await screen.findByText(/Paneer Tikka Thali/i)).toBeInTheDocument();

    await user.type(screen.getByLabelText(/Item Name/i), 'Dal Fry Bowl');
    await user.click(screen.getByRole('button', { name: /Create Food Item/i }));

    await waitFor(() => {
      expect(createSpy).toHaveBeenCalledTimes(1);
    });

    await user.click(screen.getByRole('button', { name: /Archive/i }));
    await waitFor(() => {
      expect(archiveSpy).toHaveBeenCalledWith('h-1', 'food-1');
    });
  });

  it('enforces historical lock on past dates and publishes menus on MenuCalendarPage', async () => {
    const user = userEvent.setup();
    vi.spyOn(authService, 'refresh').mockResolvedValue({
      access_token: 'acc-1',
      token_type: 'bearer',
      expires_in: 900,
      csrf_token: 'csrf-p4',
      user: ownerUser,
    });
    vi.spyOn(menuPlanService, 'listMealTypes').mockResolvedValue([
      {
        id: 'mt-1',
        hotel_id: 'h-1',
        code: 'LUNCH',
        name: 'Lunch',
        is_default: true,
        default_start_time: '12:00',
        default_end_time: '14:30',
        display_order: 2,
        is_active: true,
      },
    ]);
    vi.spyOn(menuPlanService, 'listFoodItems').mockResolvedValue({
      items: [sampleFood],
      total: 1,
      page: 1,
      page_size: 100,
      pages: 1,
    });
    vi.spyOn(menuPlanService, 'getMenuCalendar').mockResolvedValue([]);
    const upsertSpy = vi.spyOn(menuPlanService, 'upsertDailyMenu').mockResolvedValue({
      id: 'menu-1',
      hotel_id: 'h-1',
      meal_type_id: 'mt-1',
      menu_date: new Date().toISOString().slice(0, 10),
      meal_type: 'LUNCH',
      title: 'Midday Feast',
      items_summary: 'Paneer Tikka Thali',
      notes: null,
      is_published: true,
      published_at: new Date().toISOString(),
      selection_deadline: null,
      customization_config: {},
      is_active: true,
      is_locked: false,
      items: [],
      created_at: new Date().toISOString(),
    });

    renderApp(['/hotel/menus']);
    expect(
      await screen.findByRole('heading', { name: /Menu Calendar & Meal Types/i })
    ).toBeInTheDocument();

    await user.click(await screen.findByRole('button', { name: /Paneer Tikka Thali/i }));
    await user.click(screen.getByRole('button', { name: /Publish Daily Menu/i }));

    await waitFor(() => {
      expect(upsertSpy).toHaveBeenCalledTimes(1);
    });

    // Moving to a past date locks the composer
    const dateInput = screen.getByLabelText(/Menu Date/i);
    await user.clear(dateInput);
    await user.type(dateInput, '2020-01-01');
    expect(await screen.findByText(/Historical Date Locked/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Publish Daily Menu/i })).toBeDisabled();
  });

  it('creates meal plans and renders subscription plan cards on MealPlansPage', async () => {
    const user = userEvent.setup();
    vi.spyOn(authService, 'refresh').mockResolvedValue({
      access_token: 'acc-1',
      token_type: 'bearer',
      expires_in: 900,
      csrf_token: 'csrf-p4',
      user: ownerUser,
    });
    vi.spyOn(menuPlanService, 'listMealTypes').mockResolvedValue([]);
    vi.spyOn(menuPlanService, 'listPlans').mockResolvedValue({
      items: [samplePlan],
      total: 1,
      page: 1,
      page_size: 50,
      pages: 1,
    });
    const createPlanSpy = vi.spyOn(menuPlanService, 'createPlan').mockResolvedValue(samplePlan);

    renderApp(['/hotel/plans']);
    expect(
      await screen.findByRole('heading', { name: /Meal Subscription Plans/i })
    ).toBeInTheDocument();
    expect(await screen.findByText(/Monthly Lunch & Dinner Pass/i)).toBeInTheDocument();
    expect(screen.getByText(/60 meal credits/i)).toBeInTheDocument();

    await user.type(screen.getByLabelText(/Plan Name/i), 'Weekly Student Starter');
    await user.type(screen.getByLabelText(/^Description$/i), '7-day lunch and dinner pass');
    await user.click(screen.getByRole('button', { name: /Create Meal Plan/i }));

    await waitFor(() => {
      expect(createPlanSpy).toHaveBeenCalledTimes(1);
    });
  });

  it('displays available/unavailable items and blocks selecting unavailable meals on StudentMenusPage', async () => {
    const user = userEvent.setup();
    vi.spyOn(authService, 'refresh').mockResolvedValue({
      access_token: 'acc-stu',
      token_type: 'bearer',
      expires_in: 900,
      csrf_token: 'csrf-p4',
      user: studentUser,
    });
    vi.spyOn(menuPlanService, 'browsePublicPlans').mockResolvedValue([samplePlan]);
    vi.spyOn(menuPlanService, 'browsePublicMenus').mockResolvedValue([
      {
        id: 'menu-stu-1',
        hotel_id: 'h-1',
        meal_type_id: 'mt-1',
        menu_date: new Date().toISOString().slice(0, 10),
        meal_type: 'LUNCH',
        title: 'Today Lunch',
        items_summary: 'Paneer Tikka Thali, Sold Out Halwa',
        notes: null,
        is_published: true,
        published_at: new Date().toISOString(),
        selection_deadline: null,
        customization_config: {},
        is_active: true,
        is_locked: false,
        items: [
          {
            id: 'mi-avail',
            hotel_id: 'h-1',
            menu_id: 'menu-stu-1',
            food_item_id: 'food-1',
            item_name: 'Paneer Tikka Thali',
            item_description: 'Fresh paneer meal',
            price_paise: 12000,
            is_vegetarian: true,
            image_url: null,
            is_available: true,
            max_portions: 20,
            portions_remaining: 15,
            customization_options: [],
            sort_order: 0,
          },
          {
            id: 'mi-unavail',
            hotel_id: 'h-1',
            menu_id: 'menu-stu-1',
            food_item_id: 'food-2',
            item_name: 'Sold Out Halwa',
            item_description: 'Dessert',
            price_paise: 5000,
            is_vegetarian: true,
            image_url: null,
            is_available: false,
            max_portions: 10,
            portions_remaining: 0,
            customization_options: [],
            sort_order: 1,
          },
        ],
        created_at: new Date().toISOString(),
      },
    ]);
    const selectSpy = vi.spyOn(menuPlanService, 'createMealSelection').mockResolvedValue({
      id: 'sel-1',
      hotel_id: 'h-1',
      student_user_id: 'u-student',
      subscription_id: null,
      menu_id: 'menu-stu-1',
      menu_item_id: 'mi-avail',
      selection_date: new Date().toISOString().slice(0, 10),
      meal_type: 'LUNCH',
      selection_mode: 'DAILY_SELECTION',
      selected_customizations: {},
      status: 'SELECTED',
      created_at: new Date().toISOString(),
    });

    renderApp(['/student/menus']);
    expect(await screen.findByText(/Paneer Tikka Thali/i)).toBeInTheDocument();
    expect(screen.getByText(/Sold Out Halwa/i)).toBeInTheDocument();

    const unavailBtn = screen.getByRole('button', { name: /Unavailable for Selection/i });
    expect(unavailBtn).toBeDisabled();

    await user.click(screen.getByRole('button', { name: /^Select Meal$/i }));
    await waitFor(() => {
      expect(selectSpy).toHaveBeenCalledTimes(1);
    });
    expect(await screen.findByText(/Meal selection recorded/i)).toBeInTheDocument();
  });
});
