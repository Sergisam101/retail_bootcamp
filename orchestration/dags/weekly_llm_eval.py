"""Weekly quality check of the Ask the Data assistant.

Runs the 100-question evaluation set against the production configuration, loads the
per-question results into BigQuery (retail_eval.eval_results) and fails if accuracy
drops below the threshold, so a model or prompt regression shows up as a red DAG run.

mode="replay" skips the models and re-publishes eval/results/<config>.jsonl: it tests the
DAG and the BigQuery load without spending LLM quota.

API keys are read from the repo's .env (mounted at /opt/project/.env); the agent queries
BigQuery with its read-only account, the results are written with the pipeline account.
"""
from datetime import datetime, timedelta
from pathlib import Path

from airflow.decorators import dag
from airflow.models.param import Param
from airflow.operators.bash import BashOperator

PROJECT = Path("/opt/project")
AGENT_PYTHON = "/opt/agent_venv/bin/python"
OUT = "eval/results/weekly/{{ ds }}_{{ params.config }}.jsonl"


@dag(
    dag_id="weekly_llm_eval",
    start_date=datetime(2026, 1, 1),
    schedule="0 6 * * 1",  # Mondays 06:00
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 1, "retry_delay": timedelta(minutes=10)},
    params={
        "config": Param("v2_gemini", enum=["v2_gemini", "v2_qwen", "v2_gptoss"]),
        "mode": Param("run", enum=["run", "replay"], description="replay = reuse saved results, no LLM calls"),
        "min_accuracy": Param(0.80, type="number", minimum=0, maximum=1),
    },
    tags=["mayora", "llm", "eval"],
    doc_md=__doc__,
)
def weekly_llm_eval():
    run = BashOperator(
        task_id="run_eval_set",
        bash_command=(
            f"cd {PROJECT} && mkdir -p eval/results/weekly && rm -f {OUT} && "
            "{% if params.mode == 'replay' %}"
            f"cp eval/results/{{{{ params.config }}}}.jsonl {OUT} && echo 'replay: no LLM calls' "
            "{% else %}"
            f"{AGENT_PYTHON} -m eval.run_eval --config {{{{ params.config }}}} --judge --sleep 1 "
            f"--out {OUT} --run-id {{{{ ds }}}}"
            "{% endif %}"
        ),
        execution_timeout=timedelta(hours=1),
    )
    publish = BashOperator(
        task_id="publish_and_check",
        bash_command=(
            f"cd {PROJECT} && {AGENT_PYTHON} -m eval.publish --file {OUT} "
            f"--run-id {{{{ ds }}}}_{{{{ params.config }}}} --min-accuracy {{{{ params.min_accuracy }}}}"
        ),
        retries=0,
    )
    run >> publish


weekly_llm_eval()
