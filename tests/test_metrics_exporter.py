import pytest

pytest.importorskip("prometheus_client")

from prometheus_client import CollectorRegistry, generate_latest

from tracking.metrics import append_jsonl
from tracking.metrics_exporter import StatsCollector


def answer(mode, total_s, not_found=False, errors=()):
    return {"answer_id": f"{mode}{total_s}", "mode": mode, "not_found": not_found,
            "errors": list(errors), "latency": {"total_s": total_s}}


def scrape(tmp_path):
    registry = CollectorRegistry()
    registry.register(StatsCollector(tmp_path / "answers.jsonl", tmp_path / "feedback.jsonl"))
    return generate_latest(registry).decode()


def test_empty_files_give_no_samples(tmp_path):
    assert "doc_agent_answers_total{" not in scrape(tmp_path)


def test_counts_times_errors_and_ratings(tmp_path):
    for row in [answer("qwen", 1.5), answer("qwen", 25, not_found=True),
                answer("qwen", 200, errors=["llm_timeout"]), answer("demo", 0.1)]:
        append_jsonl(row, tmp_path / "answers.jsonl")
    for rating in [{"answer_id": "a", "mode": "qwen", "rating": "up"},
                   {"answer_id": "b", "mode": "qwen", "rating": "up"},
                   {"answer_id": "a", "mode": "qwen", "rating": "down"}]:
        append_jsonl(rating, tmp_path / "feedback.jsonl")
    text = scrape(tmp_path)
    assert 'doc_agent_answers_total{mode="qwen"} 3.0' in text
    assert 'doc_agent_answers_total{mode="demo"} 1.0' in text
    assert 'doc_agent_not_found_total{mode="qwen"} 1.0' in text
    assert 'doc_agent_failed_answers_total{mode="qwen"} 1.0' in text
    assert 'doc_agent_errors_total{mode="qwen",type="llm_timeout"} 1.0' in text
    assert 'doc_agent_answer_seconds_bucket{le="2",mode="qwen"} 1.0' in text
    assert 'doc_agent_answer_seconds_bucket{le="30",mode="qwen"} 2.0' in text
    assert 'doc_agent_answer_seconds_bucket{le="+Inf",mode="qwen"} 3.0' in text
    assert 'doc_agent_answer_seconds_sum{mode="qwen"} 226.5' in text
    # answer "a" was changed to 👎, so one up and one down
    assert 'doc_agent_ratings{mode="qwen",rating="up"} 1.0' in text
    assert 'doc_agent_ratings{mode="qwen",rating="down"} 1.0' in text
