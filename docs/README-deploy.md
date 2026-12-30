# Deploy and run the demo

For the GPU laptop that runs the demo. Everything runs on this laptop: Qwen in Ollama, the app, and monitoring.
The only thing that goes online is the optional public link (step 5).

You need Docker Desktop with NVIDIA GPU support, and Git. Run the commands in PowerShell, in the project folder.

Tested on: 31 Dec 2026, NVIDIA GeForce RTX 3060 Laptop GPU (6 GB), Qwen 100% on the GPU, 0.3–1.7 s per answer after the model loaded (the first answer took about 2 minutes while Qwen loaded). Results: [deploy-results.md](deploy-results.md).

## 1. Get the latest version

```powershell
git clone https://github.com/Nada-Elghaweet/Document-Intelligence-Agent.git   # first time only
cd Document-Intelligence-Agent
git pull
docker compose pull app       # the image the CD workflow published from main
```

If `docker compose pull app` fails, build it here instead: add `--build` to the command in step 2 (about 15 minutes).

## 2. Start Qwen and the app

```powershell
docker compose up -d
```

The first time, this downloads Qwen (about 2.5 GB). Then open http://localhost:8501.

- [ ] In the sidebar, choose **Qwen (Ollama)**
- [ ] Upload `samples/threads_pages_3-7.pdf`
- [ ] "What are the benefits of multithreaded programming?" gives an answer with `[p. N]` and a highlighted page
- [ ] "What do they share?" works as a follow-up

Don't use "What does each thread have of its own?" here. Its answer is only in the diagram on page 3, which has no text.
The evaluation scripts read `samples/threads_pages_3-7.captions.json` for it, but an upload in the app does not, so the app correctly says it is not in the document.
- [ ] "Who won the World Cup in 2018?" says it is not in the document
- [ ] Summary, Study and Read pages each work once

## 3. Check that the model is really local

- [ ] Turn off Wi-Fi, refresh http://localhost:8501, upload the PDF again and ask a question. It must still answer.
- [ ] Turn Wi-Fi back on.

## 4. Monitoring

```powershell
docker compose --profile monitoring up -d
```

| Where | What |
|---|---|
| Stats page in the app | Answers, typical and slowest time, % not found, % errors, % 👍 |
| Grafana: http://localhost:3000 | The same numbers over time. Opens without logging in |
| Prometheus: http://localhost:9090 | The raw numbers Grafana reads |
| MLflow: http://localhost:5000 | Every Qwen call the app made (see `README-mlflow.md`) |

- [ ] Ask 3 or 4 questions, rate one with 👍, then check the Stats page, Grafana and MLflow show them (Grafana updates within about 30 seconds)

The evaluation scripts (`evaluation/evaluate_retrieval.py`, `evaluation/evaluate_answers.py`) run outside Docker and save to the project's `runs/` folder.
View those with `.venv\Scripts\python -m mlflow ui --backend-store-uri sqlite:///runs/mlflow.db`.

## 5. Public link (only if needed)

```powershell
docker compose --profile tunnel up -d
docker compose logs tunnel        # look for https://....trycloudflare.com
```

- [ ] Open the link on a phone using mobile data, upload a small PDF and ask a question
- [ ] Stop the link after the demo: `docker compose stop tunnel`

If the link does not open after 2 or 3 minutes, get a new one: `docker compose restart tunnel`, then `docker compose logs tunnel` again.
Check it with `curl.exe <link>/_stcore/health` (it prints `ok`). A new name can take a few minutes to reach your DNS: `curl.exe --doh-url https://1.1.1.1/dns-query <link>/_stcore/health` skips the wait.

If new links keep failing (the name never resolves, or Cloudflare answers 530), switch the tunnel to QUIC.
Make a `docker-compose.override.yml` next to `docker-compose.yml` (not committed):

```yaml
services:
  tunnel:
    command: ["tunnel", "--no-autoupdate", "--protocol", "quic", "--url", "http://app:8501"]
```

Then `docker compose --profile tunnel up -d` again.

The link changes every time the tunnel starts. Anyone with it can use the app, and Qwen questions are saved in MLflow
on this laptop, so share it only during the discussion and use non-private PDFs.
Grafana and Prometheus are never on the public link.

## 6. Before presenting

- [ ] Start everything about 10 minutes early and upload the PDF once, so the search model is loaded
- [ ] Use specific questions with words from the document
- [ ] Have a short backup video in case the internet or laptop fails

## Stop everything

```powershell
docker compose --profile monitoring --profile tunnel down
```

The search index, ratings, stats and MLflow runs are kept in Docker volumes and come back next time.

## Laptop without an NVIDIA GPU

Add the CPU file to every `docker compose` command, for example:

```powershell
docker compose -f docker-compose.yml -f docker/docker-compose.cpu.yml up -d
```

Answers are much slower on a CPU.
