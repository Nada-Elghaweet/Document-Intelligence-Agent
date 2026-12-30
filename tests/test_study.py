import json

import pytest
from conftest import chunk

from features.study import make_items, parse_item
from qwen.llm import FakeLLM, LLMTimeoutError

TEXT = "Threads of one process share its memory. " * 5
GOOD = {"question": "What do threads share?", "options": ["Memory", "Stack", "Registers", "Nothing"],
        "answer": "Memory", "explanation": "They share memory.",
        "source": "Threads of one process share its memory."}
CARD = {"question": "What do threads share?", "answer": "Memory",
        "source": "Threads of one process share its memory."}


def test_good_item_gets_its_page_from_the_chunk():
    reply = json.dumps({**GOOD, "page": 99})  # a page from Qwen is ignored
    assert parse_item(reply, chunk(3, 0, TEXT), "quiz")["page"] == 3
    assert parse_item(json.dumps(CARD), chunk(4, 0, TEXT), "flashcards")["page"] == 4


@pytest.mark.parametrize("reply", [
    "not json",                                                   # broken JSON
    json.dumps({**GOOD, "source": "Made up."}),                   # proof is not in the chunk
    json.dumps({**GOOD, "answer": "Files"}),                      # answer is not an option
    json.dumps({**GOOD, "options": ["Memory", "memory", "A", "B"]}),  # options not all different
    json.dumps({**GOOD, "options": ["Memory", "Stack", "A"]}),    # not 4 options
    json.dumps({**GOOD, "explanation": ""}),                      # a field is missing
    "[1, 2]",                                                     # JSON but not an object
])
def test_bad_items_are_thrown_away(reply):
    assert parse_item(reply, chunk(3, 0, TEXT), "quiz") is None


def test_repeated_question_is_thrown_away():
    chunks = [chunk(page, 0, TEXT) for page in (1, 2)]
    items = make_items(chunks, FakeLLM(lambda prompt: json.dumps(GOOD)), "quiz", 2, 1, 2)
    assert len(items) == 1  # the second chunk gave the same question


def test_asks_again_after_a_bad_reply():
    llm = FakeLLM(["not json", json.dumps(GOOD)])
    assert len(make_items([chunk(3, 0, TEXT)], llm, "quiz", 1, 1, 5)) == 1


def test_only_pages_in_the_range_are_used():
    chunks = [chunk(page, 0, f"Fact {page}. " + TEXT) for page in range(1, 11)]
    llm = FakeLLM(lambda prompt: json.dumps({**CARD, "question": prompt[-300:]}))
    items = make_items(chunks, llm, "flashcards", 5, 7, 3)  # reversed range is swapped
    assert items and all(3 <= item["page"] <= 7 for item in items)
    assert len({item["page"] for item in items}) == 5  # spread over the range, not the same page


def test_stops_after_the_call_limit():
    chunks = [chunk(page, 0, TEXT) for page in range(1, 51)]
    llm = FakeLLM(lambda prompt: "not json")
    assert make_items(chunks, llm, "quiz", 2, 1, 50) == []
    assert len(llm.calls) == 2 * 3  # count * MAX_CALLS_PER_ITEM, not 50 chunks * 2 tries


def test_model_error_is_passed_on():
    with pytest.raises(LLMTimeoutError):
        make_items([chunk(1, 0, TEXT)], FakeLLM([LLMTimeoutError("slow")]), "quiz", 1, 1, 1)
