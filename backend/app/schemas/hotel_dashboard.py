from datetime import date, datetime
from typing import Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel

from app.schemas.attendance import AttendanceRecordView
from app.schemas.credit import CreditTransactionResponse


class DailyAttendanceTrendPoint(BaseModel):
    service_date: date
    expected_meals: int
    checked_in: int
    cancelled: int


class ExpiringSubscriptionSummary(BaseModel):
    subscription_id: UUID
    student_user_id: UUID
    student_name: str
    student_email: str
    plan_name: str
    meals_remaining: int
    ends_at: datetime
    days_remaining: int


class DashboardOverviewMetricsResponse(BaseModel):
    hotel_id: UUID
    hotel_name: str
    hotel_timezone: str
    service_date: date
    total_active_students: int
    todays_expected_meals: int
    todays_checked_in: int
    cancelled_meals: int
    pending_arrivals: int
    monthly_revenue_paise: Optional[int] = None
    active_subscriptions: int
    expiring_subscriptions: int
    daily_trend: List[DailyAttendanceTrendPoint]
    expiring_soon_items: List[ExpiringSubscriptionSummary]


class HotelStudentRowResponse(BaseModel):
    user_id: UUID
    full_name: str
    email: str
    phone_number: Optional[str] = None
    is_active: bool
    active_subscriptions: int
    total_subscriptions: int
    available_credits: int
    latest_subscription_status: Optional[str] = None
    latest_subscription_ends_at: Optional[datetime] = None
    last_attendance_at: Optional[datetime] = None
    joined_at: datetime


class EnrichedHotelSubscriptionResponse(BaseModel):
    id: UUID
    hotel_id: UUID
    student_user_id: UUID
    student_name: str
    student_email: str
    meal_plan_id: UUID
    plan_name: str
    status: str
    total_credits: int
    meals_remaining: int
    amount_paise: int
    starts_at: datetime
    ends_at: datetime
    created_at: datetime


class HotelStudentDetailResponse(BaseModel):
    user_id: UUID
    full_name: str
    email: str
    phone_number: Optional[str] = None
    is_active: bool
    joined_at: datetime
    available_credits: int
    total_checkins: Optional[int] = None
    subscriptions: List[EnrichedHotelSubscriptionResponse]
    attendance_history: List[AttendanceRecordView]
    credit_history: List[CreditTransactionResponse]


class DailyAttendanceReportRow(BaseModel):
    meal_type: str
    expected_meals: int
    checked_in_count: int
    cancelled_count: int
    pending_arrivals: int
    attendance_rate_pct: float


class MonthlyAttendanceDayRow(BaseModel):
    service_date: date
    checked_in_count: int
    unique_students: int
    cancelled_count: int


class MealConsumptionReportRow(BaseModel):
    meal_type: str
    consumed_credits: int
    cancelled_meals: int
    hotel_closed_credits: int


class SubscriptionReportSummary(BaseModel):
    total_subscriptions: int
    active_count: int
    pending_payment_count: int
    expired_count: int
    cancelled_count: int
    refunded_count: int
    expiring_within_7_days: int


class PaymentReportSummary(BaseModel):
    online_captured_paise: int
    manual_offline_paise: int
    gross_collected_paise: int
    failed_attempts_count: int
    refunded_paise: int
    net_revenue_paise: int


class CreditReportSummary(BaseModel):
    total_accounts: int
    total_initial_issued: int
    total_consumed: int
    total_admin_adjusted: int
    total_expired: int
    total_rollover_preserved: int
    total_outstanding_balance: int


class WeeklyMealConsumptionRow(BaseModel):
    week_date: date
    meal_type: str
    consumed_credits: int
    cancelled_meals: int


class UnusedMealCreditsSummary(BaseModel):
    total_active_accounts: int
    total_unused_credits: int
    total_reserved_credits: int
    total_rollover_credits: int
    expiring_unused_credits_7d: int


class CancellationStatisticsSummary(BaseModel):
    total_cancellations: int
    total_credits_restored: int
    cancellation_rate_pct: float
    by_meal_type: Dict[str, int] = {}


class ComprehensiveReportsResponse(BaseModel):
    hotel_id: UUID
    hotel_name: str
    hotel_timezone: str
    report_date: date
    report_month: str
    daily_attendance: List[DailyAttendanceReportRow]
    monthly_attendance: List[MonthlyAttendanceDayRow]
    meal_consumption: List[MealConsumptionReportRow]
    weekly_meal_consumption: List[WeeklyMealConsumptionRow] = []
    subscriptions: SubscriptionReportSummary
    payments: PaymentReportSummary
    credits: CreditReportSummary
    unused_meal_credits: UnusedMealCreditsSummary
    cancellation_statistics: CancellationStatisticsSummary
