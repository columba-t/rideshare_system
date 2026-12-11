-- Аналитические SQL-запросы к ClickHouse (дублируют эндпоинты /analytics)

-- 1. Количество событий по типам за последние 7 дней
SELECT event_type, count() AS cnt
FROM analytics.events
WHERE ts >= now() - INTERVAL 7 DAY
GROUP BY event_type
ORDER BY cnt DESC;

-- 2. Топ-5 маршрутов по количеству подтверждённых бронирований
SELECT from_city, to_city,
       sum(bookings_cnt) AS bookings,
       sum(trips_cnt) AS trips,
       round(avg(avg_price), 2) AS avg_price
FROM analytics.agg_daily
GROUP BY from_city, to_city
ORDER BY bookings DESC
LIMIT 5;

-- 3. Динамика поездок и бронирований по дням + средняя цена
SELECT day,
       sum(trips_cnt) AS trips,
       sum(bookings_cnt) AS bookings,
       round(avg(avg_price), 2) AS avg_price
FROM analytics.agg_daily
GROUP BY day
ORDER BY day;
