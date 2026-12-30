# Deploy test results (31 Dec 2026)

A full overnight run of [README-deploy.md](README-deploy.md) on the demo laptop: Qwen, the app, monitoring and the public link, all in Docker.

## Setup

- NVIDIA GeForce RTX 3060 Laptop GPU (6 GB), Windows 11, Docker Desktop (WSL 2), engine 28.4.0
- Code: main at 2bae463, app image `ghcr.io/nada-elghaweet/document-intelligence-agent:latest` (pulled, not built)
- Ollama 0.40.19, qwen3:4b-instruct, Streamlit 1.68.0, Python 3.12.16
- Qwen was reused from a host Ollama models folder (`OLLAMA_MODELS_DIR` in `.env`), so there was no 2.5 GB download

## Checks

| Check | Result | Details |
|---|---|---|
| Images | pass | app image pulled from GHCR, no build needed |
| `ollama-pull` | pass | exited 0 |
| `ollama`, `app` healthy | pass | |
| Qwen on GPU | pass | `ollama ps`: 3.2 GB, 100% GPU |
| Real answer with page | pass | "What are the benefits of multithreaded programming?" → correct answer with `[p. 5]`, 1.7 s |
| Not-found question | pass | "Who won the World Cup in 2018?" → not found, 0.3–0.9 s |
| "What does each thread have of its own?" | fail in the app | not found (see problem 1) |
| First answer | info | about 2 minutes while Qwen loads onto the GPU, then under 2 s |
| Grafana | pass | `/api/health`: database ok |
| Prometheus | pass | ready, exporter target `metrics:9101` is up |
| MLflow | pass | http://localhost:5000 returns 200 |
| Public link | pass | `/_stcore/health` = ok after switching the tunnel to QUIC; checked every 15 minutes overnight |
| Wi-Fi-off test | not done | needs a person (see below) |

Seconds per answer after the model loaded: 0.3–1.7 s.

## Problems and fixes

1. **The diagram question doesn't work in the app.** Page 3 of `samples/threads_pages_3-7.pdf` is only a diagram. Its answer is only in `samples/threads_pages_3-7.captions.json`. The evaluation scripts load that file, but an upload in the app doesn't (`pipeline.ingest` calls `prepare_chunks` without captions), so Qwen correctly says it is not in the document. With the captions loaded, it answers "registers, program counter, and stack [p. 3]". Not changed in the code. The guide now uses a text question for this check.
2. **The http2 tunnel links never worked on this network.** The tunnel registered, but the link name never resolved, and Cloudflare answered 530. Running the tunnel with `--protocol quic` (in a local `docker-compose.override.yml`) gave a working link in about 2 minutes. The default stays http2, because it works on more networks; the guide now explains the QUIC fallback.
3. **`metrics` and `mlflow` were "unhealthy" although they worked.** They use the app image, whose `HEALTHCHECK` checks the app's port 8501. `docker-compose.yml` now gives them their own checks (port 9101 `/metrics`, port 5000 `/health`).

## Still to check by hand

- Open the public link on a phone using mobile data, choose Qwen (Ollama), upload `samples/threads_pages_3-7.pdf`, ask the questions in the guide and rate one 👍
- "What do they share?" as a follow-up, and the Summary, Study and Read pages
- The Stats page, Grafana and MLflow show the new questions
- Wi-Fi-off test (guide step 3)
- Decide whether app uploads should use a `.captions.json` file next to the PDF (problem 1)
