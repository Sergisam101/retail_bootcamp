"""Mayora daily pipeline: ingest -> dbt (models + tests) -> forecast -> dbt forecast marts.

Each run simulates ONE business day (the next one missing in BigQuery), so the
schedule is independent from the real calendar. Trigger it manually with
{"days": 7} to catch up several days at once.
"""
from datetime import datetime, timedelta
from pathlib import Path

from airflow.decorators import dag
from airflow.models.param import Param
from airflow.operators.bash import BashOperator
from cosmos import DbtTaskGroup, ExecutionConfig, ProfileConfig, ProjectConfig, RenderConfig
from cosmos.constants import LoadMode, TestBehavior

PROJECT = Path("/opt/project")
DBT_DIR = PROJECT / "dbt"
ML_PYTHON = "/opt/ml_venv/bin/python"

FORECAST_MODELS = ["stg_predictions", "mart_forecast_vs_actual", "mart_forecast_latest"]

project_config = ProjectConfig(dbt_project_path=DBT_DIR)

profile_config = ProfileConfig(
    profile_name="retail_mayora",
    target_name="airflow",
    profiles_yml_filepath=DBT_DIR / "profiles.yml",
)
execution_config = ExecutionConfig(dbt_executable_path="/opt/dbt_venv/bin/dbt")


@dag(
    dag_id="retail_daily_pipeline",
    start_date=datetime(2026, 1, 1),
    schedule="@daily",
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 1, "retry_delay": timedelta(minutes=2)},
    params={"days": Param(1, type="integer", minimum=1, maximum=60, description="Business days to simulate")},
    tags=["mayora", "dbt", "forecast"],
    doc_md=__doc__,
)
def retail_daily_pipeline():
    ingest = BashOperator(
        task_id="generate_and_load_day",
        bash_command=f"cd {PROJECT} && {ML_PYTHON} -m pipelines.generate_day --days {{{{ params.days }}}}",
    )

    dbt_core = DbtTaskGroup(
        group_id="dbt_core",
        project_config=project_config,
        profile_config=profile_config,
        execution_config=execution_config,
        render_config=RenderConfig(
            load_method=LoadMode.DBT_LS,
            exclude=FORECAST_MODELS,
            test_behavior=TestBehavior.AFTER_EACH,  # a failing test stops everything downstream
        ),
    )

    forecast = BashOperator(
        task_id="forecast_90_days",
        bash_command=f"cd {PROJECT} && {ML_PYTHON} -m pipelines.forecast",
    )

    dbt_forecast = DbtTaskGroup(
        group_id="dbt_forecast",
        project_config=project_config,
        profile_config=profile_config,
        execution_config=execution_config,
        render_config=RenderConfig(
            load_method=LoadMode.DBT_LS,
            select=FORECAST_MODELS,
            test_behavior=TestBehavior.AFTER_EACH,
        ),
    )

    ingest >> dbt_core >> forecast >> dbt_forecast


retail_daily_pipeline()
