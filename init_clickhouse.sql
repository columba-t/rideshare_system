-- Аналитическая БД ClickHouse
CREATE DATABASE IF NOT EXISTS analytics;

-- Поток бизнес-событий из Kafka (пишет consumer)
CREATE TABLE IF NOT EXISTS analytics.events
(
    ts          DateTime,
    event_type  LowCardinality(String),
    entity_type LowCardinality(String),
    entity_id   UInt64,
    user_id     UInt64,
    payload     String
)
ENGINE = MergeTree()
ORDER BY (event_type, ts);

-- Витрина "поездки и брони по дням и маршрутам" (заполняет ETL из Airflow)
CREATE TABLE IF NOT EXISTS analytics.agg_daily
(
    day          Date,
    from_city    String,
    to_city      String,
    trips_cnt    UInt32,
    bookings_cnt UInt32,
    avg_price    Float32
)
ENGINE = MergeTree()
ORDER BY (day, from_city, to_city);
