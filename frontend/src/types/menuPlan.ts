export type PlanType = 'WEEKLY' | 'MONTHLY' | 'CUSTOM';
export type BillingModel = 'FIXED_CREDIT' | 'CALENDAR_BASED';
export type CreditExpiryPolicy =
  | 'EXPIRE_ON_END'
  | 'EXPIRE_AFTER_GRACE_DAYS'
  | 'CARRY_FORWARD_LIMITED';
export type RolloverPolicy = 'NO_ROLLOVER' | 'PARTIAL_ROLLOVER' | 'FULL_ROLLOVER';
export type MealSelectionPolicy =
  | 'DAILY_SELECTION'
  | 'WEEKLY_SELECTION'
  | 'FIXED_HOTEL_MENU'
  | 'HYBRID_SELECTION';

export interface MealTypeConfig {
  id: string;
  hotel_id: string;
  code: string;
  name: string;
  is_default: boolean;
  default_start_time: string | null;
  default_end_time: string | null;
  display_order: number;
  is_active: boolean;
}

export interface FoodItem {
  id: string;
  hotel_id: string;
  name: string;
  description: string | null;
  image_url: string | null;
  price_paise: number;
  is_vegetarian: boolean;
  is_available: boolean;
  availability_notes: string | null;
  available_meal_types: string[];
  is_archived: boolean;
  created_at: string;
  updated_at: string;
}

export interface FoodItemPayload {
  name: string;
  description?: string;
  image_url?: string | null;
  price_paise: number;
  is_vegetarian: boolean;
  is_available: boolean;
  availability_notes?: string;
  available_meal_types: string[];
}

export interface CustomizationOption {
  name: string;
  choices: string[];
  required: boolean;
  max_select: number;
}

export interface MenuItemEntry {
  id: string;
  hotel_id: string;
  menu_id: string;
  food_item_id: string | null;
  item_name: string;
  item_description: string | null;
  price_paise: number;
  is_vegetarian: boolean;
  image_url: string | null;
  is_available: boolean;
  max_portions: number | null;
  portions_remaining: number | null;
  customization_options: CustomizationOption[];
  sort_order: number;
}

export interface DailyMenuDetail {
  id: string;
  hotel_id: string;
  meal_type_id: string | null;
  menu_date: string;
  meal_type: string;
  title: string | null;
  items_summary: string;
  notes: string | null;
  is_published: boolean;
  published_at: string | null;
  selection_deadline: string | null;
  customization_config: Record<string, unknown>;
  is_active: boolean;
  is_locked: boolean;
  items: MenuItemEntry[];
  created_at: string;
}

export interface MenuItemInput {
  food_item_id: string;
  is_available: boolean;
  max_portions?: number | null;
  customization_options: CustomizationOption[];
  sort_order: number;
}

export interface MealPlanV4 {
  id: string;
  hotel_id: string;
  name: string;
  description: string | null;
  price_paise: number;
  plan_type: PlanType;
  billing_model: BillingModel;
  included_meal_types: string[];
  included_credits: number | null;
  eligible_days: string[];
  duration_days: number;
  meals_per_day: number;
  credit_expiry_policy: CreditExpiryPolicy;
  credit_grace_days: number;
  rollover_policy: RolloverPolicy;
  max_rollover_credits: number;
  cancellation_deadline_hours: number;
  meal_selection_policy: MealSelectionPolicy;
  is_published: boolean;
  is_active: boolean;
  created_at: string;
}

export interface MealPlanCreateV4Payload {
  name: string;
  description: string;
  price_paise: number;
  plan_type: PlanType;
  billing_model: BillingModel;
  included_meal_types: string[];
  included_credits?: number | null;
  eligible_days: string[];
  duration_days: number;
  meals_per_day: number;
  credit_expiry_policy: CreditExpiryPolicy;
  credit_grace_days: number;
  rollover_policy: RolloverPolicy;
  max_rollover_credits: number;
  cancellation_deadline_hours: number;
  meal_selection_policy: MealSelectionPolicy;
  is_published: boolean;
}

export interface MealSelectionRecord {
  id: string;
  hotel_id: string;
  student_user_id: string;
  subscription_id: string | null;
  menu_id: string;
  menu_item_id: string | null;
  selection_date: string;
  meal_type: string;
  selection_mode: MealSelectionPolicy;
  selected_customizations: Record<string, unknown>;
  status: 'SELECTED' | 'CANCELLED';
  created_at: string;
}
