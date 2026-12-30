"""Save everything in one local MLflow file: runs/mlflow.db.

The search test, the answer test and the app all use this file, so
`mlflow ui` shows everything together. Nothing leaves this computer.
"""

from __future__ import annotations

import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from qwen.llm import LLM, LLMError, LLMResult

# MLflow sends anonymous usage statistics to its makers by default. Keep everything on this computer.
os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")
# Our own worker already saves in the background, so MLflow should write straight away.
os.environ.setdefault("MLFLOW_ENABLE_ASYNC_TRACE_LOGGING", "false")

RUNS_DIR = Path(__file__).resolve().parents[1] / "runs"  # the runs folder at the repo root
APP_EXPERIMENT = "app-qwen-calls"

log = logging.getLogger("doc_agent.mlflow")
# One background worker saves the calls, so the user never waits for MLflow.
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mlflow")
_broken: set[Path] = set()  # folders MLflow could not use; do not try again on every call


def tracking_uri(runs_dir: Path = RUNS_DIR) -> str:
    return f"sqlite:///{(runs_dir / 'mlflow.db').as_posix()}"


def open_experiment(name: str, runs_dir: Path = RUNS_DIR) -> str:
    """Point MLflow at the shared file and return the id of the experiment called `name`."""
    import mlflow  # imported here because it is slow and the GitHub checks do not install it

    runs_dir.mkdir(parents=True, exist_ok=True)
    if mlflow.get_tracking_uri() != tracking_uri(runs_dir):
        mlflow.set_tracking_uri(tracking_uri(runs_dir))
    experiment = mlflow.get_experiment_by_name(name)
    if experiment:
        return experiment.experiment_id
    return mlflow.create_experiment(name, artifact_location=(runs_dir / "artifacts" / name).as_uri())


class LoggedLLM:
    """Use it like the normal model. It also saves every call in MLflow.

    page: where the call came from (chat, read, summary, test).
    question: what the user asked. The full prompt is not saved, because it holds PDF text.
    """

    def __init__(self, llm: LLM, page: str, question: str | None = None, *,
                 experiment: str = APP_EXPERIMENT, run_id: str | None = None,
                 runs_dir: Path = RUNS_DIR) -> None:
        self.llm = llm
        self.model = llm.model
        self.page = page
        self.question = question
        self.experiment = experiment
        self.run_id = run_id
        self.runs_dir = runs_dir
        self.calls = 0

    def generate(self, prompt: str, *, system: str | None = None,
                 temperature: float = 0.0, max_tokens: int = 512) -> LLMResult:
        self.calls += 1
        call = {"page": self.page, "question": self.question, "model": self.model,
                "call_number": self.calls, "experiment": self.experiment,
                "run_id": self.run_id, "start_ns": time.time_ns()}
        try:
            result = self.llm.generate(prompt, system=system, temperature=temperature,
                                       max_tokens=max_tokens)
        except LLMError as exc:
            self._save(call, None, exc.kind)
            raise
        self._save(call, result, None)
        return result

    def _save(self, call: dict, result: LLMResult | None, error: str | None) -> None:
        call["end_ns"] = time.time_ns()
        try:
            _worker.submit(_save_call, call, result, error, self.runs_dir)
        except RuntimeError:  # Python is closing
            log.warning("MLflow did not save this Qwen call: the program is closing.")


def _save_call(call: dict, result: LLMResult | None, error: str | None, runs_dir: Path) -> None:
    """Write one Qwen call to MLflow. If MLflow fails, warn and carry on."""
    if runs_dir in _broken:
        return
    try:
        experiment_id = open_experiment(call["experiment"], runs_dir)
    except Exception as exc:  # noqa: BLE001 - MLflow problems must never stop the app
        _broken.add(runs_dir)
        log.warning("MLflow is off until restart, so Qwen calls are not saved: %s", exc)
        return
    try:
        import mlflow
        from mlflow.tracing.constant import SpanAttributeKey, TraceMetadataKey

        inputs = {"question": call["question"]} if call["question"] else {"page": call["page"]}
        attributes = {SpanAttributeKey.MODEL: call["model"], "call_number": call["call_number"]}
        outputs = {"error": error}
        if result:
            outputs = {"answer": result.text}
            attributes |= {
                "tokens_per_sec": round(result.tokens_per_sec, 2),
                SpanAttributeKey.CHAT_USAGE: {
                    "input_tokens": result.prompt_tokens,
                    "output_tokens": result.completion_tokens,
                    "total_tokens": result.prompt_tokens + result.completion_tokens,
                },
            }
        span = mlflow.start_span_no_context(
            name=f"qwen-{call['page']}", span_type="LLM", inputs=inputs, attributes=attributes,
            tags={"page": call["page"]},
            metadata={TraceMetadataKey.SOURCE_RUN: call["run_id"]} if call["run_id"] else None,
            experiment_id=experiment_id, start_time_ns=call["start_ns"])
        span.end(outputs=outputs, status="ERROR" if error else "OK", end_time_ns=call["end_ns"])
    except Exception as exc:  # noqa: BLE001
        log.warning("MLflow did not save this Qwen call: %s", exc)


def wait_until_saved() -> None:
    """Wait until all calls so far are written. The tests use it before they finish a run."""
    _worker.submit(lambda: None).result()
