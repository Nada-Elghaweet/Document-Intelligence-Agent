from conftest import FakeRetriever, chunk

from features.explain import explain, page_text
from pipeline import Document
from qwen.llm import FakeLLM


def test_prompt_has_the_selection_and_related_text():
    chunks = [chunk(1, 0, "A thread is a unit of work."), chunk(2, 0, "Threads share memory.")]
    document = Document("doc", "idx", 2, [], chunks)
    llm = FakeLLM(["A small task [p. 2] [p. 9]."])
    answer = explain("unit of work", 1, document, llm, FakeRetriever(default=[chunks[1]]))
    assert answer == "A small task [p. 2]."
    assert "[p. 1]\nA thread" in llm.calls[0]
    assert "Threads share memory." in llm.calls[0]


def test_page_text_has_no_repeated_words():
    chunks = [{"pdf_page_index": 1, "text": "one two", "char_start": 0, "char_end": 7},
              {"pdf_page_index": 1, "text": "two three", "char_start": 4, "char_end": 13}]
    assert page_text(chunks, 1) == "one two three"
