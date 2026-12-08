from fastapi import APIRouter
from app.api.v1.endpoints import (
    admin,
    attendance,
    auth,
    credits,
    discovery,
    health,
    hotels,
    menus_plans,
    notifications,
    subscriptions,
)

api_router = APIRouter()
api_router.include_router(health.router, tags=["Health"])
api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
api_router.include_router(notifications.router, prefix="/notifications", tags=["Notifications & Push"])
api_router.include_router(discovery.router, prefix="/discover", tags=["Student Discovery"])
api_router.include_router(subscriptions.router, prefix="/subscriptions", tags=["Subscriptions & Payments"])
api_router.include_router(credits.router, prefix="/credits", tags=["Meal Credits & Cancellations"])
api_router.include_router(attendance.router, prefix="/attendance", tags=["Permanent QR & Attendance"])
api_router.include_router(menus_plans.router, prefix="/hotels", tags=["Food Items, Menus & Plans"])
api_router.include_router(hotels.router, prefix="/hotels", tags=["Hotels & Memberships"])
api_router.include_router(admin.router, prefix="/admin", tags=["Platform Administration"])
