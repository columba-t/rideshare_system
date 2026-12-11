import logging

from fastapi import APIRouter, HTTPException, Query
from clickhouse_driver import Client

from app.config import settings

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/analytics", tags=["analytics"])


def _client() -> Client:
    return Client(host=settings.clickhouse_host, port=settings.clickhouse_port, database=settings.clickhouse_db)


@router.get("/events-by-type")
def events_by_type(days: int = Query(7, ge=1, le=365)):
    """Количество бизнес-событий по типам за последние N дней (ClickHouse)."""
    try:
        rows = _client().execute(
            "SELECT event_type, count() AS cnt "
            "FROM analytics.events "
            f"WHERE ts >= now() - INTERVAL {days} DAY "
            "GROUP BY event_type ORDER BY cnt DESC"
        )
    except Exception as exc:
        logger.exception("ClickHouse query failed")
        raise HTTPException(status_code=503, detail=f"ClickHouse unavailable: {exc}")
    return {"days": days, "data": [{"event_type": r[0], "count": r[1]} for r in rows]}


@router.get("/top-routes")
def top_routes(limit: int = Query(5, ge=1, le=20)):
    """Топ маршрутов по количеству бронирований (витрина agg_daily)."""
    try:
        rows = _client().execute(
            "SELECT from_city, to_city, sum(bookings_cnt) AS bookings, sum(trips_cnt) AS trips, "
            "round(avg(avg_price), 2) AS avg_price "
            "FROM analytics.agg_daily GROUP BY from_city, to_city "
            f"ORDER BY bookings DESC LIMIT {limit}"
        )
    except Exception as exc:
        logger.exception("ClickHouse query failed")
        raise HTTPException(status_code=503, detail=f"ClickHouse unavailable: {exc}")
    return {
        "data": [
            {"from_city": r[0], "to_city": r[1], "bookings": r[2], "trips": r[3], "avg_price": r[4]}
            for r in rows
        ]
    }


@router.get("/daily-stats")
def daily_stats(days: int = Query(30, ge=1, le=365)):
    """Динамика поездок и бронирований по дням (витрина agg_daily)."""
    try:
        rows = _client().execute(
            "SELECT day, sum(trips_cnt) AS trips, sum(bookings_cnt) AS bookings, round(avg(avg_price), 2) AS avg_price "
            f"FROM analytics.agg_daily WHERE day >= today() - {days} "
            "GROUP BY day ORDER BY day"
        )
    except Exception as exc:
        logger.exception("ClickHouse query failed")
        raise HTTPException(status_code=503, detail=f"ClickHouse unavailable: {exc}")
    return {"data": [{"day": str(r[0]), "trips": r[1], "bookings": r[2], "avg_price": r[3]} for r in rows]}
