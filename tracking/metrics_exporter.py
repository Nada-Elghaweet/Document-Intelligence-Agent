"""Serve the Stats page numbers to Prometheus.

Reads monitoring/answers.jsonl and monitoring/feedback.jsonl on every scrape, so it
needs no changes to the app and the numbers survive restarts. Metadata only.

Run with: python -m tracking.metrics_exporter        (then open http://localhost:9101/metrics)
"""

from __future__ import annotations

import os
import time
from collections import Counter
from pathlib import Path

from prometheus_client import start_http_server
from prometheus_client.core import (
    REGISTRY,
    CounterMetricFamily,
    GaugeMetricFamily,
    HistogramMetricFamily,
)
from prometheus_client.registry import Collector

from tracking.feedback import FEEDBACK_FILE, load_feedback
from tracking.metrics import ANSWERS_FILE, feature_of, read_jsonl

BUCKETS = (0.5, 1, 2, 5, 10, 20, 30, 60, 120, 300)   # seconds; the proposal targets p95 <= 30 s on CPU


class StatsCollector(Collector):
    def __init__(self, answers_file: Path = ANSWERS_FILE, feedback_file: Path = FEEDBACK_FILE) -> None:
        self.answers_file = answers_file
        self.feedback_file = feedback_file

    def collect(self):
        answers = read_jsonl(self.answers_file)
        # feature: chat, or explain, summary and quiz from the ORBIX panel on the Read page
        labels = ["mode", "feature"]
        total = CounterMetricFamily("doc_agent_answers", "Answers given", labels=labels)
        not_found = CounterMetricFamily("doc_agent_not_found", "Answers that were not found", labels=labels)
        failed = CounterMetricFamily("doc_agent_failed_answers", "Answers with at least one error",
                                     labels=labels)
        errors = CounterMetricFamily("doc_agent_errors", "Errors by type", labels=[*labels, "type"])
        seconds = HistogramMetricFamily("doc_agent_answer_seconds", "Time per answer", labels=labels)
        for group in sorted({(a["mode"], feature_of(a)) for a in answers}):
            rows = [a for a in answers if (a["mode"], feature_of(a)) == group]
            total.add_metric(group, len(rows))
            not_found.add_metric(group, sum(a["not_found"] for a in rows))
            failed.add_metric(group, sum(bool(a["errors"]) for a in rows))
            for kind, count in sorted(Counter(e for a in rows for e in a["errors"]).items()):
                errors.add_metric([*group, kind], count)
            times = [a["latency"]["total_s"] for a in rows if a["latency"].get("total_s") is not None]
            buckets = [(str(b), sum(t <= b for t in times)) for b in BUCKETS] + [("+Inf", len(times))]
            seconds.add_metric(group, buckets, sum(times))

        # A user can change a rating, so this is a gauge of the latest rating per answer.
        ratings = GaugeMetricFamily("doc_agent_ratings", "Latest 👍/👎 per rated answer",
                                    labels=["mode", "rating"])
        for (mode, rating), count in sorted(Counter((r["mode"], r["rating"])
                                                    for r in load_feedback(self.feedback_file)).items()):
            ratings.add_metric([mode, rating], count)
        yield from (total, not_found, failed, errors, seconds, ratings)


def main() -> None:
    port = int(os.environ.get("METRICS_PORT", "9101"))
    REGISTRY.register(StatsCollector())
    start_http_server(port, addr=os.environ.get("METRICS_ADDR", "0.0.0.0"))
    print(f"Serving metrics on port {port}")
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()
