# MLflow: everything in one place

The search test, the answer test and the app all save to one file on your computer: `runs/mlflow.db`.
Your questions and answers stay there. The `runs/` folder is not on GitHub.

Open it with:

```powershell
$env:MLFLOW_DISABLE_TELEMETRY = "true"   # do not send usage statistics to MLflow
.venv\Scripts\python -m mlflow ui --backend-store-uri sqlite:///runs/mlflow.db
```

Then go to http://127.0.0.1:5000.

| Experiment | What is in it |
|---|---|
| `pdf-retrieval` | Search tests (MiniLM and BM25) |
| `pdf-answers` | Answer tests with Qwen, plus every Qwen call the test made |
| `app-qwen-calls` | Every Qwen call from the app: Chat, Read and Summary |

Tests are under **Runs**. Single Qwen calls are under **Traces**.

## What is saved for each Qwen call

- the question (in Read, the text you picked; in Summary, only the page name)
- Qwen's answer, or the type of error
- the time, the tokens and the model

The full prompt is not saved, because it holds text from the PDF. But questions and answers can still
quote the PDF. To delete everything, close the app and MLflow, then delete `runs/mlflow.db`.
Demo mode is not saved. If MLflow has a problem, the app prints a warning and still answers.
In Docker, the app cannot write to `runs/`, so calls are not saved there.

## Copy old trials

Older tests each had their own file, such as `runs/compare/mlflow.db`. Copy them once:

```powershell
.venv\Scripts\python -m evaluation.copy_old_trials
```

The old files stay as they are. If you run it again, it only copies what is new.

## Files

- `tracking/mlflow_log.py`: the shared file, and `LoggedLLM`, which saves each Qwen call
- `evaluation/copy_old_trials.py`: copies the old trials
