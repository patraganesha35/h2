import argparse
import asyncio

from app.core.database import AsyncSessionLocal
from app.core.logging import get_logger
from app.services import job_service

logger = get_logger("mealpass.worker")


async def run_all_jobs_once() -> None:
    for job_name in (
        "scheduled_notifications",
        "expiry_reminders",
        "daily_meal_prep_summaries",
        "payment_reconciliation",
        "qr_session_cleanup",
        "monthly_report_generation",
    ):
        async with AsyncSessionLocal() as db:
            try:
                res = await job_service.trigger_named_job(
                    db, job_name=job_name, allow_duplicate=False
                )
                logger.info(f"Worker finished job={job_name} status={res.status} summary={res.result_summary}")
            except Exception as exc:
                logger.error(f"Worker error on job={job_name}: {exc}")


async def scheduler_loop(interval_seconds: int = 300) -> None:
    logger.info(f"MealPass background scheduler started (interval={interval_seconds}s)")
    while True:
        await run_all_jobs_once()
        await asyncio.sleep(interval_seconds)


def main() -> None:
    parser = argparse.ArgumentParser(description="MealPass Background Automation Worker")
    parser.add_argument("--once", action="store_true", help="Run all jobs once and exit")
    parser.add_argument("--interval", type=int, default=300, help="Polling interval in seconds")
    args = parser.parse_args()

    if args.once:
        asyncio.run(run_all_jobs_once())
    else:
        asyncio.run(scheduler_loop(args.interval))


if __name__ == "__main__":
    main()
