from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "rideshare-service"
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg2://rideshare:rideshare@localhost:5432/rideshare"

    kafka_enabled: bool = True
    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_topic: str = "rideshare-events"
    kafka_group_id: str = "rideshare-consumer"

    clickhouse_host: str = "localhost"
    clickhouse_port: int = 9000
    clickhouse_db: str = "analytics"


settings = Settings()
