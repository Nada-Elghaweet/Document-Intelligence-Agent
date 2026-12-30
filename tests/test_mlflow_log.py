import sqlite3

import pytest

from qwen.llm import FakeLLM, LLMTimeoutError
from tracking import mlflow_log
from tracking.mlflow_log import LoggedLLM, wait_until_saved


def test_answer_still_comes_back_when_mlflow_fails(monkeypatch, tmp_path):
    tries = []

    def broken(name, runs_dir):
        tries.append(name)
        raise OSError("disk problem")

    monkeypatch.setattr(mlflow_log, "open_experiment", broken)
    llm = LoggedLLM(FakeLLM(["one", "two"]), "chat", "Q?", runs_dir=tmp_path)
    assert llm.generate("p").text == "one"
    assert llm.generate("p").text == "two"
    wait_until_saved()
    assert len(tries) == 1  # it does not try again on every call


def saved_calls(runs_dir):
    mlflow = pytest.importorskip("mlflow")
    experiment_id = mlflow_log.open_experiment(mlflow_log.APP_EXPERIMENT, runs_dir)
    return mlflow.MlflowClient().search_traces(locations=[experiment_id], order_by=["timestamp_ms ASC"])


def test_each_call_is_saved_without_the_prompt(tmp_path):
    pytest.importorskip("mlflow")
    llm = LoggedLLM(FakeLLM(["A task [p. 2].", LLMTimeoutError("slow")]), "chat", "What is a thread?",
                    runs_dir=tmp_path)
    llm.generate("SECRET PDF TEXT")
    with pytest.raises(LLMTimeoutError):
        llm.generate("SECRET PDF TEXT")
    wait_until_saved()

    good, failed = sorted(saved_calls(tmp_path), key=lambda t: t.data.spans[0].attributes["call_number"])
    span = good.data.spans[0]
    assert span.inputs == {"question": "What is a thread?"}
    assert span.outputs == {"answer": "A task [p. 2]."}
    assert good.info.token_usage["output_tokens"] == 4
    assert failed.info.state == "ERROR"
    assert failed.data.spans[0].outputs == {"error": "llm_timeout"}
    with sqlite3.connect(tmp_path / "mlflow.db") as db:
        assert "SECRET PDF TEXT" not in "\n".join(db.iterdump())


def test_old_trials_are_copied_once_and_the_old_file_is_unchanged(tmp_path):
    mlflow = pytest.importorskip("mlflow")
    from evaluation.copy_old_trials import OLD_ID, PARENT_ID, copy_folder

    old = tmp_path / "answers"
    old.mkdir()
    mlflow.set_tracking_uri(mlflow_log.tracking_uri(old))
    mlflow.set_experiment(experiment_id=mlflow.create_experiment(
        "pdf-answers", artifact_location=(old / "artifacts").as_uri()))
    with mlflow.start_run(run_name="sweep") as parent:
        mlflow.log_param("top_k", 5)
        with mlflow.start_run(run_name="threshold=0.2", nested=True):
            for step in range(3):
                mlflow.log_metric("score", step, step=step)
            mlflow.log_dict({"ok": True}, "answers.json")
    before = (old / "mlflow.db").read_bytes()

    shared = tmp_path / "shared"
    assert copy_folder(old, shared) == {"copied": 2, "already there": 0, "still running": 0}
    assert copy_folder(old, shared) == {"copied": 0, "already there": 2, "still running": 0}
    assert (old / "mlflow.db").read_bytes() == before

    client = mlflow.MlflowClient(mlflow_log.tracking_uri(shared))
    experiment = client.get_experiment_by_name("pdf-answers")
    runs = {r.info.run_name: r for r in client.search_runs([experiment.experiment_id])}
    child, copied_parent = runs["threshold=0.2"], runs["sweep"]
    assert copied_parent.data.tags[OLD_ID] == parent.info.run_id
    assert copied_parent.data.params == {"top_k": "5"}
    assert copied_parent.info.start_time == parent.info.start_time
    assert child.data.tags[PARENT_ID] == copied_parent.info.run_id
    assert [m.value for m in client.get_metric_history(child.info.run_id, "score")] == [0, 1, 2]
    assert [f.path for f in client.list_artifacts(child.info.run_id)] == ["answers.json"]
