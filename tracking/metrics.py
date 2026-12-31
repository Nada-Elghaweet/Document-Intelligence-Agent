"""Answer metrics for the Stats page.

Each answer adds one line to monitoring/answers.jsonl, built from the agent's own
to_log_record(): speed, not found, citations and errors. Metadata only, like the
feedback file: never the question, the answer or PDF text.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from statistics import median

from config import ROOT
from qwen.agent import AgentResult

ANSWERS_FILE = ROOT / "monitoring" / "answers.jsonl"


def answer_record(answer_id: str, result: AgentResult, *, mode: str, model: str, qa_prompt: str) -> dict:
    return {
        "time": datetime.now(UTC).isoformat(timespec="seconds"),
        "answer_id": answer_id,
        "mode": mode,
        "feature": "chat",
        "model": model,
        "qa_prompt": qa_prompt,
        **result.to_log_record(),
    }


def buddy_record(answer_id: str, feature: str, seconds: float, *, model: str, error: str | None) -> dict:
    """One ORBIX panel answer on the Read page (explain, summary or quiz)."""
    return {
        "time": datetime.now(UTC).isoformat(timespec="seconds"),
        "answer_id": answer_id,
        "mode": "qwen",
        "feature": feature,
        "model": model,
        "not_found": False,
        "latency": {"total_s": round(seconds, 3)},
        "errors": [error] if error else [],
    }


def feature_of(record: dict) -> str:
    """Lines saved before the ORBIX panel existed have no feature: they are all from Chat."""
    return record.get("feature", "chat")


def append_jsonl(record: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def summarize_answers(answers: list[dict], ratings: list[dict]) -> dict:
    """Numbers for the Stats page. ``ratings`` is the latest rating per answer."""
    times = sorted(a["latency"]["total_s"] for a in answers if a["latency"].get("total_s") is not None)
    n = len(answers)
    chat = [a for a in answers if feature_of(a) == "chat"]  # only Chat can say "not found"
    return {
        "answers": n,
        "by_feature": dict(Counter(feature_of(a) for a in answers).most_common()),
        "median_s": median(times) if times else None,
        "p95_s": times[min(len(times) - 1, int(0.95 * len(times)))] if times else None,
        "not_found_pct": 100 * sum(a["not_found"] for a in chat) / len(chat) if chat else None,
        "error_pct": 100 * sum(bool(a["errors"]) for a in answers) / n if n else None,
        "errors_by_type": dict(Counter(e for a in answers for e in a["errors"]).most_common()),
        "rated": len(ratings),
        "thumbs_up_pct": 100 * sum(r["rating"] == "up" for r in ratings) / len(ratings) if ratings else None,
    }
