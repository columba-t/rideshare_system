import logging

from sqlalchemy.orm import Session

from app.exceptions import ConflictError, DuplicateError, NotFoundError
from app.kafka_producer import publish_event
from app.models import BOOKING_CANCELLED, BOOKING_CONFIRMED, STATUS_ACTIVE, STATUS_FULL, Booking, Trip
from app.schemas import BookingCreate
from app.services import trip_service, user_service

logger = logging.getLogger(__name__)


def check_booking_possible(trip: Trip, seats: int) -> None:
    """Чистая функция проверки — покрыта unit-тестами."""
    if trip is None:
        raise NotFoundError("trip not found")
    if trip.status not in (STATUS_ACTIVE, STATUS_FULL):
        raise ConflictError(f"trip status is '{trip.status}', booking is not allowed")
    if seats > trip.seats_free:
        raise ConflictError(f"not enough free seats: requested {seats}, available {trip.seats_free}")


def create_booking(db: Session, data: BookingCreate) -> Booking:
    trip = trip_service.get_trip(db, data.trip_id)
    passenger = user_service.get_user(db, data.passenger_id)

    existing = (
        db.query(Booking)
        .filter(
            Booking.trip_id == data.trip_id,
            Booking.passenger_id == data.passenger_id,
            Booking.status == BOOKING_CONFIRMED,
        )
        .first()
    )
    if existing:
        raise DuplicateError("passenger already has an active booking on this trip")

    check_booking_possible(trip, data.seats)

    booking = Booking(
        trip_id=data.trip_id,
        passenger_id=data.passenger_id,
        seats=data.seats,
        status=BOOKING_CONFIRMED,
    )
    trip.seats_free -= data.seats
    if trip.seats_free == 0:
        trip.status = STATUS_FULL
    db.add(booking)
    db.commit()
    db.refresh(booking)
    publish_event(
        "booking_created",
        "booking",
        booking.id,
        user_id=passenger.id,
        payload={"trip_id": trip.id, "seats": booking.seats, "seats_free": trip.seats_free},
    )
    logger.info("Booking created: id=%s trip=%s seats=%s", booking.id, trip.id, booking.seats)
    return booking


def get_booking(db: Session, booking_id: int) -> Booking:
    booking = db.get(Booking, booking_id)
    if booking is None:
        raise NotFoundError("booking not found")
    return booking


def list_bookings(db: Session, trip_id: int | None, user_id: int | None, limit: int, offset: int) -> list[Booking]:
    query = db.query(Booking).order_by(Booking.id.desc())
    if trip_id is not None:
        query = query.filter(Booking.trip_id == trip_id)
    if user_id is not None:
        query = query.filter(Booking.passenger_id == user_id)
    return query.limit(limit).offset(offset).all()


def cancel_booking(db: Session, booking_id: int) -> Booking:
    booking = get_booking(db, booking_id)
    if booking.status == BOOKING_CANCELLED:
        raise ConflictError("booking is already cancelled")
    booking.status = BOOKING_CANCELLED
    trip = trip_service.get_trip(db, booking.trip_id)
    trip.seats_free += booking.seats
    if trip.status == STATUS_FULL:
        trip.status = STATUS_ACTIVE
    db.commit()
    db.refresh(booking)
    publish_event(
        "booking_cancelled",
        "booking",
        booking.id,
        user_id=booking.passenger_id,
        payload={"trip_id": trip.id, "seats_returned": booking.seats},
    )
    logger.info("Booking cancelled: id=%s trip=%s", booking.id, trip.id)
    return booking
