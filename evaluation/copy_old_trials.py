"""Copy old trials into the shared MLflow file, runs/mlflow.db.

Older tests each saved to their own file (runs/compare/mlflow.db, runs/answers/mlflow.db...).
The old files are only read, never changed. Running this twice does not copy a trial twice.

    python -m evaluation.copy_old_trials                     # every folder inside runs/
    python -m evaluation.copy_old_trials "D:/other/runs"     # a runs folder somewhere else
"""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory

from tracking.mlflow_log import RUNS_DIR, open_experiment, tracking_uri

OLD_ID = "copied_from"  # tag on each copy: the id of the old trial
PARENT_ID = "mlflow.parentRunId"


def snapshot(source: Path, target: Path) -> None:
    """Copy an MLflow file without changing it, even if a test is writing to it."""
    old = sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)
    new = sqlite3.connect(target)
    try:
        old.backup(new)
    finally:
        new.close()
        old.close()


def all_runs(client, experiment_id: str) -> list:
    runs, token = [], None
    while True:
        page = client.search_runs([experiment_id], order_by=["attributes.start_time ASC"], page_token=token)
        runs += page
        token = page.token
        if not token:
            return runs


def copy_run(old, new, run, experiment_id: str, folder: Path, new_ids: dict[str, str]) -> None:
    """Copy one trial: settings, scores, tags, times and result files."""
    from mlflow.entities import Param

    tags = dict(run.data.tags)
    if PARENT_ID in tags:
        tags[PARENT_ID] = new_ids.get(tags[PARENT_ID], tags[PARENT_ID])
    tags["old_folder"] = folder.name
    copy_id = new.create_run(experiment_id, start_time=run.info.start_time, tags=tags,
                             run_name=run.info.run_name).info.run_id
    try:
        new.log_batch(copy_id, params=[Param(k, v) for k, v in run.data.params.items()])
        for name in run.data.metrics:
            history = old.get_metric_history(run.info.run_id, name)
            for start in range(0, len(history), 1000):  # MLflow takes at most 1000 at a time
                new.log_batch(copy_id, metrics=history[start:start + 1000])
        files = folder / "artifacts" / run.info.run_id / "artifacts"
        if files.is_dir():
            new.log_artifacts(copy_id, str(files))
        new.set_terminated(copy_id, run.info.status, run.info.end_time)
        new.set_tag(copy_id, OLD_ID, run.info.run_id)  # last, so it means "fully copied"
    except BaseException:
        new.delete_run(copy_id)
        raise
    new_ids[run.info.run_id] = copy_id


def copy_folder(folder: Path, runs_dir: Path = RUNS_DIR) -> dict[str, int]:
    """Copy every finished trial of one old folder. Returns how many were copied or skipped."""
    from mlflow import MlflowClient

    counts = {"copied": 0, "already there": 0, "still running": 0}
    with TemporaryDirectory(ignore_cleanup_errors=True) as temp:  # Windows can keep the file open
        snapshot(folder / "mlflow.db", Path(temp) / "mlflow.db")
        old = MlflowClient(tracking_uri(Path(temp)))
        for experiment in old.search_experiments():
            runs = all_runs(old, experiment.experiment_id)
            if not runs:
                continue
            experiment_id = open_experiment(experiment.name, runs_dir)
            new = MlflowClient(tracking_uri(runs_dir))
            new_ids = {r.data.tags[OLD_ID]: r.info.run_id
                       for r in all_runs(new, experiment_id) if OLD_ID in r.data.tags}
            # Parents first, so the smaller trials can point to the new parent.
            for run in sorted(runs, key=lambda r: PARENT_ID in r.data.tags):
                if run.info.run_id in new_ids:
                    counts["already there"] += 1
                elif run.info.status in ("RUNNING", "SCHEDULED"):
                    counts["still running"] += 1
                else:
                    copy_run(old, new, run, experiment_id, folder, new_ids)
                    counts["copied"] += 1
        old._tracking_client.store.engine.dispose()  # let go of the temporary file
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Copy old trials into runs/mlflow.db.")
    parser.add_argument("runs", nargs="?", type=Path, default=RUNS_DIR, help="Folder with the old trials.")
    args = parser.parse_args()
    folders = sorted(p.parent for p in args.runs.glob("*/mlflow.db"))
    if not folders:
        parser.exit(1, f"No old trials found in {args.runs}\n")
    for folder in folders:
        counts = copy_folder(folder)
        print(f"{folder.name}: " + ", ".join(f"{n} {what}" for what, n in counts.items() if n))
    print(f"Done. Everything is in {RUNS_DIR / 'mlflow.db'}")


if __name__ == "__main__":
    main()
