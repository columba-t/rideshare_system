# Rideshare — сервис поиска попутчиков

Учебный проект по ТЗ: REST API на FastAPI, PostgreSQL (основная БД), Kafka
(асинхронные события), ClickHouse (аналитика), ETL в Airflow, Docker Compose,
тесты и CI на GitHub Actions.

## Стек

| Компонент | Технология |
|---|---|
| API | Python 3.11, FastAPI, SQLAlchemy 2.0, Pydantic v2 |
| Основная БД | PostgreSQL 16 + Alembic (миграции) |
| События | Apache Kafka 3.7 (KRaft), kafka-python |
| Аналитика | ClickHouse 24.3, clickhouse-driver |
| ETL | Airflow 2.9 (DAG extract -> transform -> load) |
| Инфраструктура | Docker Compose, healthcheck |
| Тесты | pytest: unit + интеграционные |
| CI | GitHub Actions |

## Быстрый старт

```bash
cp .env.example .env
docker compose up -d --build
```

Поднимаются: PostgreSQL, Kafka, ClickHouse, API (порт 8000),
Kafka Consumer (Kafka -> ClickHouse) и Airflow (порт 8080).

После запуска:

- Swagger UI: http://localhost:8000/docs
- Health: http://localhost:8000/health
- Airflow UI: http://localhost:8080 (логин/пароль — в логах контейнера
  `docker compose logs airflow`, их печатает команда `standalone`)
- ClickHouse UI: http://localhost:8123/play

Один раз вручную запустить ETL-витрину можно так:

```bash
docker compose exec airflow airflow dags trigger rideshare_daily_etl
```

## Структура проекта

```
app/                  API-приложение
  main.py             FastAPI, обработчики ошибок, /health
  config.py           настройки из переменных окружения (pydantic-settings)
  models.py           SQLAlchemy-модели (users, trips, bookings)
  schemas.py          Pydantic-схемы и валидация входных данных
  routes/             HTTP-слой (users, trips, bookings, analytics)
  services/           бизнес-логика (не в обработчиках запросов)
  kafka_producer.py   публикация событий в Kafka
  exceptions.py       доменные ошибки -> HTTP-статусы
  database.py         engine, сессии
consumer/             Kafka Consumer -> ClickHouse
etl/                  Airflow DAG и ETL-пайплайн
migrations/           Alembic-миграции PostgreSQL
sql/                  init ClickHouse и аналитические запросы
tests/                unit- и интеграционные тесты
.github/workflows/    CI
```

## Модель данных

- **users** — водитель или пассажир (name, email уникальный).
- **trips** — поездка: водитель (FK users), города, время отправления,
  seats_total / seats_free, цена, статус (active/full/completed/cancelled).
- **bookings** — бронь: поездка (FK trips, ON DELETE CASCADE), пассажир
  (FK users), места, статус (confirmed/cancelled).

Ограничения целостности: FK, CHECK (seats_total > 0, seats_free >= 0,
price > 0, seats > 0), уникальный email. Логика бронирования проверяется
в сервисе: нельзя забронировать завершённую поездку, нельзя взять больше
свободных мест, повторная активная бронь того же пассажира запрещена.

### Индексы

- `idx_trips_route_departure (from_city, to_city, departure_time)` — главный
  поисковый сценарий «выбрать свободные поездки по маршруту на дату»:
  без индекса это seq scan по всей таблице trips.
- `idx_bookings_trip`, `idx_bookings_passenger` — быстрые выборки «все брони
  поездки» и «все брони пассажира».
- `ix_users_email` — уникальный индекс, ускоряет проверку дубликата при регистрации.

## REST API (Swagger: /docs)

| Метод | Путь | Назначение |
|---|---|---|
| POST | /users | регистрация (201, 409 если email занят) |
| GET | /users, /users/{id} | список / получение |
| PATCH, DELETE | /users/{id} | изменение / удаление |
| POST | /trips | создать поездку (404, если водителя нет) |
| GET | /trips?from_city=&to_city=&status= | поиск поездок по маршруту |
| GET, PATCH, DELETE | /trips/{id} | CRUD поездки |
| POST | /trips/{id}/status | смена статуса с проверкой переходов |
| POST | /bookings | бронь (409 при нехватке мест / повторе) |
| GET | /bookings?trip_id=&user_id= | список броней |
| POST | /bookings/{id}/cancel, DELETE /bookings/{id} | отмена брони (места возвращаются) |
| GET | /analytics/events-by-type, /top-routes, /daily-stats | аналитика из ClickHouse |

Ошибки: 400 — бизнес-правило, 404 — не найдено, 409 — конфликт,
422 — невалидные данные (Pydantic), 503 — ClickHouse недоступен.

## События Kafka

Topic `rideshare-events`. Producer публикует события при значимых операциях:
`user_created/updated/deleted`, `trip_created/updated/deleted/status_changed`,
`booking_created/cancelled`. Формат — JSON:

```json
{
  "event_type": "booking_created",
  "entity_type": "booking",
  "entity_id": 1,
  "user_id": 3,
  "ts": "2026-12-11T08:00:00+00:00",
  "payload": {"trip_id": 1, "seats": 2, "seats_free": 1}
}
```

Consumer читает topic, валидирует и пишет события в ClickHouse
(`analytics.events`). Некорректные сообщения пропускаются с логом,
ошибка вставки — ретраи с экспоненциальной паузой, offset коммитится
только после успешной записи. Ошибка Kafka не ломает API-операции.

## ClickHouse и аналитика

- `analytics.events` — поток событий из Kafka (MergeTree, ORDER BY (event_type, ts)).
- `analytics.agg_daily` — витрина «поездки и брони по дням и маршрутам»,
  наполняется ETL из Airflow.

Запросы: `sql/analytics_queries.sql` (количество событий по типам,
топ маршрутов, динамика по дням). Эти же агрегаты отдаются эндпоинтами
`/analytics/*`. Перед загрузкой данные преобразуются: очистка городов,
приведение типов, округление цены.

## Тесты

```bash
pip install -r requirements.txt
pytest tests -v
```

- unit (`tests/test_unit.py`): валидация Pydantic-схем (прошедшее время,
  нулевые места, кривой email, одинаковые города), правила смены статусов,
  проверка возможности брони.
- интеграционные (`tests/test_integration.py`): реальные сценарии через API —
  полный цикл брони, переподписка мест (409), бронь на завершённую поездку (409),
  дубль брони (409), 404, удаление поездки, поиск по маршруту.
  Kafka и ClickHouse в тестах отключены переменными окружения.

## CI/CD

`.github/workflows/ci.yml`: checkout -> установка зависимостей -> подъём
PostgreSQL как service -> прогон тестов -> сборка Docker-образа.

## Локальный запуск без Docker

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # поправьте DATABASE_URL при необходимости
alembic upgrade head
uvicorn app.main:app --reload
```

## Что можно проверить вручную

```bash
# пользователь
curl -X POST localhost:8000/users -H "Content-Type: application/json"   -d '{"name": "Иван", "email": "ivan@example.com"}'

# поездка
curl -X POST localhost:8000/trips -H "Content-Type: application/json"   -d '{"driver_id": 1, "from_city": "Владивосток", "to_city": "Находка",
       "departure_time": "2026-12-20T10:00:00", "seats_total": 3, "price": 500}'

# бронь
curl -X POST localhost:8000/bookings -H "Content-Type: application/json"   -d '{"trip_id": 1, "passenger_id": 2, "seats": 2}'

# аналитика
curl localhost:8000/analytics/events-by-type
curl localhost:8000/analytics/top-routes
```
