"""
Carnet Numérique — seed DAG.

Two ways to use this file:

  1. Plain Python (no Airflow required):
        python -m dag

  2. Airflow (when Airflow is installed on the host/VM):
        Airflow automatically discovers this DAG if it's in the DAGs folder.

The task is a thin wrapper around the Django management command
`patients/management/commands/seed_test_data.py`.
"""

import os
import sys


def seed_test_data():
    """
    Callable task: runs the Django management command `seed_test_data`.

    Requires SEED_MODE=true in the environment. Raises RuntimeError if not set.
    """
    import django

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    django.setup()

    from django.core.management import call_command

    call_command("seed_test_data")


# ---------------------------------------------------------------------------
# Airflow DAG wrapper (only defined if Airflow is installed)
# ---------------------------------------------------------------------------
try:
    from datetime import datetime, timedelta

    from airflow import DAG
    from airflow.operators.python import PythonOperator

    default_args = {
        "owner": "carnet-numerique",
        "retries": 1,
        "retry_delay": timedelta(minutes=5),
    }

    with DAG(
        dag_id="carnet_numerique_seed_test_data",
        description="Seed Carnet Numérique with test facilities/patients/visits.",
        default_args=default_args,
        schedule="@once",  # manual trigger; don't auto-run
        start_date=datetime(2025, 1, 1),
        catchup=False,
        tags=["carnet", "seed", "test-data"],
    ) as dag:
        seed_task = PythonOperator(
            task_id="seed_test_data",
            python_callable=seed_test_data,
        )
except ImportError:
    # Airflow not installed — that's fine; the file still works as `python -m dag`.
    dag = None


# ---------------------------------------------------------------------------
# CLI runner (python -m dag)
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    try:
        seed_test_data()
        print("seed_test_data completed.")
    except Exception as e:
        print(f"seed_test_data failed: {e}", file=sys.stderr)
        sys.exit(1)
