"""Airflow DAG: ежедневный ETL PostgreSQL -> ClickHouse."""

from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.python import PythonOperator

from etl_pipeline import extract, load, transform

default_args = {
    "owner": "rideshare",
    "retries": 1,
    "retry_delay": timedelta(minutes=5),
}

with DAG(
    dag_id="rideshare_daily_etl",
    default_args=default_args,
    schedule_interval="@daily",
    start_date=datetime(2025, 12, 1),
    catchup=False,
    tags=["rideshare", "etl"],
) as dag:
    extract_task = PythonOperator(task_id="extract", python_callable=extract)
    transform_task = PythonOperator(task_id="transform", python_callable=transform)
    load_task = PythonOperator(task_id="load", python_callable=load)

    extract_task >> transform_task >> load_task
