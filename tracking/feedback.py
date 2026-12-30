"""Save 👍/👎 ratings for answers.

Metadata only, like the agent's monitoring log: never the question, the answer or PDF text.
Each click adds one line to monitoring/feedback.jsonl. If a user changes their rating,
the newest line for that answer wins.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

from config import ROOT
from qwen.agent import AgentResult

FEEDBACK_FILE = ROOT / "monitoring" / "feedback.jsonl"


def feedback_record(answer_id: str, thumbs_up: bool, result: AgentResult, *,
                    mode: str, model: str, qa_prompt: str) -> dict:
    return {
        "time": datetime.now(UTC).isoformat(timespec="seconds"),
        "answer_id": answer_id,
        "rating": "up" if thumbs_up else "down",
        "mode": mode,
        "model": model,
        "qa_prompt": qa_prompt,
        "top_score": result.top_score,
        "not_found": result.not_found,
        "citation_check_failed": result.citation_check_failed,
        "n_citations": len(result.citations),
        "total_s": result.latency.get("total_s"),
        "errors": list(result.errors),
    }


def save_feedback(record: dict, path: Path = FEEDBACK_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")


def load_feedback(path: Path = FEEDBACK_FILE) -> list[dict]:
    """The latest rating for each answer, oldest first. Empty if nothing was saved yet."""
    if not path.is_file():
        return []
    latest: dict[str, dict] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            record = json.loads(line)
            latest.pop(record["answer_id"], None)
            latest[record["answer_id"]] = record
    return list(latest.values())
