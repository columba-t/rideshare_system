import logging

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import BookingCreate, BookingRead
from app.services import booking_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/bookings", tags=["bookings"])


@router.post("", response_model=BookingRead, status_code=201)
def create_booking(data: BookingCreate, db: Session = Depends(get_db)):
    return booking_service.create_booking(db, data)


@router.get("", response_model=list[BookingRead])
def list_bookings(
    trip_id: int | None = None,
    user_id: int | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    return booking_service.list_bookings(db, trip_id, user_id, limit, offset)


@router.get("/{booking_id}", response_model=BookingRead)
def get_booking(booking_id: int, db: Session = Depends(get_db)):
    return booking_service.get_booking(db, booking_id)


@router.post("/{booking_id}/cancel", response_model=BookingRead)
def cancel_booking(booking_id: int, db: Session = Depends(get_db)):
    return booking_service.cancel_booking(db, booking_id)


@router.delete("/{booking_id}", response_model=BookingRead)
def delete_booking(booking_id: int, db: Session = Depends(get_db)):
    """DELETE означает отмену бронирования (места возвращаются в поездку)."""
    return booking_service.cancel_booking(db, booking_id)
