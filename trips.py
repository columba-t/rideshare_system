import logging

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import TripCreate, TripRead, TripStatusUpdate, TripUpdate
from app.services import trip_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/trips", tags=["trips"])


@router.post("", response_model=TripRead, status_code=201)
def create_trip(data: TripCreate, db: Session = Depends(get_db)):
    return trip_service.create_trip(db, data)


@router.get("", response_model=list[TripRead])
def list_trips(
    from_city: str | None = None,
    to_city: str | None = None,
    status: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    return trip_service.list_trips(db, from_city, to_city, status, limit, offset)


@router.get("/{trip_id}", response_model=TripRead)
def get_trip(trip_id: int, db: Session = Depends(get_db)):
    return trip_service.get_trip(db, trip_id)


@router.patch("/{trip_id}", response_model=TripRead)
def update_trip(trip_id: int, data: TripUpdate, db: Session = Depends(get_db)):
    return trip_service.update_trip(db, trip_id, data)


@router.post("/{trip_id}/status", response_model=TripRead)
def change_status(trip_id: int, data: TripStatusUpdate, db: Session = Depends(get_db)):
    return trip_service.change_status(db, trip_id, data)


@router.delete("/{trip_id}", status_code=204)
def delete_trip(trip_id: int, db: Session = Depends(get_db)):
    trip_service.delete_trip(db, trip_id)
