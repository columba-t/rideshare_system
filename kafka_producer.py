import json
import logging
from datetime import datetime, timezone

from app.config import settings

logger = logging.getLogger(__name__)

_producer = None


def get_producer():
    """Ленивая инициализация продюсера. Если Kafka недоступна — возвращает None."""
    global _producer
    if not settings.kafka_enabled:
        return None
    if _producer is None:
        try:
            from kafka import KafkaProducer

            _producer = KafkaProducer(
                bootstrap_servers=settings.kafka_bootstrap_servers.split(","),
                value_serializer=lambda v: json.dumps(v, default=str).encode("utf-8"),
                acks="all",
                retries=3,
            )
            logger.info("Kafka producer started, servers=%s", settings.kafka_bootstrap_servers)
        except Exception:
            logger.exception("Failed to init Kafka producer, events will be skipped")
    return _producer


def publish_event(event_type: str, entity_type: str, entity_id: int, payload: dict | None = None, user_id: int | None = None) -> None:
    """Публикует событие в JSON-формате. Ошибка публикации не ломает бизнес-операцию."""
    event = {
        "event_type": event_type,
        "entity_type": entity_type,
        "entity_id": int(entity_id),
        "user_id": int(user_id) if user_id is not None else None,
        "ts": datetime.now(timezone.utc).isoformat(),
        "payload": payload or {},
    }
    producer = get_producer()
    if producer is None:
        logger.debug("Kafka disabled or unavailable, event not sent: %s", event_type)
        return
    try:
        producer.send(settings.kafka_topic, event).get(timeout=5)
        logger.info("Event published: %s entity=%s id=%s", event_type, entity_type, entity_id)
    except Exception:
        logger.exception("Failed to publish event %s", event_type)
