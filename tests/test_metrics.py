import json

from qwen.agent import AgentResult
from tracking.metrics import (
    answer_record,
    append_jsonl,
    buddy_record,
    read_jsonl,
    summarize_answers,
)


def answer(total_s=1.0, not_found=False, errors=()):
    result = AgentResult(answer="SECRET ANSWER", standalone_question="SECRET QUESTION",
                         retrieved=[{"text": "SECRET PDF TEXT", "pdf_page_index": 1, "score": 0.5}],
                         not_found=not_found, errors=list(errors), latency={"total_s": total_s})
    return answer_record("a1", result, mode="qwen", model="qwen3:4b-instruct", qa_prompt="qa_v2")


def test_record_has_metadata_only():
    rec = answer(total_s=2.5)
    assert (rec["mode"], rec["latency"]["total_s"]) == ("qwen", 2.5)
    assert "SECRET" not in json.dumps(rec)


def test_append_and_read(tmp_path):
    path = tmp_path / "monitoring" / "answers.jsonl"
    assert read_jsonl(path) == []
    append_jsonl({"a": 1}, path)
    append_jsonl({"a": 2}, path)
    assert read_jsonl(path) == [{"a": 1}, {"a": 2}]


def test_summarize():
    answers = [answer(1.0), answer(2.0, not_found=True), answer(3.0, errors=["llm_timeout"]),
               answer(10.0, errors=["llm_timeout", "retrieval_error"])]
    stats = summarize_answers(answers, [{"rating": "up"}, {"rating": "up"}, {"rating": "down"}])
    assert stats["answers"] == 4
    assert (stats["median_s"], stats["p95_s"]) == (2.5, 10.0)
    assert (stats["not_found_pct"], stats["error_pct"]) == (25.0, 50.0)
    assert stats["errors_by_type"] == {"llm_timeout": 2, "retrieval_error": 1}
    assert stats["rated"] == 3
    assert round(stats["thumbs_up_pct"], 1) == 66.7


def test_summarize_empty():
    stats = summarize_answers([], [])
    assert stats["answers"] == 0
    assert stats["median_s"] is None and stats["thumbs_up_pct"] is None


def test_orbix_panel_answers_count_but_do_not_change_not_found():
    buddy = buddy_record("b1", "explain", 2.0, model="m", error=None)
    stats = summarize_answers([answer(not_found=True), buddy], [])
    assert stats["by_feature"] == {"chat": 1, "explain": 1}
    assert (stats["answers"], stats["not_found_pct"]) == (2, 100.0)
