import json

import pytest
from conftest import FakeRetriever, chunk

from features import buddy
from pipeline import Document
from qwen.llm import FakeLLM, LLMTimeoutError
from tracking.metrics import read_jsonl

TEXT = "A thread is the smallest unit of work that the system can schedule."
QUIZ = json.dumps({"question": "What is a thread?", "options": ["The smallest unit of work", "A file", "A disk", "A user"],
                   "answer": "The smallest unit of work", "explanation": "The text says so.", "source": TEXT})


def run(action, replies, tmp_path, text=TEXT):
    document = Document("doc", "idx", 2, [], [chunk(1, 0, TEXT)])
    llm = FakeLLM(replies)
    answer = buddy.run(action, text, 1, document, llm, FakeRetriever(), tmp_path / "answers.jsonl")
    return answer, llm, read_jsonl(tmp_path / "answers.jsonl")


@pytest.mark.parametrize(("action", "reply"), [("explain", "A small task [p. 1]."),
                                               ("summary", "- Threads are small [p. 1]"), ("quiz", QUIZ)])
def test_each_button_answers_and_is_counted_without_text(action, reply, tmp_path):
    answer, llm, rows = run(action, [reply], tmp_path)
    assert answer["result"] and answer["error"] is None
    assert TEXT in llm.calls[0]
    assert [(r["feature"], r["mode"], r["errors"]) for r in rows] == [(action, "qwen", [])]
    assert "thread" not in json.dumps(rows).lower()


def test_summary_drops_pages_it_did_not_see(tmp_path):
    answer, _, _ = run("summary", ["- Small [p. 1] [p. 7]"], tmp_path)
    assert answer["result"] == "- Small [p. 1]"


def test_quiz_keeps_the_page_and_tries_twice(tmp_path):
    answer, llm, _ = run("quiz", ["not json", QUIZ], tmp_path)
    assert (answer["result"]["page"], len(llm.calls)) == (1, 2)
    assert answer["result"]["answer"] in answer["result"]["options"]


def test_unusable_quiz_and_qwen_errors_are_counted(tmp_path):
    answer, _, _ = run("quiz", ["not json", "still not json"], tmp_path)
    assert answer["error"] == "quiz_rejected"
    answer, _, rows = run("explain", [LLMTimeoutError("slow")], tmp_path)
    assert answer["error"] == "llm_timeout"
    assert [r["errors"] for r in rows] == [["quiz_rejected"], ["llm_timeout"]]


def test_clean_pick_checks_what_the_browser_sends():
    assert buddy.clean_pick({"action": "explain", "text": "  hello "}) == ("explain", "hello")
    for bad in [None, "explain", {"action": "delete", "text": "x"}, {"action": "quiz", "text": 5},
                {"action": "quiz", "text": "  "}, {"action": "quiz", "text": "x" * 3001}]:
        assert buddy.clean_pick(bad) is None
