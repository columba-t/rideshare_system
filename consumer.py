"""Kafka Consumer: читает бизнес-события и складывает их в ClickHouse.

Некорректные сообщения пропускаются с логированием (не роняют консьюмер),
ошибка записи в ClickHouse приводит к ретраям и повторной обработке сообщения.
"""

import json
import logging
import signal
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))

from clickhouse_driver import Client
from kafka import KafkaConsumer

from app.config import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger("consumer")

INSERT_SQL = (
    "INSERT INTO events (ts, event_type, entity_type, entity_id, user_id, payload) VALUES"
)


def transform(raw: bytes):
    """Парсит и валидирует сырое сообщение. Возвращает кортеж для ClickHouse или None."""
    try:
        event = json.loads(raw.decode("utf-8"))
        event_type = str(event["event_type"])
        entity_type = str(event["entity_type"])
        entity_id = int(event["entity_id"])
        user_id = int(event.get("user_id") or 0)
        ts = datetime.fromisoformat(str(event["ts"]))
        if ts.tzinfo is not None:
            ts = ts.astimezone(timezone.utc).replace(tzinfo=None)
        payload = json.dumps(event.get("payload", {}), ensure_ascii=False)
        return ts, event_type, entity_type, entity_id, user_id, payload
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        logger.warning("Malformed message skipped: %s | raw=%r", exc, raw[:200])
        return None


def run() -> None:
    stop = {"flag": False}

    def handle(signum, frame):
        stop["flag"] = True

    signal.signal(signal.SIGTERM, handle)
    signal.signal(signal.SIGINT, handle)

    ch = Client(host=settings.clickhouse_host, port=settings.clickhouse_port, database=settings.clickhouse_db)
    consumer = KafkaConsumer(
        settings.kafka_topic,
        bootstrap_servers=settings.kafka_bootstrap_servers.split(","),
        group_id=settings.kafka_group_id,
        auto_offset_reset="earliest",
        enable_auto_commit=False,
    )
    logger.info("Consumer started: topic=%s group=%s", settings.kafka_topic, settings.kafka_group_id)

    processed = 0
    skipped = 0
    try:
        for msg in consumer:
            if stop["flag"]:
                break
            row = transform(msg.value)
            if row is None:
                skipped += 1
                consumer.commit()
                continue
            for attempt in range(3):
                try:
                    ch.execute(INSERT_SQL, [row])
                    consumer.commit()
                    processed += 1
                    break
                except Exception:
                    logger.exception("ClickHouse insert failed (attempt %s)", attempt + 1)
                    time.sleep(2 ** attempt)
            else:
                logger.error("Message dropped after retries: offset=%s", msg.offset)
    finally:
        consumer.close()
        logger.info("Consumer stopped. processed=%s skipped=%s", processed, skipped)


if __name__ == "__main__":
    run()
