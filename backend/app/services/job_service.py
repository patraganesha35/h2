import asyncio
from datetime import date, datetime, timedelta
from typing import Any, Callable, Coroutine, Dict, List, Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.core.security import ensure_utc, utcnow
from app.core.tenancy import set_rls_bypass
from app.models.auth import AuthSession, PasswordResetToken, RefreshToken
from app.models.hotel import Hotel, HotelMembership, HotelRole, HotelStatus
from app.models.notification import (
    BackgroundJobRun,
    GeneratedReport,
    JobRunStatus,
    NotificationChannel,
    NotificationEventType,
)
from app.models.tenant import (
    DEFAULT_MEAL_TYPES,
    HotelQrCode,
    PaymentOrder,
    PaymentOrderStatus,
    Subscription,
    SubscriptionStatus,
)
from app.models.user import User
from app.schemas.notification import BackgroundJobRunResponse
from app.services import (
    credit_service,
    hotel_dashboard_service,
    notification_service,
    subscription_payment_service,
)

logger = get_logger("mealpass.jobs")

SUPPORTED_JOB_NAMES = {
    "expiry_reminders",
    "daily_meal_prep_summaries",
    "qr_session_cleanup",
    "scheduled_notifications",
    "monthly_report_generation",
    "payment_reconciliation",
}


def serialize_job_run(run: BackgroundJobRun) -> BackgroundJobRunResponse:
    return BackgroundJobRunResponse(
        id=run.id,
        job_name=run.job_name,
        job_key=run.job_key,
        hotel_id=run.hotel_id,
        status=run.status,
        attempt_count=run.attempt_count,
        max_attempts=run.max_attempts,
        result_summary=dict(run.result_summary or {}),
        error_message=run.error_message,
        started_at=run.started_at,
        finished_at=run.finished_at,
        created_at=run.created_at,
    )


async def _acquire_redis_job_lock(lock_key: str, ttl_seconds: int = 120) -> Optional[Any]:
    client = await notification_service.get_redis_client()
    if client is None:
        return None
    try:
        acquired = await client.set(f"mealpass:lock:{lock_key}", "1", nx=True, ex=ttl_seconds)
        if not acquired:
            await client.aclose()
            return "LOCKED"
        return client
    except Exception:
        try:
            await client.aclose()
        except Exception:
            pass
        return None


async def _release_redis_job_lock(client: Any, lock_key: str) -> None:
    if client is None or client == "LOCKED":
        return
    try:
        await client.delete(f"mealpass:lock:{lock_key}")
    except Exception:
        pass
    finally:
        try:
            await client.aclose()
        except Exception:
            pass


async def run_job_with_guard(
    db: AsyncSession,
    *,
    job_name: str,
    job_key: Optional[str],
    worker_coro_factory: Callable[[BackgroundJobRun], Coroutine[Any, Any, Dict[str, Any]]],
    hotel_id: Optional[UUID] = None,
    max_attempts: int = 3,
    allow_duplicate: bool = False,
) -> BackgroundJobRunResponse:
    """
    Execute a background job with DB duplicate prevention (`job_key`),
    optional Redis lock, automatic retries, and structured error logging.
    """
    await set_rls_bypass(db, True)
    now = utcnow()

    if job_key and not allow_duplicate:
        existing = (
            await db.execute(select(BackgroundJobRun).where(BackgroundJobRun.job_key == job_key))
        ).scalar_one_or_none()
        if existing is not None and existing.status == JobRunStatus.SUCCEEDED.value:
            summary = dict(existing.result_summary or {})
            summary["duplicate_prevented"] = True
            existing.result_summary = summary
            await db.commit()
            return serialize_job_run(existing)

    lock_client = await _acquire_redis_job_lock(job_key or job_name)
    if lock_client == "LOCKED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Background job {job_name} is already running",
        )

    effective_key = None if allow_duplicate else job_key
    run = BackgroundJobRun(
        job_name=job_name,
        job_key=effective_key,
        hotel_id=hotel_id,
        status=JobRunStatus.RUNNING.value,
        attempt_count=0,
        max_attempts=max_attempts,
        result_summary={},
        started_at=now,
    )
    db.add(run)
    try:
        await db.commit()
        await db.refresh(run)
    except IntegrityError:
        await db.rollback()
        await _release_redis_job_lock(lock_client, job_key or job_name)
        existing = (
            await db.execute(select(BackgroundJobRun).where(BackgroundJobRun.job_key == job_key))
        ).scalar_one_or_none()
        if existing is not None:
            return serialize_job_run(existing)
        raise

    last_err: Optional[str] = None
    try:
        for attempt in range(1, max_attempts + 1):
            run.attempt_count = attempt
            run.status = JobRunStatus.RUNNING.value
            await db.commit()
            try:
                summary = await worker_coro_factory(run)
                run.status = JobRunStatus.SUCCEEDED.value
                run.result_summary = summary
                run.error_message = None
                run.finished_at = utcnow()
                await db.commit()
                await db.refresh(run)
                return serialize_job_run(run)
            except Exception as exc:
                last_err = str(exc)[:1000]
                logger.error(f"Job {job_name} attempt {attempt}/{max_attempts} failed: {last_err}")
                try:
                    await db.rollback()
                except Exception:
                    pass
                run = (
                    await db.execute(select(BackgroundJobRun).where(BackgroundJobRun.id == run.id))
                ).scalar_one()
                run.attempt_count = attempt
                run.error_message = last_err
                if attempt < max_attempts:
                    run.status = JobRunStatus.RETRYING.value
                    await db.commit()
                    await asyncio.sleep(0.05)
                else:
                    run.status = JobRunStatus.FAILED.value
                    run.finished_at = utcnow()
                    await db.commit()
                    await db.refresh(run)
        return serialize_job_run(run)
    finally:
        await _release_redis_job_lock(lock_client, job_key or job_name)


async def run_expiry_reminders_job(
    db: AsyncSession,
    *,
    days_before: int = 3,
    target_date: Optional[date] = None,
    allow_duplicate: bool = False,
) -> BackgroundJobRunResponse:
    now = utcnow()
    eff_date = target_date or now.date()

    async def _execute(_run: BackgroundJobRun) -> Dict[str, Any]:
        window_end = now + timedelta(days=days_before)
        subs = (
            await db.execute(
                select(Subscription).where(Subscription.status == SubscriptionStatus.ACTIVE.value)
            )
        ).scalars().all()

        reminders_sent = 0
        checked = 0
        for sub in subs:
            ends_utc = ensure_utc(sub.ends_at)
            if not (now < ends_utc <= window_end):
                continue
            checked += 1
            hotel = (
                await db.execute(select(Hotel).where(Hotel.id == sub.hotel_id))
            ).scalar_one_or_none()
            hotel_name = hotel.name if hotel else "Partner Hotel"
            plan_name = str((sub.plan_snapshot or {}).get("name") or "Meal Plan")
            days_left = max(1, (ends_utc.date() - eff_date).days)
            dedup = f"expiry_rem:{sub.id}:{eff_date.isoformat()}"
            await notification_service.emit_notification(
                db,
                user_id=sub.student_user_id,
                hotel_id=sub.hotel_id,
                event_type=NotificationEventType.SUBSCRIPTION_EXPIRY_REMINDER.value,
                title=f"Subscription expiring in {days_left} day(s)",
                body=(
                    f"Your {plan_name} pass at {hotel_name} expires on {ends_utc.date().isoformat()} "
                    f"with {sub.meals_remaining} meal credit(s) remaining. Renew soon to continue dining."
                ),
                payload={
                    "subscription_id": str(sub.id),
                    "hotel_name": hotel_name,
                    "ends_at": ends_utc.isoformat(),
                    "meals_remaining": sub.meals_remaining,
                },
                dedup_key=dedup,
            )
            reminders_sent += 1

        return {"checked_expiring": checked, "reminders_emitted": reminders_sent}

    return await run_job_with_guard(
        db,
        job_name="expiry_reminders",
        job_key=f"expiry_reminders:{eff_date.isoformat()}",
        worker_coro_factory=_execute,
        allow_duplicate=allow_duplicate,
    )


async def run_daily_meal_prep_summaries_job(
    db: AsyncSession,
    *,
    target_date: Optional[date] = None,
    allow_duplicate: bool = False,
) -> BackgroundJobRunResponse:
    eff_date = target_date or utcnow().date()

    async def _execute(_run: BackgroundJobRun) -> Dict[str, Any]:
        hotels = (
            await db.execute(
                select(Hotel).where(
                    Hotel.is_active.is_(True),
                    Hotel.status == HotelStatus.APPROVED,
                )
            )
        ).scalars().all()

        hotels_notified = 0
        recipients_notified = 0
        for hotel in hotels:
            local_date = target_date or credit_service.get_hotel_local_now(hotel).date()
            meal_lines: List[str] = []
            total_expected = 0
            for code, _, _, _, _ in DEFAULT_MEAL_TYPES:
                item = await credit_service.compute_expected_meal_count(db, hotel, local_date, code)
                total_expected += item.expected_meal_count
                meal_lines.append(f"{code}: {item.expected_meal_count}")

            managers = (
                await db.execute(
                    select(HotelMembership).where(
                        HotelMembership.hotel_id == hotel.id,
                        HotelMembership.is_active.is_(True),
                        HotelMembership.role.in_([HotelRole.HOTEL_OWNER, HotelRole.HOTEL_MANAGER]),
                    )
                )
            ).scalars().all()
            if not managers:
                continue

            hotels_notified += 1
            for m in managers:
                dedup = f"prep_sum:{hotel.id}:{m.user_id}:{local_date.isoformat()}"
                await notification_service.emit_notification(
                    db,
                    user_id=m.user_id,
                    hotel_id=hotel.id,
                    event_type=NotificationEventType.DAILY_PREP_SUMMARY.value,
                    title=f"Daily Meal Prep Summary — {hotel.name} ({local_date.isoformat()})",
                    body=(
                        f"Expected total meals today: {total_expected}. Breakdown: {', '.join(meal_lines)}."
                    ),
                    payload={
                        "hotel_id": str(hotel.id),
                        "service_date": local_date.isoformat(),
                        "total_expected": total_expected,
                    },
                    dedup_key=dedup,
                )
                recipients_notified += 1

        return {"hotels_summarized": hotels_notified, "recipients_notified": recipients_notified}

    return await run_job_with_guard(
        db,
        job_name="daily_meal_prep_summaries",
        job_key=f"daily_meal_prep_summaries:{eff_date.isoformat()}",
        worker_coro_factory=_execute,
        allow_duplicate=allow_duplicate,
    )


async def run_qr_session_cleanup_job(
    db: AsyncSession,
    *,
    allow_duplicate: bool = False,
) -> BackgroundJobRunResponse:
    now = utcnow()

    async def _execute(_run: BackgroundJobRun) -> Dict[str, Any]:
        retention_cutoff = now - timedelta(days=7)
        stale_order_cutoff = now - timedelta(hours=24)

        del_tokens = await db.execute(
            delete(RefreshToken).where(RefreshToken.expires_at < retention_cutoff)
        )
        del_resets = await db.execute(
            delete(PasswordResetToken).where(PasswordResetToken.expires_at < retention_cutoff)
        )
        del_sessions = await db.execute(
            delete(AuthSession).where(AuthSession.expires_at < retention_cutoff)
        )
        # Never touch active permanent hotel QR codes; only prune old revoked non-active QRs older than 90d
        revoked_cutoff = now - timedelta(days=90)
        del_old_revoked_qr = await db.execute(
            delete(HotelQrCode).where(
                HotelQrCode.is_active.is_(False),
                HotelQrCode.revoked_at.is_not(None),
                HotelQrCode.revoked_at < revoked_cutoff,
            )
        )

        # Expire abandoned PENDING_PAYMENT orders older than 24h cleanly
        stale_subs = (
            await db.execute(
                select(Subscription).where(
                    Subscription.status == SubscriptionStatus.PENDING_PAYMENT.value,
                    Subscription.created_at < stale_order_cutoff,
                )
            )
        ).scalars().all()
        for sub in stale_subs:
            sub.status = SubscriptionStatus.CANCELLED.value
            sub.cancelled_at = now
            sub.cancellation_reason = "Automatic cleanup: unpaid checkout expired after 24 hours"

        await db.commit()
        return {
            "deleted_refresh_tokens": int(del_tokens.rowcount or 0),
            "deleted_reset_tokens": int(del_resets.rowcount or 0),
            "deleted_auth_sessions": int(del_sessions.rowcount or 0),
            "deleted_archived_qrs": int(del_old_revoked_qr.rowcount or 0),
            "expired_pending_subscriptions": len(stale_subs),
        }

    return await run_job_with_guard(
        db,
        job_name="qr_session_cleanup",
        job_key=f"qr_session_cleanup:{now.strftime('%Y-%m-%d-%H')}",
        worker_coro_factory=_execute,
        allow_duplicate=allow_duplicate,
    )


async def run_scheduled_notifications_job(
    db: AsyncSession,
    *,
    allow_duplicate: bool = True,
) -> BackgroundJobRunResponse:
    now = utcnow()

    async def _execute(_run: BackgroundJobRun) -> Dict[str, Any]:
        return await notification_service.dispatch_pending_deliveries(db, now_utc=now)

    return await run_job_with_guard(
        db,
        job_name="scheduled_notifications",
        job_key=f"scheduled_notifications:{now.strftime('%Y-%m-%d-%H-%M')}",
        worker_coro_factory=_execute,
        allow_duplicate=allow_duplicate,
    )


async def run_monthly_report_generation_job(
    db: AsyncSession,
    *,
    target_month: Optional[str] = None,
    allow_duplicate: bool = False,
) -> BackgroundJobRunResponse:
    eff_month = target_month or utcnow().strftime("%Y-%m")

    async def _execute(run: BackgroundJobRun) -> Dict[str, Any]:
        hotels = (
            await db.execute(
                select(Hotel).where(
                    Hotel.is_active.is_(True),
                    Hotel.status == HotelStatus.APPROVED,
                )
            )
        ).scalars().all()

        generated_count = 0
        for hotel in hotels:
            report_data = await hotel_dashboard_service.build_comprehensive_reports(
                db, hotel=hotel, month_str=eff_month
            )
            rep_row = GeneratedReport(
                hotel_id=hotel.id,
                report_month=eff_month,
                report_type="MONTHLY_SUMMARY",
                summary_payload=report_data.model_dump(mode="json"),
                generated_by_job_id=run.id,
            )
            db.add(rep_row)
            await db.flush()
            generated_count += 1

            if hotel.owner_user_id:
                await notification_service.emit_notification(
                    db,
                    user_id=hotel.owner_user_id,
                    hotel_id=hotel.id,
                    event_type=NotificationEventType.MONTHLY_REPORT_READY.value,
                    title=f"Monthly Report Ready ({eff_month}) — {hotel.name}",
                    body=(
                        f"Your monthly attendance, revenue (₹{report_data.payments.net_revenue_paise / 100:.2f}), "
                        f"unused credits ({report_data.unused_meal_credits.total_unused_credits}), and cancellation "
                        f"report for {eff_month} is ready."
                    ),
                    payload={"hotel_id": str(hotel.id), "report_month": eff_month, "report_id": str(rep_row.id)},
                    dedup_key=f"monthly_rep:{hotel.id}:{eff_month}",
                )
        await db.commit()
        return {"report_month": eff_month, "hotels_generated": generated_count}

    return await run_job_with_guard(
        db,
        job_name="monthly_report_generation",
        job_key=f"monthly_report_generation:{eff_month}",
        worker_coro_factory=_execute,
        allow_duplicate=allow_duplicate,
    )


async def run_payment_reconciliation_job(
    db: AsyncSession,
    *,
    allow_duplicate: bool = True,
) -> BackgroundJobRunResponse:
    now = utcnow()

    async def _execute(_run: BackgroundJobRun) -> Dict[str, Any]:
        hotels = (
            await db.execute(
                select(Hotel).where(
                    Hotel.is_active.is_(True),
                    Hotel.status == HotelStatus.APPROVED,
                )
            )
        ).scalars().all()

        total_checked = 0
        total_paid = 0
        total_failed = 0
        hotels_processed = 0
        for hotel in hotels:
            owner_user: Optional[User] = None
            if hotel.owner_user_id:
                owner_user = (
                    await db.execute(select(User).where(User.id == hotel.owner_user_id))
                ).scalar_one_or_none()
            if owner_user is None:
                continue

            pending_cnt = int(
                (
                    await db.execute(
                        select(func.count(PaymentOrder.id)).where(
                            PaymentOrder.hotel_id == hotel.id,
                            PaymentOrder.status.in_(
                                [PaymentOrderStatus.CREATED.value, PaymentOrderStatus.ATTEMPTED.value]
                            ),
                        )
                    )
                ).scalar()
                or 0
            )
            if pending_cnt == 0:
                continue

            res = await subscription_payment_service.reconcile_pending_orders(
                db, hotel=hotel, owner_user=owner_user
            )
            hotels_processed += 1
            total_checked += res.checked
            total_paid += res.reconciled_paid
            total_failed += res.reconciled_failed

        return {
            "hotels_processed": hotels_processed,
            "orders_checked": total_checked,
            "reconciled_paid": total_paid,
            "reconciled_failed": total_failed,
        }

    return await run_job_with_guard(
        db,
        job_name="payment_reconciliation",
        job_key=f"payment_reconciliation:{now.strftime('%Y-%m-%d-%H-%M')}",
        worker_coro_factory=_execute,
        allow_duplicate=allow_duplicate,
    )


async def trigger_named_job(
    db: AsyncSession,
    *,
    job_name: str,
    allow_duplicate: bool = True,
    target_month: Optional[str] = None,
) -> BackgroundJobRunResponse:
    if job_name not in SUPPORTED_JOB_NAMES:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown job '{job_name}'. Supported: {sorted(SUPPORTED_JOB_NAMES)}",
        )
    if job_name == "expiry_reminders":
        return await run_expiry_reminders_job(db, allow_duplicate=allow_duplicate)
    if job_name == "daily_meal_prep_summaries":
        return await run_daily_meal_prep_summaries_job(db, allow_duplicate=allow_duplicate)
    if job_name == "qr_session_cleanup":
        return await run_qr_session_cleanup_job(db, allow_duplicate=allow_duplicate)
    if job_name == "scheduled_notifications":
        return await run_scheduled_notifications_job(db, allow_duplicate=allow_duplicate)
    if job_name == "monthly_report_generation":
        return await run_monthly_report_generation_job(
            db, target_month=target_month, allow_duplicate=allow_duplicate
        )
    return await run_payment_reconciliation_job(db, allow_duplicate=allow_duplicate)


async def list_job_runs(
    db: AsyncSession,
    *,
    job_name: Optional[str] = None,
    limit: int = 30,
) -> List[BackgroundJobRunResponse]:
    await set_rls_bypass(db, True)
    filters = []
    if job_name:
        filters.append(BackgroundJobRun.job_name == job_name)
    rows = (
        await db.execute(
            select(BackgroundJobRun)
            .where(*filters)
            .order_by(BackgroundJobRun.created_at.desc())
            .limit(limit)
        )
    ).scalars().all()
    return [serialize_job_run(r) for r in rows]
