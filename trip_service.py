import logging

from sqlalchemy.orm import Session

from app.exceptions import BusinessRuleError, ConflictError, NotFoundError
from app.kafka_producer import publish_event
from app.models import STATUS_ACTIVE, STATUS_CANCELLED, STATUS_COMPLETED, STATUS_FULL, Trip, User
from app.schemas import TripCreate, TripStatusUpdate, TripUpdate

logger = logging.getLogger(__name__)

# Допустимые переходы статусов поездки
ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    STATUS_ACTIVE: {STATUS_COMPLETED, STATUS_CANCELLED},
    STATUS_FULL: {STATUS_COMPLETED, STATUS_CANCELLED},
    STATUS_COMPLETED: set(),
    STATUS_CANCELLED: set(),
}


def _validate_transition(old: str, new: str) -> None:
    if new not in ALLOWED_TRANSITIONS:
        raise BusinessRuleError(f"unknown trip status: {new}")
    if new not in ALLOWED_TRANSITIONS.get(old, set()):
        raise ConflictError(f"transition {old} -> {new} is not allowed")


def create_trip(db: Session, data: TripCreate) -> Trip:
    driver = db.get(User, data.driver_id)
    if driver is None:
        raise NotFoundError("driver (user) not found")
    trip = Trip(
        driver_id=data.driver_id,
        from_city=data.from_city,
        to_city=data.to_city,
        departure_time=data.departure_time,
        seats_total=data.seats_total,
        seats_free=data.seats_total,
        price=data.price,
        status=STATUS_ACTIVE,
    )
    db.add(trip)
    db.commit()
    db.refresh(trip)
    publish_event(
        "trip_created",
        "trip",
        trip.id,
        user_id=trip.driver_id,
        payload={"from_city": trip.from_city, "to_city": trip.to_city, "seats_total": trip.seats_total},
    )
    logger.info("Trip created: id=%s %s -> %s", trip.id, trip.from_city, trip.to_city)
    return trip


def get_trip(db: Session, trip_id: int) -> Trip:
    trip = db.get(Trip, trip_id)
    if trip is None:
        raise NotFoundError("trip not found")
    return trip


def list_trips(
    db: Session,
    from_city: str | None,
    to_city: str | None,
    status: str | None,
    limit: int,
    offset: int,
) -> list[Trip]:
    query = db.query(Trip).order_by(Trip.departure_time)
    if from_city:
        query = query.filter(Trip.from_city == from_city)
    if to_city:
        query = query.filter(Trip.to_city == to_city)
    if status:
        query = query.filter(Trip.status == status)
    return query.limit(limit).offset(offset).all()


def update_trip(db: Session, trip_id: int, data: TripUpdate) -> Trip:
    trip = get_trip(db, trip_id)
    for field in ("from_city", "to_city", "departure_time", "seats_total", "price"):
        value = getattr(data, field)
        if value is not None:
            setattr(trip, field, value)
    db.commit()
    db.refresh(trip)
    publish_event("trip_updated", "trip", trip.id, user_id=trip.driver_id, payload={})
    logger.info("Trip updated: id=%s", trip.id)
    return trip


def change_status(db: Session, trip_id: int, data: TripStatusUpdate) -> Trip:
    trip = get_trip(db, trip_id)
    _validate_transition(trip.status, data.status.value)
    trip.status = data.status.value
    db.commit()
    db.refresh(trip)
    publish_event(
        "trip_status_changed",
        "trip",
        trip.id,
        user_id=trip.driver_id,
        payload={"old_status": trip.status, "new_status": data.status.value},
    )
    logger.info("Trip status changed: id=%s -> %s", trip.id, trip.status)
    return trip


def delete_trip(db: Session, trip_id: int) -> None:
    trip = get_trip(db, trip_id)
    db.delete(trip)
    db.commit()
    publish_event("trip_deleted", "trip", trip_id, payload={})
    logger.info("Trip deleted: id=%s", trip_id)
