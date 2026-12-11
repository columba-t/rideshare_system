"""ETL: PostgreSQL -> ClickHouse.

Extract: агрегированные данные о поездках и бронированиях из PostgreSQL.
Transform: очистка городов, нормализация типов, округление цены.
Load: запись в витрину analytics.agg_daily в ClickHouse.

Модуль самостоятельный: не импортирует код приложения, настраивается переменными
окружения (POSTGRES_HOST, CLICKHOUSE_HOST и т.д.), поэтому работает внутри Airflow.
"""

import logging
import os
from datetime import datetime

from clickhouse_driver import Client
from sqlalchemy import create_engine, text

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger("etl")

EXTRACT_SQL = text("""
    SELECT t.created_at::date AS day,
           trim(t.from_city) AS from_city,
           trim(t.to_city) AS to_city,
           count(*) AS trips_cnt,
           coalesce(bk.bookings_cnt, 0) AS bookings_cnt,
           coalesce(avg(t.price), 0) AS avg_price
    FROM trips t
    LEFT JOIN (
        SELECT b.trip_id, count(*) AS bookings_cnt
        FROM bookings b
        WHERE b.status = 'confirmed'
        GROUP BY b.trip_id
    ) bk ON bk.trip_id = t.id
    GROUP BY 1, 2, 3
""")


def _pg_url() -> str:
    host = os.getenv("POSTGRES_HOST", "localhost")
    port = os.getenv("POSTGRES_PORT", "5432")
    user = os.getenv("POSTGRES_USER", "rideshare")
    password = os.getenv("POSTGRES_PASSWORD", "rideshare")
    db = os.getenv("POSTGRES_DB", "rideshare")
    return f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{db}"


def extract() -> list[dict]:
    engine = create_engine(_pg_url())
    with engine.connect() as conn:
        rows = conn.execute(EXTRACT_SQL).mappings().all()
    result = []
    for r in rows:
        day = r["day"]
        result.append({
            "day": day if isinstance(day, str) else day.isoformat(),
            "from_city": r["from_city"],
            "to_city": r["to_city"],
            "trips_cnt": int(r["trips_cnt"]),
            "bookings_cnt": int(r["bookings_cnt"]),
            "avg_price": float(r["avg_price"]),
        })
    logger.info("Extracted %s aggregated rows from PostgreSQL", len(result))
    return result


def transform(rows: list[dict]) -> list[dict]:
    cleaned = []
    for r in rows:
        try:
            day = r["day"]
            if isinstance(day, str):
                day = datetime.strptime(day[:10], "%Y-%m-%d").date()
            from_city = (r.get("from_city") or "").strip()
            to_city = (r.get("to_city") or "").strip()
            if not from_city or not to_city:
                logger.warning("Row skipped: empty city: %s", r)
                continue
            cleaned.append({
                "day": day,
                "from_city": from_city,
                "to_city": to_city,
                "trips_cnt": max(int(r["trips_cnt"]), 0),
                "bookings_cnt": max(int(r["bookings_cnt"]), 0),
                "avg_price": round(float(r["avg_price"]), 2),
            })
        except (KeyError, ValueError, TypeError) as exc:
            logger.warning("Row skipped (transform error: %s): %s", exc, r)
    logger.info("Transformed %s -> %s rows", len(rows), len(cleaned))
    return cleaned


def load(rows: list[dict]) -> int:
    if not rows:
        logger.info("Nothing to load")
        return 0
    client = Client(
        host=os.getenv("CLICKHOUSE_HOST", "localhost"),
        port=int(os.getenv("CLICKHOUSE_PORT", "9000")),
    )
    client.execute(
        "INSERT INTO analytics.agg_daily "
        "(day, from_city, to_city, trips_cnt, bookings_cnt, avg_price) VALUES",
        rows,
    )
    logger.info("Loaded %s rows into ClickHouse", len(rows))
    return len(rows)


if __name__ == "__main__":
    load(transform(extract()))
