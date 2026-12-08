import csv
import io
from datetime import date, datetime, time, timedelta, timezone
from typing import Dict, List, Optional, Tuple
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import ensure_utc, utcnow
from app.models.hotel import Hotel, HotelMembership, HotelRole
from app.models.tenant import (
    AttendanceRecord,
    CreditAccount,
    CreditAccountStatus,
    CreditTransaction,
    CreditTransactionType,
    MealCancellation,
    PaymentRecord,
    PaymentStatus,
    RefundRecord,
    RefundStatus,
    Subscription,
    SubscriptionStatus,
)
from app.models.notification import GeneratedReport
from app.models.user import User
from app.schemas.attendance import AttendanceRecordView
from app.schemas.common import PaginatedResponse
from app.schemas.hotel_dashboard import (
    CancellationStatisticsSummary,
    ComprehensiveReportsResponse,
    CreditReportSummary,
    DailyAttendanceReportRow,
    DailyAttendanceTrendPoint,
    DashboardOverviewMetricsResponse,
    EnrichedHotelSubscriptionResponse,
    ExpiringSubscriptionSummary,
    HotelStudentDetailResponse,
    HotelStudentRowResponse,
    MealConsumptionReportRow,
    MonthlyAttendanceDayRow,
    PaymentReportSummary,
    SubscriptionReportSummary,
    UnusedMealCreditsSummary,
    WeeklyMealConsumptionRow,
)
from app.services import attendance_service, credit_service


async def get_dashboard_overview(
    db: AsyncSession,
    *,
    hotel: Hotel,
    caller_role: HotelRole,
) -> DashboardOverviewMetricsResponse:
    now_local = credit_service.get_hotel_local_now(hotel)
    today_local = now_local.date()
    tz = credit_service.get_hotel_tz(hotel)
    now_utc = utcnow()

    total_active_students = int(
        (
            await db.execute(
                select(func.count(HotelMembership.id)).where(
                    HotelMembership.hotel_id == hotel.id,
                    HotelMembership.role == HotelRole.STUDENT,
                    HotelMembership.is_active.is_(True),
                )
            )
        ).scalar()
        or 0
    )

    att_summary = await attendance_service.get_owner_attendance_summary(
        db, hotel=hotel, target_date=today_local
    )

    # Active & expiring subscriptions (within 7 days)
    subs_rows = (
        await db.execute(
            select(Subscription, User.full_name, User.email)
            .join(User, User.id == Subscription.student_user_id)
            .where(
                Subscription.hotel_id == hotel.id,
                Subscription.status == SubscriptionStatus.ACTIVE.value,
            )
            .order_by(Subscription.ends_at.asc())
        )
    ).all()

    seven_days_utc = now_utc + timedelta(days=7)
    active_count = 0
    expiring_count = 0
    expiring_items: List[ExpiringSubscriptionSummary] = []

    for sub, full_name, email in subs_rows:
        ends = ensure_utc(sub.ends_at)
        if ends <= now_utc:
            continue
        active_count += 1
        if ends <= seven_days_utc:
            expiring_count += 1
            days_left = max(0, (ends.astimezone(tz).date() - today_local).days)
            expiring_items.append(
                ExpiringSubscriptionSummary(
                    subscription_id=sub.id,
                    student_user_id=sub.student_user_id,
                    student_name=full_name,
                    student_email=email,
                    plan_name=str((sub.plan_snapshot or {}).get("name") or "Meal Plan"),
                    meals_remaining=sub.meals_remaining,
                    ends_at=sub.ends_at,
                    days_remaining=days_left,
                )
            )

    # Monthly revenue (strictly exposed only to HOTEL_OWNER)
    monthly_revenue: Optional[int] = None
    if caller_role == HotelRole.HOTEL_OWNER:
        month_start_local = datetime(today_local.year, today_local.month, 1, tzinfo=tz)
        month_start_utc = month_start_local.astimezone(timezone.utc)
        paid_statuses = [
            PaymentStatus.PAID.value,
            PaymentStatus.CAPTURED.value,
            PaymentStatus.RECORDED_OFFLINE.value,
        ]
        gross = int(
            (
                await db.execute(
                    select(func.coalesce(func.sum(PaymentRecord.amount_paise), 0)).where(
                        PaymentRecord.hotel_id == hotel.id,
                        PaymentRecord.status.in_(paid_statuses),
                        PaymentRecord.created_at >= month_start_utc,
                    )
                )
            ).scalar()
            or 0
        )
        refunded = int(
            (
                await db.execute(
                    select(func.coalesce(func.sum(RefundRecord.amount_paise), 0)).where(
                        RefundRecord.hotel_id == hotel.id,
                        RefundRecord.status == RefundStatus.PROCESSED.value,
                        RefundRecord.created_at >= month_start_utc,
                    )
                )
            ).scalar()
            or 0
        )
        monthly_revenue = max(0, gross - refunded)

    # 7-day daily attendance trend (ending today_local)
    meal_codes = await attendance_service._get_hotel_meal_type_codes(db, hotel.id)
    trend_start = today_local - timedelta(days=6)
    att_rows = (
        await db.execute(
            select(AttendanceRecord.service_date, func.count(AttendanceRecord.id))
            .where(
                AttendanceRecord.hotel_id == hotel.id,
                AttendanceRecord.service_date >= trend_start,
                AttendanceRecord.service_date <= today_local,
            )
            .group_by(AttendanceRecord.service_date)
        )
    ).all()
    att_by_day = {d: int(c) for d, c in att_rows}

    canc_rows = (
        await db.execute(
            select(MealCancellation.meal_date, func.count(MealCancellation.id))
            .where(
                MealCancellation.hotel_id == hotel.id,
                MealCancellation.meal_date >= trend_start,
                MealCancellation.meal_date <= today_local,
            )
            .group_by(MealCancellation.meal_date)
        )
    ).all()
    canc_by_day = {d: int(c) for d, c in canc_rows}

    trend: List[DailyAttendanceTrendPoint] = []
    for offset in range(6, -1, -1):
        day = today_local - timedelta(days=offset)
        day_exp = 0
        for code in meal_codes:
            exp_item = await credit_service.compute_expected_meal_count(db, hotel, day, code)
            day_exp += exp_item.expected_meal_count
        trend.append(
            DailyAttendanceTrendPoint(
                service_date=day,
                expected_meals=day_exp,
                checked_in=att_by_day.get(day, 0),
                cancelled=canc_by_day.get(day, 0),
            )
        )

    return DashboardOverviewMetricsResponse(
        hotel_id=hotel.id,
        hotel_name=hotel.name,
        hotel_timezone=credit_service.get_hotel_timezone_name(hotel),
        service_date=today_local,
        total_active_students=total_active_students,
        todays_expected_meals=att_summary.expected_meals,
        todays_checked_in=att_summary.total_checked_in,
        cancelled_meals=att_summary.cancelled_meals,
        pending_arrivals=att_summary.pending_arrivals,
        monthly_revenue_paise=monthly_revenue,
        active_subscriptions=active_count,
        expiring_subscriptions=expiring_count,
        daily_trend=trend,
        expiring_soon_items=expiring_items[:10],
    )


async def list_hotel_students_directory(
    db: AsyncSession,
    *,
    hotel: Hotel,
    caller_role: HotelRole,
    q: Optional[str],
    status_filter: str,
    page: int,
    page_size: int,
) -> PaginatedResponse[HotelStudentRowResponse]:
    stmt = (
        select(HotelMembership, User)
        .join(User, User.id == HotelMembership.user_id)
        .where(
            HotelMembership.hotel_id == hotel.id,
            HotelMembership.role == HotelRole.STUDENT,
        )
        .order_by(HotelMembership.created_at.desc())
    )
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                User.full_name.ilike(pattern),
                User.email.ilike(pattern),
                User.phone_number.ilike(pattern),
            )
        )

    all_rows = (await db.execute(stmt)).all()
    now_utc = utcnow()
    seven_days = now_utc + timedelta(days=7)

    filtered_items: List[HotelStudentRowResponse] = []
    for membership, user in all_rows:
        subs = (
            await db.execute(
                select(Subscription)
                .where(
                    Subscription.hotel_id == hotel.id,
                    Subscription.student_user_id == user.id,
                )
                .order_by(Subscription.created_at.desc())
            )
        ).scalars().all()

        active_subs = [
            s for s in subs
            if s.status == SubscriptionStatus.ACTIVE.value and ensure_utc(s.ends_at) > now_utc
        ]
        expiring_subs = [s for s in active_subs if ensure_utc(s.ends_at) <= seven_days]

        if status_filter == "active" and (not membership.is_active or len(active_subs) == 0):
            continue
        if status_filter == "expiring" and len(expiring_subs) == 0:
            continue
        if status_filter == "inactive" and (membership.is_active and len(active_subs) > 0):
            continue

        accounts = (
            await db.execute(
                select(CreditAccount).where(
                    CreditAccount.hotel_id == hotel.id,
                    CreditAccount.student_user_id == user.id,
                )
            )
        ).scalars().all()
        avail_credits = sum(
            max(0, a.current_balance - a.reserved_credits)
            for a in accounts
            if a.status == "ACTIVE"
        )

        last_att: Optional[datetime] = None
        if caller_role == HotelRole.HOTEL_OWNER:
            last_att = (
                await db.execute(
                    select(func.max(AttendanceRecord.scanned_at)).where(
                        AttendanceRecord.hotel_id == hotel.id,
                        AttendanceRecord.student_user_id == user.id,
                    )
                )
            ).scalar_one_or_none()

        latest_sub = subs[0] if subs else None
        filtered_items.append(
            HotelStudentRowResponse(
                user_id=user.id,
                full_name=user.full_name,
                email=user.email,
                phone_number=user.phone_number,
                is_active=membership.is_active,
                active_subscriptions=len(active_subs),
                total_subscriptions=len(subs),
                available_credits=avail_credits,
                latest_subscription_status=latest_sub.status if latest_sub else None,
                latest_subscription_ends_at=latest_sub.ends_at if latest_sub else None,
                last_attendance_at=last_att,
                joined_at=membership.created_at,
            )
        )

    total = len(filtered_items)
    start_idx = (page - 1) * page_size
    sliced = filtered_items[start_idx : start_idx + page_size]
    return PaginatedResponse.create(items=sliced, total=total, page=page, page_size=page_size)


async def get_hotel_student_detail(
    db: AsyncSession,
    *,
    hotel: Hotel,
    caller_role: HotelRole,
    student_user_id: UUID,
) -> HotelStudentDetailResponse:
    row = (
        await db.execute(
            select(HotelMembership, User)
            .join(User, User.id == HotelMembership.user_id)
            .where(
                HotelMembership.hotel_id == hotel.id,
                HotelMembership.user_id == student_user_id,
                HotelMembership.role == HotelRole.STUDENT,
            )
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Student not found in this hotel",
        )
    membership, user = row

    subs = (
        await db.execute(
            select(Subscription)
            .where(
                Subscription.hotel_id == hotel.id,
                Subscription.student_user_id == user.id,
            )
            .order_by(Subscription.created_at.desc())
        )
    ).scalars().all()

    enriched_subs = [
        EnrichedHotelSubscriptionResponse(
            id=s.id,
            hotel_id=s.hotel_id,
            student_user_id=s.student_user_id,
            student_name=user.full_name,
            student_email=user.email,
            meal_plan_id=s.meal_plan_id,
            plan_name=str((s.plan_snapshot or {}).get("name") or "Meal Plan"),
            status=s.status,
            total_credits=s.total_credits,
            meals_remaining=s.meals_remaining,
            amount_paise=s.amount_paise,
            starts_at=s.starts_at,
            ends_at=s.ends_at,
            created_at=s.created_at,
        )
        for s in subs
    ]

    accounts = (
        await db.execute(
            select(CreditAccount).where(
                CreditAccount.hotel_id == hotel.id,
                CreditAccount.student_user_id == user.id,
            )
        )
    ).scalars().all()
    avail_credits = sum(
        max(0, a.current_balance - a.reserved_credits) for a in accounts if a.status == "ACTIVE"
    )

    tx_rows = (
        await db.execute(
            select(CreditTransaction)
            .join(CreditAccount, CreditAccount.id == CreditTransaction.account_id)
            .where(
                CreditAccount.hotel_id == hotel.id,
                CreditAccount.student_user_id == user.id,
            )
            .order_by(CreditTransaction.created_at.desc())
            .limit(100)
        )
    ).scalars().all()
    credit_history = [credit_service.serialize_credit_transaction(t) for t in tx_rows]

    # Attendance history strictly restricted to HOTEL_OWNER (per Phase 7 / A2 decision)
    attendance_history: List[AttendanceRecordView] = []
    total_checkins: Optional[int] = None
    if caller_role == HotelRole.HOTEL_OWNER:
        att_rows = (
            await db.execute(
                select(AttendanceRecord)
                .where(
                    AttendanceRecord.hotel_id == hotel.id,
                    AttendanceRecord.student_user_id == user.id,
                )
                .order_by(AttendanceRecord.scanned_at.desc())
                .limit(100)
            )
        ).scalars().all()
        total_checkins = len(att_rows)
        attendance_history = [
            AttendanceRecordView(
                id=a.id,
                hotel_id=a.hotel_id,
                subscription_id=a.subscription_id,
                student_user_id=a.student_user_id,
                student_name=user.full_name,
                student_email=user.email,
                service_date=a.service_date,
                meal_type=a.meal_type,
                status=a.status,
                scanned_at=a.scanned_at,
            )
            for a in att_rows
        ]

    return HotelStudentDetailResponse(
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        phone_number=user.phone_number,
        is_active=membership.is_active,
        joined_at=membership.created_at,
        available_credits=avail_credits,
        total_checkins=total_checkins,
        subscriptions=enriched_subs,
        attendance_history=attendance_history,
        credit_history=credit_history,
    )


async def list_enriched_hotel_subscriptions(
    db: AsyncSession,
    *,
    hotel: Hotel,
    q: Optional[str],
    status_filter: Optional[str],
    page: int,
    page_size: int,
) -> PaginatedResponse[EnrichedHotelSubscriptionResponse]:
    stmt = (
        select(Subscription, User.full_name, User.email)
        .join(User, User.id == Subscription.student_user_id)
        .where(Subscription.hotel_id == hotel.id)
        .order_by(Subscription.created_at.desc())
    )
    if status_filter and status_filter.upper() != "ALL":
        stmt = stmt.where(Subscription.status == status_filter.upper())
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(or_(User.full_name.ilike(pattern), User.email.ilike(pattern)))

    rows = (await db.execute(stmt)).all()
    total = len(rows)
    sliced = rows[(page - 1) * page_size : page * page_size]

    items = [
        EnrichedHotelSubscriptionResponse(
            id=sub.id,
            hotel_id=sub.hotel_id,
            student_user_id=sub.student_user_id,
            student_name=full_name,
            student_email=email,
            meal_plan_id=sub.meal_plan_id,
            plan_name=str((sub.plan_snapshot or {}).get("name") or "Meal Plan"),
            status=sub.status,
            total_credits=sub.total_credits,
            meals_remaining=sub.meals_remaining,
            amount_paise=sub.amount_paise,
            starts_at=sub.starts_at,
            ends_at=sub.ends_at,
            created_at=sub.created_at,
        )
        for sub, full_name, email in sliced
    ]
    return PaginatedResponse.create(items=items, total=total, page=page, page_size=page_size)


async def _query_filtered_attendance(
    db: AsyncSession,
    *,
    hotel_id: UUID,
    date_from: Optional[date],
    date_to: Optional[date],
    meal_type: Optional[str],
    q: Optional[str],
) -> List[AttendanceRecordView]:
    stmt = (
        select(AttendanceRecord, User.full_name, User.email)
        .join(User, User.id == AttendanceRecord.student_user_id)
        .where(AttendanceRecord.hotel_id == hotel_id)
        .order_by(AttendanceRecord.scanned_at.desc())
    )
    if date_from is not None:
        stmt = stmt.where(AttendanceRecord.service_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(AttendanceRecord.service_date <= date_to)
    if meal_type and meal_type.upper() != "ALL":
        stmt = stmt.where(AttendanceRecord.meal_type == meal_type.strip().upper().replace(" ", "_"))
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(or_(User.full_name.ilike(pattern), User.email.ilike(pattern)))

    rows = (await db.execute(stmt)).all()
    return [
        AttendanceRecordView(
            id=att.id,
            hotel_id=att.hotel_id,
            subscription_id=att.subscription_id,
            student_user_id=att.student_user_id,
            student_name=full_name,
            student_email=email,
            service_date=att.service_date,
            meal_type=att.meal_type,
            status=att.status,
            scanned_at=att.scanned_at,
        )
        for att, full_name, email in rows
    ]


async def list_attendance_history(
    db: AsyncSession,
    *,
    hotel: Hotel,
    date_from: Optional[date],
    date_to: Optional[date],
    meal_type: Optional[str],
    q: Optional[str],
    page: int,
    page_size: int,
) -> PaginatedResponse[AttendanceRecordView]:
    all_rows = await _query_filtered_attendance(
        db,
        hotel_id=hotel.id,
        date_from=date_from,
        date_to=date_to,
        meal_type=meal_type,
        q=q,
    )
    total = len(all_rows)
    sliced = all_rows[(page - 1) * page_size : page * page_size]
    return PaginatedResponse.create(items=sliced, total=total, page=page, page_size=page_size)


async def export_attendance_bytes(
    db: AsyncSession,
    *,
    hotel: Hotel,
    date_from: Optional[date],
    date_to: Optional[date],
    meal_type: Optional[str],
    q: Optional[str],
    export_format: str,
) -> Tuple[bytes, str, str]:
    rows = await _query_filtered_attendance(
        db,
        hotel_id=hotel.id,
        date_from=date_from,
        date_to=date_to,
        meal_type=meal_type,
        q=q,
    )
    slug = hotel.slug or "hotel"

    if export_format.lower() == "excel":
        # Excel-compatible UTF-16/UTF-8 SpreadsheetML / HTML-XML table opened cleanly by Microsoft Excel
        lines = [
            "<?xml version=\"1.0\"?>",
            "<Workbook xmlns=\"urn:schemas-microsoft-com:office:spreadsheet\" "
            "xmlns:ss=\"urn:schemas-microsoft-com:office:spreadsheet\">",
            "<Worksheet ss:Name=\"Attendance\"><Table>",
            "<Row>"
            "<Cell><Data ss:Type=\"String\">Attendance ID</Data></Cell>"
            "<Cell><Data ss:Type=\"String\">Student Name</Data></Cell>"
            "<Cell><Data ss:Type=\"String\">Student Email</Data></Cell>"
            "<Cell><Data ss:Type=\"String\">Service Date</Data></Cell>"
            "<Cell><Data ss:Type=\"String\">Meal Type</Data></Cell>"
            "<Cell><Data ss:Type=\"String\">Status</Data></Cell>"
            "<Cell><Data ss:Type=\"String\">Scanned At (UTC)</Data></Cell>"
            "</Row>",
        ]
        for r in rows:
            esc = lambda s: (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            lines.append(
                "<Row>"
                f"<Cell><Data ss:Type=\"String\">{r.id}</Data></Cell>"
                f"<Cell><Data ss:Type=\"String\">{esc(r.student_name)}</Data></Cell>"
                f"<Cell><Data ss:Type=\"String\">{esc(r.student_email or '')}</Data></Cell>"
                f"<Cell><Data ss:Type=\"String\">{r.service_date.isoformat()}</Data></Cell>"
                f"<Cell><Data ss:Type=\"String\">{esc(r.meal_type)}</Data></Cell>"
                f"<Cell><Data ss:Type=\"String\">{esc(r.status)}</Data></Cell>"
                f"<Cell><Data ss:Type=\"String\">{r.scanned_at.isoformat()}</Data></Cell>"
                "</Row>"
            )
        lines.append("</Table></Worksheet></Workbook>")
        return (
            "\n".join(lines).encode("utf-8"),
            "application/vnd.ms-excel",
            f"{slug}-attendance.xls",
        )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["Attendance ID", "Student Name", "Student Email", "Subscription ID", "Service Date", "Meal Type", "Status", "Scanned At"]
    )
    for r in rows:
        writer.writerow(
            [
                str(r.id),
                r.student_name,
                r.student_email or "",
                str(r.subscription_id),
                r.service_date.isoformat(),
                r.meal_type,
                r.status,
                r.scanned_at.isoformat(),
            ]
        )
    return buf.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8", f"{slug}-attendance.csv"


async def build_comprehensive_reports(
    db: AsyncSession,
    *,
    hotel: Hotel,
    target_date: Optional[date] = None,
    month_str: Optional[str] = None,
) -> ComprehensiveReportsResponse:
    now_local = credit_service.get_hotel_local_now(hotel)
    effective_date = target_date or now_local.date()
    effective_month = month_str or effective_date.strftime("%Y-%m")
    yr, mo = [int(p) for p in effective_month.split("-")]
    month_start = date(yr, mo, 1)
    if mo == 12:
        month_end = date(yr + 1, 1, 1) - timedelta(days=1)
    else:
        month_end = date(yr, mo + 1, 1) - timedelta(days=1)

    # 1. Daily Attendance Report
    daily_summary = await attendance_service.get_owner_attendance_summary(
        db, hotel=hotel, target_date=effective_date
    )
    daily_report = [
        DailyAttendanceReportRow(
            meal_type=m.meal_type,
            expected_meals=m.expected_meals,
            checked_in_count=m.checked_in_count,
            cancelled_count=m.cancelled_count,
            pending_arrivals=m.pending_arrivals,
            attendance_rate_pct=(
                round((m.checked_in_count / m.expected_meals) * 100.0, 1)
                if m.expected_meals > 0
                else 0.0
            ),
        )
        for m in daily_summary.meal_breakdown
    ]

    # 2. Monthly Attendance Report
    month_att_rows = (
        await db.execute(
            select(
                AttendanceRecord.service_date,
                func.count(AttendanceRecord.id),
                func.count(func.distinct(AttendanceRecord.student_user_id)),
            )
            .where(
                AttendanceRecord.hotel_id == hotel.id,
                AttendanceRecord.service_date >= month_start,
                AttendanceRecord.service_date <= month_end,
            )
            .group_by(AttendanceRecord.service_date)
            .order_by(AttendanceRecord.service_date.asc())
        )
    ).all()
    month_canc_rows = (
        await db.execute(
            select(MealCancellation.meal_date, func.count(MealCancellation.id))
            .where(
                MealCancellation.hotel_id == hotel.id,
                MealCancellation.meal_date >= month_start,
                MealCancellation.meal_date <= month_end,
            )
            .group_by(MealCancellation.meal_date)
        )
    ).all()
    canc_map = {d: int(c) for d, c in month_canc_rows}
    monthly_report = [
        MonthlyAttendanceDayRow(
            service_date=d,
            checked_in_count=int(cnt),
            unique_students=int(uniq),
            cancelled_count=canc_map.get(d, 0),
        )
        for d, cnt, uniq in month_att_rows
    ]

    # 3. Meal Consumption Report
    meal_codes = await attendance_service._get_hotel_meal_type_codes(db, hotel.id)
    att_by_meal = (
        await db.execute(
            select(AttendanceRecord.meal_type, func.count(AttendanceRecord.id))
            .where(
                AttendanceRecord.hotel_id == hotel.id,
                AttendanceRecord.service_date >= month_start,
                AttendanceRecord.service_date <= month_end,
            )
            .group_by(AttendanceRecord.meal_type)
        )
    ).all()
    consumed_map = {str(m).upper(): int(c) for m, c in att_by_meal}

    canc_by_meal = (
        await db.execute(
            select(MealCancellation.meal_type, func.count(MealCancellation.id))
            .where(
                MealCancellation.hotel_id == hotel.id,
                MealCancellation.meal_date >= month_start,
                MealCancellation.meal_date <= month_end,
            )
            .group_by(MealCancellation.meal_type)
        )
    ).all()
    canc_meal_map = {str(m).upper(): int(c) for m, c in canc_by_meal}

    closed_tx_count = int(
        (
            await db.execute(
                select(func.count(CreditTransaction.id)).where(
                    CreditTransaction.hotel_id == hotel.id,
                    CreditTransaction.transaction_type == CreditTransactionType.HOTEL_CLOSED.value,
                )
            )
        ).scalar()
        or 0
    )
    meal_consumption = [
        MealConsumptionReportRow(
            meal_type=code,
            consumed_credits=consumed_map.get(code.upper(), 0),
            cancelled_meals=canc_meal_map.get(code.upper(), 0),
            hotel_closed_credits=closed_tx_count if idx == 0 else 0,
        )
        for idx, code in enumerate(meal_codes)
    ]

    # 4. Subscription Report
    all_subs = (
        await db.execute(select(Subscription).where(Subscription.hotel_id == hotel.id))
    ).scalars().all()
    now_utc = utcnow()
    seven_days = now_utc + timedelta(days=7)
    sub_summary = SubscriptionReportSummary(
        total_subscriptions=len(all_subs),
        active_count=sum(1 for s in all_subs if s.status == SubscriptionStatus.ACTIVE.value),
        pending_payment_count=sum(1 for s in all_subs if s.status == SubscriptionStatus.PENDING_PAYMENT.value),
        expired_count=sum(1 for s in all_subs if s.status == SubscriptionStatus.EXPIRED.value),
        cancelled_count=sum(1 for s in all_subs if s.status == SubscriptionStatus.CANCELLED.value),
        refunded_count=sum(1 for s in all_subs if s.status == SubscriptionStatus.REFUNDED.value),
        expiring_within_7_days=sum(
            1
            for s in all_subs
            if s.status == SubscriptionStatus.ACTIVE.value and now_utc < ensure_utc(s.ends_at) <= seven_days
        ),
    )

    # 5. Payment Report
    all_payments = (
        await db.execute(select(PaymentRecord).where(PaymentRecord.hotel_id == hotel.id))
    ).scalars().all()
    online_paid = sum(
        p.amount_paise
        for p in all_payments
        if not p.is_manual and p.status in (PaymentStatus.CAPTURED.value, PaymentStatus.PAID.value)
    )
    manual_paid = sum(
        p.amount_paise
        for p in all_payments
        if p.is_manual and p.status in (PaymentStatus.RECORDED_OFFLINE.value, PaymentStatus.PAID.value)
    )
    failed_cnt = sum(1 for p in all_payments if p.status == PaymentStatus.FAILED.value)
    refunded_total = int(
        (
            await db.execute(
                select(func.coalesce(func.sum(RefundRecord.amount_paise), 0)).where(
                    RefundRecord.hotel_id == hotel.id,
                    RefundRecord.status == RefundStatus.PROCESSED.value,
                )
            )
        ).scalar()
        or 0
    )
    gross = online_paid + manual_paid
    payment_summary = PaymentReportSummary(
        online_captured_paise=online_paid,
        manual_offline_paise=manual_paid,
        gross_collected_paise=gross,
        failed_attempts_count=failed_cnt,
        refunded_paise=refunded_total,
        net_revenue_paise=max(0, gross - refunded_total),
    )

    # 6. Credit Report + Unused Meal Credits
    accounts = (
        await db.execute(select(CreditAccount).where(CreditAccount.hotel_id == hotel.id))
    ).scalars().all()
    txs = (
        await db.execute(select(CreditTransaction).where(CreditTransaction.hotel_id == hotel.id))
    ).scalars().all()
    credit_summary = CreditReportSummary(
        total_accounts=len(accounts),
        total_initial_issued=sum(
            t.amount for t in txs if t.transaction_type == CreditTransactionType.INITIAL_CREDIT.value
        ),
        total_consumed=sum(
            abs(t.amount) for t in txs if t.transaction_type == CreditTransactionType.MEAL_CONSUMED.value
        ),
        total_admin_adjusted=sum(
            t.amount for t in txs if t.transaction_type == CreditTransactionType.ADMIN_ADJUSTMENT.value
        ),
        total_expired=sum(
            abs(t.amount) for t in txs if t.transaction_type == CreditTransactionType.EXPIRY.value
        ),
        total_rollover_preserved=sum(a.rollover_credits for a in accounts),
        total_outstanding_balance=sum(a.current_balance for a in accounts),
    )

    active_accounts = [a for a in accounts if a.status == CreditAccountStatus.ACTIVE.value]
    unused_summary = UnusedMealCreditsSummary(
        total_active_accounts=len(active_accounts),
        total_unused_credits=sum(max(0, a.current_balance - a.reserved_credits) for a in active_accounts),
        total_reserved_credits=sum(max(0, a.reserved_credits) for a in active_accounts),
        total_rollover_credits=sum(max(0, a.rollover_credits) for a in accounts),
        expiring_unused_credits_7d=sum(
            max(0, a.current_balance - a.reserved_credits)
            for a in active_accounts
            if now_utc < ensure_utc(a.expires_at) <= seven_days
        ),
    )

    # 7. Weekly Meal Consumption (7-day window ending effective_date)
    week_start = effective_date - timedelta(days=6)
    wk_att = (
        await db.execute(
            select(AttendanceRecord.service_date, AttendanceRecord.meal_type, func.count(AttendanceRecord.id))
            .where(
                AttendanceRecord.hotel_id == hotel.id,
                AttendanceRecord.service_date >= week_start,
                AttendanceRecord.service_date <= effective_date,
            )
            .group_by(AttendanceRecord.service_date, AttendanceRecord.meal_type)
        )
    ).all()
    wk_canc = (
        await db.execute(
            select(MealCancellation.meal_date, MealCancellation.meal_type, func.count(MealCancellation.id))
            .where(
                MealCancellation.hotel_id == hotel.id,
                MealCancellation.meal_date >= week_start,
                MealCancellation.meal_date <= effective_date,
            )
            .group_by(MealCancellation.meal_date, MealCancellation.meal_type)
        )
    ).all()
    wk_att_map = {(d, str(m).upper()): int(c) for d, m, c in wk_att}
    wk_canc_map = {(d, str(m).upper()): int(c) for d, m, c in wk_canc}
    weekly_consumption: List[WeeklyMealConsumptionRow] = []
    for offset in range(7):
        d = week_start + timedelta(days=offset)
        for mcode in meal_codes:
            c_cnt = wk_att_map.get((d, mcode.upper()), 0)
            k_cnt = wk_canc_map.get((d, mcode.upper()), 0)
            if c_cnt > 0 or k_cnt > 0:
                weekly_consumption.append(
                    WeeklyMealConsumptionRow(
                        week_date=d,
                        meal_type=mcode,
                        consumed_credits=c_cnt,
                        cancelled_meals=k_cnt,
                    )
                )

    # 8. Cancellation Statistics
    month_canc_all = (
        await db.execute(
            select(MealCancellation).where(
                MealCancellation.hotel_id == hotel.id,
                MealCancellation.meal_date >= month_start,
                MealCancellation.meal_date <= month_end,
            )
        )
    ).scalars().all()
    canc_by_type: Dict[str, int] = {}
    restored_total = 0
    for c in month_canc_all:
        key = str(c.meal_type).upper()
        canc_by_type[key] = canc_by_type.get(key, 0) + 1
        restored_total += int(c.credits_restored or 0)
    total_consumed_month = sum(consumed_map.values())
    denom = total_consumed_month + len(month_canc_all)
    canc_rate = round((len(month_canc_all) / denom) * 100.0, 1) if denom > 0 else 0.0
    cancellation_stats = CancellationStatisticsSummary(
        total_cancellations=len(month_canc_all),
        total_credits_restored=restored_total,
        cancellation_rate_pct=canc_rate,
        by_meal_type=canc_by_type,
    )

    return ComprehensiveReportsResponse(
        hotel_id=hotel.id,
        hotel_name=hotel.name,
        hotel_timezone=credit_service.get_hotel_timezone_name(hotel),
        report_date=effective_date,
        report_month=effective_month,
        daily_attendance=daily_report,
        monthly_attendance=monthly_report,
        meal_consumption=meal_consumption,
        weekly_meal_consumption=weekly_consumption,
        subscriptions=sub_summary,
        payments=payment_summary,
        credits=credit_summary,
        unused_meal_credits=unused_summary,
        cancellation_statistics=cancellation_stats,
    )


async def export_comprehensive_reports_bytes(
    db: AsyncSession,
    *,
    hotel: Hotel,
    target_date: Optional[date] = None,
    month_str: Optional[str] = None,
    export_format: str = "csv",
) -> Tuple[bytes, str, str]:
    report = await build_comprehensive_reports(
        db,
        hotel=hotel,
        target_date=target_date,
        month_str=month_str,
    )
    slug = hotel.slug or "hotel"
    rows_data: List[Tuple[str, str, str, str]] = []

    for d_row in report.daily_attendance:
        rows_data.append(
            (
                "Daily Attendance",
                f"{report.report_date.isoformat()} {d_row.meal_type}",
                f"Checked-in {d_row.checked_in_count}/{d_row.expected_meals}",
                f"Cancelled {d_row.cancelled_count}, Rate {d_row.attendance_rate_pct}%",
            )
        )
    for w_row in report.weekly_meal_consumption:
        rows_data.append(
            (
                "Weekly Meal Consumption",
                f"{w_row.week_date.isoformat()} {w_row.meal_type}",
                f"Consumed {w_row.consumed_credits}",
                f"Cancelled {w_row.cancelled_meals}",
            )
        )
    rows_data.append(
        (
            "Monthly Subscriptions",
            report.report_month,
            f"Total {report.subscriptions.total_subscriptions}, Active {report.subscriptions.active_count}",
            f"Expiring 7d: {report.subscriptions.expiring_within_7_days}",
        )
    )
    rows_data.append(
        (
            "Revenue",
            report.report_month,
            f"Gross INR {report.payments.gross_collected_paise / 100:.2f}",
            f"Net INR {report.payments.net_revenue_paise / 100:.2f} (Refunded INR {report.payments.refunded_paise / 100:.2f})",
        )
    )
    rows_data.append(
        (
            "Unused Meal Credits",
            report.report_month,
            f"Available {report.unused_meal_credits.total_unused_credits}",
            f"Reserved {report.unused_meal_credits.total_reserved_credits}, Expiring 7d: {report.unused_meal_credits.expiring_unused_credits_7d}",
        )
    )
    rows_data.append(
        (
            "Cancellation Statistics",
            report.report_month,
            f"Cancelled {report.cancellation_statistics.total_cancellations} (Restored {report.cancellation_statistics.total_credits_restored})",
            f"Rate {report.cancellation_statistics.cancellation_rate_pct}%",
        )
    )

    if export_format.lower() == "excel":
        esc = lambda s: (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        xml_lines = [
            '<?xml version="1.0"?>',
            '<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">',
            '<Worksheet ss:Name="Hotel Reports"><Table>',
            "<Row>"
            '<Cell><Data ss:Type="String">Section</Data></Cell>'
            '<Cell><Data ss:Type="String">Period / Meal</Data></Cell>'
            '<Cell><Data ss:Type="String">Primary Metric</Data></Cell>'
            '<Cell><Data ss:Type="String">Details</Data></Cell>'
            "</Row>",
        ]
        for sec, per, met, det in rows_data:
            xml_lines.append(
                "<Row>"
                f'<Cell><Data ss:Type="String">{esc(sec)}</Data></Cell>'
                f'<Cell><Data ss:Type="String">{esc(per)}</Data></Cell>'
                f'<Cell><Data ss:Type="String">{esc(met)}</Data></Cell>'
                f'<Cell><Data ss:Type="String">{esc(det)}</Data></Cell>'
                "</Row>"
            )
        xml_lines.append("</Table></Worksheet></Workbook>")
        return (
            "\n".join(xml_lines).encode("utf-8"),
            "application/vnd.ms-excel",
            f"{slug}-reports-{report.report_month}.xls",
        )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Section", "Period / Meal", "Primary Metric", "Details"])
    for sec, per, met, det in rows_data:
        writer.writerow([sec, per, met, det])
    return (
        buf.getvalue().encode("utf-8-sig"),
        "text/csv; charset=utf-8",
        f"{slug}-reports-{report.report_month}.csv",
    )


async def list_generated_reports(
    db: AsyncSession,
    *,
    hotel_id: UUID,
    limit: int = 12,
) -> List[GeneratedReport]:
    rows = (
        await db.execute(
            select(GeneratedReport)
            .where(GeneratedReport.hotel_id == hotel_id)
            .order_by(GeneratedReport.created_at.desc())
            .limit(limit)
        )
    ).scalars().all()
    return list(rows)
