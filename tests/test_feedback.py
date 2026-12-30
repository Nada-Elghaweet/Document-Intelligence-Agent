import json

from qwen.agent import AgentResult
from tracking.feedback import feedback_record, load_feedback, save_feedback


def result(**kw):
    defaults = {"answer": "SECRET ANSWER [p. 2]", "citations": [2], "top_score": 0.6,
                "standalone_question": "SECRET QUESTION", "queries": ["SECRET QUESTION"],
                "retrieved": [{"text": "SECRET PDF TEXT", "pdf_page_index": 2, "score": 0.6}],
                "latency": {"total_s": 1.5}}
    return AgentResult(**(defaults | kw))


def record(answer_id="a1", up=True, **kw):
    return feedback_record(answer_id, up, result(**kw), mode="qwen", model="qwen3:4b-instruct",
                           qa_prompt="qa_v2")


def test_record_has_metadata_only():
    rec = record()
    assert rec["rating"] == "up"
    assert (rec["top_score"], rec["n_citations"], rec["total_s"]) == (0.6, 1, 1.5)
    assert "SECRET" not in json.dumps(rec)


def test_not_found_and_errors_are_kept():
    rec = record(up=False, not_found=True, errors=["llm_timeout"])
    assert (rec["rating"], rec["not_found"], rec["errors"]) == ("down", True, ["llm_timeout"])


def test_latest_rating_per_answer_wins(tmp_path):
    path = tmp_path / "feedback" / "feedback.jsonl"
    save_feedback(record("a1", up=True), path)
    save_feedback(record("a2", up=False), path)
    save_feedback(record("a1", up=False), path)
    ratings = [(r["answer_id"], r["rating"]) for r in load_feedback(path)]
    assert ratings == [("a2", "down"), ("a1", "down")]


def test_load_without_file_is_empty(tmp_path):
    assert load_feedback(tmp_path / "missing.jsonl") == []
