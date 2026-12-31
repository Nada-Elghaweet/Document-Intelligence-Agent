# App, pipeline, Docker and CI

The Streamlit app lets a user upload a PDF and ask questions about it. Answers cite pages like `[p. 3]`.
The app only calls the team's modules: Areej's PDF processing, Manar's retrieval and Maya's agent.

| File | What it does |
|---|---|
| `app.py` | The Streamlit app: upload, chat, evidence, 👍/👎, page menu, Stats page |
| `pipeline.py` | `ingest()`: check, read, split and index a PDF. `ask()`: answer a question. Turns errors into clear messages |
| `config.yaml`, `config.py` | Settings in one place (top-k, threshold, model, Ollama address, timeout, upload limits) |
| `features/buddy.py` | The Read page: select text, then Explain, Summary or Quiz in the ORBIX panel |
| `tracking/feedback.py` | Saves 👍/👎 ratings |
| `features/export.py` | Save buttons: chat and summary as Markdown or PDF; quiz and flashcards also as CSV. Files go to the browser, nothing is saved on the computer |
| `tracking/metrics.py` | Saves answer metrics and computes the Stats page numbers |
| `tracking/metrics_exporter.py`, `docker/prometheus/`, `docker/grafana/` | Monitoring: the Stats numbers in Prometheus and a Grafana dashboard |
| `docker/Dockerfile`, `docker-compose.yml`, `docker/docker-compose.cpu.yml` | Run the app (and Ollama) in Docker |
| `.github/workflows/ci.yml` | GitHub checks on every pull request and push to `main` |

## Run the app

Python 3.11 or newer.

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m streamlit run app.py
```

Open http://localhost:8501 and upload a PDF. The first upload is slow while the search model loads.

Answers come from Qwen, so Ollama must be running with `qwen3:4b-instruct` (see `README-qwen-answers.md`).

For tests without Ollama, set `DEMO_MODE=1` before starting the app. Demo mode has no AI: Chat quotes the closest text.

Scanned pages need Tesseract (see `README.md`). Without it, scanned PDFs say "No readable text was found".

## Settings

Edit `config.yaml`. These environment variables override the `llm` section (Docker uses them):

| Variable | Default | Notes |
|---|---|---|
| `QWEN_MODEL` | `qwen3:4b-instruct` | Ollama model tag |
| `OLLAMA_URL` | `http://127.0.0.1:11434` | Ollama in Docker on the host: `http://127.0.0.1:11435` |
| `LLM_TIMEOUT_S` | `120` | Raise it on a CPU, for example `600` |
| `DEMO_MODE` | not set | `1` starts the app without AI, for tests |

Chunk size and the embedding model are set in Manar's `pdf/prepare_chunks.py` and `search/retrieval.py`. The app shows them under **Settings**.

## Pages

| Page | What it shows |
|---|---|
| Chat | Questions and answers with page citations, evidence, and 👍/👎 |
| Summary, Study | Summary of the whole PDF, quiz and flashcards. They need Qwen |
| Read | Select text on a page, then press Explain, Summary or Quiz. The answer appears in the ORBIX panel. Text can also be pasted |
| Stats | Answers (also by feature), typical and slowest time, % not found, % errors, errors by type, % 👍. Filter by Qwen or Demo |

Stats and ratings are saved in the `monitoring/` folder on the computer that runs the app (`answers.jsonl`, `feedback.jsonl`).
They hold metadata only: **never the question, the answer or PDF text.** The folder is not committed to git.

In Qwen mode, each question and answer is also saved in MLflow on the same computer (`runs/mlflow.db`).
See `README-mlflow.md`.

## Docker

```powershell
docker compose up -d --build                                                  # NVIDIA GPU laptop
docker compose -f docker-compose.yml -f docker/docker-compose.cpu.yml up -d --build  # laptop without a GPU
```

This starts Ollama, downloads Qwen once (about 2.5 GB), then starts the app at http://localhost:8501.
Stop everything with `docker compose down` (add the same `-f` files for the CPU version).

To run only the app, without Ollama (Demo mode):

```powershell
docker build -t doc-agent-app .
docker run --rm -e DEMO_MODE=1 -p 127.0.0.1:8503:8501 doc-agent-app
```

The image includes Tesseract and the search model, runs as a normal user, and works offline once built.
The search index and the `monitoring/` folder are kept in Docker volumes, so they survive restarts.

## Monitoring (Prometheus + Grafana)

Optional. It starts with the app in Docker, using the same `monitoring/` data as the Stats page:

```powershell
docker compose --profile monitoring up -d --build
```

| Service | Address | What it does |
|---|---|---|
| `metrics` | inside Docker only | `tracking/metrics_exporter.py` turns `monitoring/*.jsonl` into Prometheus numbers |
| Prometheus | http://localhost:9090 | Reads those numbers every 15 seconds and keeps their history |
| Grafana | http://localhost:3000 | Opens the "Document Intelligence Agent" dashboard, no login needed to view |

The dashboard shows answers, typical and slowest-5% time, % not found, % errors, % 👍, time over time, errors by type and answers by feature,
filtered by Qwen or Demo. The Grafana admin password is `admin` unless you set `GRAFANA_ADMIN_PASSWORD`.
Stop with `docker compose --profile monitoring down`.

Without Docker: `.venv\Scripts\python -m tracking.metrics_exporter` serves the numbers at http://localhost:9101/metrics.

## Published image (CD)

To deploy and run the demo on the GPU laptop, follow `README-deploy.md`.

After CI passes on `main`, the CD workflow (`.github/workflows/cd.yml`) builds the app image and publishes it to GitHub's image storage:

- `ghcr.io/nada-elghaweet/document-intelligence-agent:latest` is the newest `main`
- `...:sha-<7 letters of the commit>` is one exact version, to go back to if a new one breaks

To run the published image instead of building it (for example on the demo laptop):

```powershell
docker compose pull app
docker compose up -d          # GPU laptop; add the -f files for the CPU version
```

## Tests and CI

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest -q tests
```

Tests use a fake model and a fake search, so they need no GPU, Ollama or Chroma.

On every pull request and push to `main`, GitHub runs two jobs:

1. **test:** `ruff` (code style) and all tests, with Tesseract installed so the OCR tests run too.
   Six older files are skipped by `ruff` for now because they had warnings before CI existed.
2. **docker:** builds the image, starts it, checks the app answers, and checks it does not run as root.
