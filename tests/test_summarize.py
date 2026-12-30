import pytest
from conftest import chunk

from features.summarize import PART_SIZE, summarize
from qwen.llm import FakeLLM, LLMTimeoutError


def test_every_part_is_read_and_wrong_pages_are_removed():
    chunks = [chunk(page, 0, f"text {page}") for page in range(1, 11)]
    llm = FakeLLM(lambda prompt: "A fact [p. 2]. Another [p. 99].")
    assert summarize(chunks, llm) == "A fact [p. 2]. Another."
    assert len(llm.calls) == 3  # two parts, then the final summary
    assert "text 10" in llm.calls[1]


def test_all_chunks_are_used_with_their_pages():
    chunks = [chunk(page, 0, f"fact number {page}") for page in range(1, 3 * PART_SIZE + 1)]
    llm = FakeLLM(lambda prompt: "Note [p. 1].")
    summarize(chunks, llm)
    part_prompts = " ".join(call for call in llm.calls[:3])
    for page in range(1, 3 * PART_SIZE + 1):
        assert f"fact number {page}" in part_prompts
        assert f"[p. {page}]" in part_prompts  # each chunk keeps its page label


def test_long_notes_are_joined_in_groups_first():
    chunks = [chunk(page, 0, f"text {page}") for page in range(1, 10 * PART_SIZE + 1)]
    llm = FakeLLM(lambda prompt: "x" * 1000 + " [p. 1]")
    summarize(chunks, llm)
    assert len(llm.calls) > 10 + 1  # 10 parts, then more than one joining call
    assert all(len(call) < 9000 for call in llm.calls)  # no prompt gets too long


def test_final_call_sees_every_part_labelled():
    chunks = [chunk(page, 0, f"text {page}") for page in range(1, 3 * PART_SIZE + 1)]
    llm = FakeLLM(lambda prompt: "Note [p. 1].")
    summarize(chunks, llm)
    final = llm.calls[-1]
    for i in (1, 2, 3):
        assert f"Part {i} of 3:" in final  # so Qwen can cover the end too


def test_empty_document_does_not_call_qwen():
    llm = FakeLLM([])
    assert summarize([], llm) == ""
    assert summarize([chunk(1, 0, "   ")], llm) == ""
    assert llm.calls == []


def test_model_error_is_passed_on():
    llm = FakeLLM([LLMTimeoutError("too slow")])
    with pytest.raises(LLMTimeoutError):
        summarize([chunk(1, 0, "text")], llm)
