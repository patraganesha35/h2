from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings


def setup_cors(app: FastAPI) -> None:
    """Configure explicit CORS origins safely when credentials are enabled."""
    raw_origins = (
        settings.CORS_ORIGINS
        if isinstance(settings.CORS_ORIGINS, list)
        else [str(settings.CORS_ORIGINS)]
    )
    # Never combine Access-Control-Allow-Origin: * with allow_credentials=True
    origins = [
        str(origin).strip().rstrip("/")
        for origin in raw_origins
        if str(origin).strip() and str(origin).strip() != "*"
    ]
    if not origins:
        origins = [settings.FRONTEND_PUBLIC_URL.strip().rstrip("/")]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-CSRF-Token",
            "X-Request-ID",
            "X-Razorpay-Signature",
        ],
        expose_headers=["X-Request-ID", "Content-Disposition"],
    )
