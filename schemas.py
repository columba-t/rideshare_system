from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


def _normalize_to_utc(value: datetime) -> datetime:
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


class TripStatus(str, Enum):
    active = "active"
    full = "full"
    completed = "completed"
    cancelled = "cancelled"


class BookingStatus(str, Enum):
    confirmed = "confirmed"
    cancelled = "cancelled"


# ---------- Users ----------


class UserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr


class UserUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    email: Optional[EmailStr] = None


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    created_at: datetime


# ---------- Trips ----------


class TripCreate(BaseModel):
    driver_id: int
    from_city: str = Field(min_length=2, max_length=100)
    to_city: str = Field(min_length=2, max_length=100)
    departure_time: datetime
    seats_total: int = Field(gt=0, le=8)
    price: float = Field(gt=0)

    @field_validator("from_city", "to_city")
    @classmethod
    def strip_city(cls, v: str) -> str:
        return v.strip()

    @field_validator("departure_time")
    @classmethod
    def departure_must_be_future(cls, v: datetime) -> datetime:
        v = _normalize_to_utc(v)
        if v <= datetime.utcnow():
            raise ValueError("departure_time must be in the future")
        return v

    @model_validator(mode="after")
    def cities_must_differ(self):
        if self.from_city.lower() == self.to_city.lower():
            raise ValueError("from_city and to_city must differ")
        return self


class TripUpdate(BaseModel):
    from_city: Optional[str] = Field(default=None, min_length=2, max_length=100)
    to_city: Optional[str] = Field(default=None, min_length=2, max_length=100)
    departure_time: Optional[datetime] = None
    seats_total: Optional[int] = Field(default=None, gt=0, le=8)
    price: Optional[float] = Field(default=None, gt=0)

    @field_validator("departure_time")
    @classmethod
    def departure_must_be_future(cls, v: Optional[datetime]) -> Optional[datetime]:
        if v is None:
            return v
        v = _normalize_to_utc(v)
        if v <= datetime.utcnow():
            raise ValueError("departure_time must be in the future")
        return v


class TripStatusUpdate(BaseModel):
    status: TripStatus


class TripRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    driver_id: int
    from_city: str
    to_city: str
    departure_time: datetime
    seats_total: int
    seats_free: int
    price: float
    status: str
    created_at: datetime


# ---------- Bookings ----------


class BookingCreate(BaseModel):
    trip_id: int
    passenger_id: int
    seats: int = Field(ge=1, le=6)


class BookingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    trip_id: int
    passenger_id: int
    seats: int
    status: str
    created_at: datetime
