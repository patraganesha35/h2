from datetime import datetime
from typing import List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.core.security import normalize_email, normalize_phone, validate_password_strength
from app.models.hotel import HotelRole, HotelStatus
from app.schemas.common import PlatformRole


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=255)
    email: EmailStr
    phone_number: str = Field(..., min_length=10, max_length=32)
    password: str = Field(..., min_length=8, max_length=128)
    password_confirmation: str = Field(..., min_length=8, max_length=128)
    account_type: Literal["STUDENT", "HOTEL_OWNER"] = "STUDENT"
    accept_terms: bool = True

    @field_validator("accept_terms")
    @classmethod
    def must_accept_terms(cls, v: bool) -> bool:
        if not v:
            raise ValueError("You must accept the Terms and Conditions")
        return v

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, v: str) -> str:
        cleaned = " ".join(v.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters")
        return cleaned

    @field_validator("email")
    @classmethod
    def clean_email(cls, v: EmailStr) -> str:
        return normalize_email(str(v))

    @field_validator("phone_number")
    @classmethod
    def clean_phone(cls, v: str) -> str:
        return normalize_phone(v)

    @field_validator("password")
    @classmethod
    def check_password_strength(cls, v: str) -> str:
        return validate_password_strength(v)

    @model_validator(mode="after")
    def passwords_match(self) -> "RegisterRequest":
        if self.password != self.password_confirmation:
            raise ValueError("Password and password confirmation do not match")
        return self


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def clean_email(cls, v: EmailStr) -> str:
        return normalize_email(str(v))


class MembershipSummary(BaseModel):
    id: UUID
    hotel_id: UUID
    hotel_name: str
    hotel_slug: str
    hotel_status: HotelStatus
    role: HotelRole
    is_active: bool


class UserProfileResponse(BaseModel):
    id: UUID
    full_name: Optional[str] = None
    email: str
    phone_number: Optional[str] = None
    account_type: Literal["STUDENT", "HOTEL_OWNER"] = "STUDENT"
    is_active: bool
    email_verified: bool = True
    is_superuser: bool
    platform_roles: List[PlatformRole]
    memberships: List[MembershipSummary]
    created_at: datetime


class RegistrationOtpInitResponse(BaseModel):
    status: str = "otp_sent"
    email_masked: str
    expires_in_seconds: int
    resend_cooldown_seconds: int
    otp_length: int
    message: str


class VerifyRegistrationOtpRequest(BaseModel):
    email: EmailStr
    otp: str = Field(..., pattern=r"^\d{6}$")

    @field_validator("email")
    @classmethod
    def clean_email(cls, v: EmailStr) -> str:
        return normalize_email(str(v))


class ResendRegistrationOtpRequest(BaseModel):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def clean_email(cls, v: EmailStr) -> str:
        return normalize_email(str(v))


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    csrf_token: str
    user: UserProfileResponse


class SessionResponse(BaseModel):
    id: UUID
    user_agent: Optional[str] = None
    ip_address: Optional[str] = None
    created_at: datetime
    last_used_at: Optional[datetime] = None
    expires_at: datetime
    is_current: bool = False


class PasswordResetRequestSchema(BaseModel):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def clean_email(cls, v: EmailStr) -> str:
        return normalize_email(str(v))


class PasswordResetOtpInitResponse(BaseModel):
    status: str = "otp_sent"
    email_masked: str
    expires_in_seconds: int
    resend_cooldown_seconds: int
    otp_length: int
    message: str


class PasswordResetConfirmSchema(BaseModel):
    email: EmailStr
    otp: str = Field(..., pattern=r"^\d{6}$")
    new_password: str = Field(..., min_length=8, max_length=128)
    new_password_confirmation: str = Field(..., min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def clean_email(cls, v: EmailStr) -> str:
        return normalize_email(str(v))

    @field_validator("new_password")
    @classmethod
    def check_password_strength(cls, v: str) -> str:
        return validate_password_strength(v)

    @model_validator(mode="after")
    def passwords_match(self) -> "PasswordResetConfirmSchema":
        if self.new_password != self.new_password_confirmation:
            raise ValueError("New password and confirmation do not match")
        return self


class MessageResponse(BaseModel):
    status: str = "success"
    message: str
