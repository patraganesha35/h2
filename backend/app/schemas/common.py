from enum import Enum
import math
from typing import Any, Generic, List, Optional, TypeVar
from pydantic import BaseModel

DataT = TypeVar("DataT")


class PlatformRole(str, Enum):
    """Platform-level roles."""
    SUPER_ADMIN = "SUPER_ADMIN"


class AppRole(str, Enum):
    """
    MealPass Application Roles:
    - STUDENT: Subscribes to meal plans, scans hotel QR codes for meals.
    - HOTEL_STAFF: Assists with daily hotel dining operations.
    - HOTEL_MANAGER: Manages hotel operations, menus, and staff.
    - HOTEL_OWNER: Full ownership of a partner hotel and its memberships.
    - SUPER_ADMIN: Global platform management and system operations.
    """
    STUDENT = "STUDENT"
    HOTEL_STAFF = "HOTEL_STAFF"
    HOTEL_MANAGER = "HOTEL_MANAGER"
    HOTEL_OWNER = "HOTEL_OWNER"
    SUPER_ADMIN = "SUPER_ADMIN"


class ResponseEnvelope(BaseModel, Generic[DataT]):
    status: str = "success"
    message: Optional[str] = None
    data: Optional[DataT] = None


class ErrorEnvelope(BaseModel):
    status: str = "error"
    message: str
    detail: Optional[Any] = None
    path: Optional[str] = None


class PaginatedResponse(BaseModel, Generic[DataT]):
    items: List[DataT]
    total: int
    page: int
    page_size: int
    pages: int

    @classmethod
    def create(cls, items: List[DataT], total: int, page: int, page_size: int) -> "PaginatedResponse[DataT]":
        pages = max(1, math.ceil(total / page_size)) if page_size > 0 else 1
        return cls(items=items, total=total, page=page, page_size=page_size, pages=pages)
