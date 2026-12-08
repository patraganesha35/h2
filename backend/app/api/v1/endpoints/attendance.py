from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limit import enforce_scan_rate_limit
from app.models.user import User
from app.schemas.common import PaginatedResponse
from app.schemas.attendance import (
    CheckInConfirmationResponse,
    CheckInRequest,
    QrScanRequest,
    QrScanResolutionResponse,
    StudentAttendanceHistoryItem,
)
from app.services import attendance_service

router = APIRouter()


@router.get(
    "/history",
    response_model=PaginatedResponse[StudentAttendanceHistoryItem],
    summary="List authenticated student's meal check-in attendance history with food served",
)
async def get_my_attendance_history(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[StudentAttendanceHistoryItem]:
    return await attendance_service.list_student_attendance_history(
        db,
        student_user=current_user,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/scan",
    response_model=QrScanResolutionResponse,
    summary="Resolve a hotel's permanent QR code and return eligible student subscriptions & meal services",
)
async def scan_permanent_hotel_qr(
    payload: QrScanRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> QrScanResolutionResponse:
    enforce_scan_rate_limit(
        request,
        scope="qr_scan",
        user_id=str(current_user.id),
        limit=settings.SCAN_RATE_LIMIT_PER_MINUTE,
    )
    return await attendance_service.resolve_permanent_qr_for_student(
        db,
        student_user=current_user,
        qr_input=payload.qr_input,
    )


@router.post(
    "/check-in",
    response_model=CheckInConfirmationResponse,
    summary="Verify permanent QR, hotel window & eligibility, and atomically record attendance + deduct 1 credit",
)
async def check_in_with_permanent_qr(
    payload: CheckInRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CheckInConfirmationResponse:
    enforce_scan_rate_limit(
        request,
        scope="qr_checkin",
        user_id=str(current_user.id),
        limit=settings.SCAN_RATE_LIMIT_PER_MINUTE,
    )
    return await attendance_service.check_in_with_permanent_qr(
        db,
        student_user=current_user,
        payload=payload,
    )
