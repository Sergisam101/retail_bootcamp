FROM apache/airflow:2.11.0-python3.11

USER root
# Isolated virtualenvs so dbt and the ML stack never fight Airflow's pinned dependencies.
COPY requirements-ml.txt requirements-agent.txt /tmp/
RUN python -m venv /opt/dbt_venv \
 && /opt/dbt_venv/bin/pip install --no-cache-dir "dbt-core~=1.12.8" "dbt-bigquery~=1.12.5" \
 && python -m venv /opt/ml_venv \
 && /opt/ml_venv/bin/pip install --no-cache-dir -r /tmp/requirements-ml.txt \
 && python -m venv /opt/agent_venv \
 && /opt/agent_venv/bin/pip install --no-cache-dir -r /tmp/requirements-agent.txt \
 && chown -R airflow: /opt/dbt_venv /opt/ml_venv /opt/agent_venv
USER airflow

RUN pip install --no-cache-dir \
    "apache-airflow==2.11.0" "astronomer-cosmos~=1.16" \
    --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-2.11.0/constraints-3.11.txt"
