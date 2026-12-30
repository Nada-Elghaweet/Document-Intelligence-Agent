from pathlib import Path

from conftest import chunk
from PIL import ImageChops

from qwen.agent import AgentResult
from search.highlight import find_passage, highlight_page

ROOT = Path(__file__).parents[1]
PDF = (ROOT / "samples" / "threads_pages_3-7.pdf").read_bytes()
SCAN = (ROOT / "tests" / "sample_scanned_page.pdf").read_bytes()
TASKS = ("Motivation\n• Update display\n• Fetch data\n• Spell checking\n"
         "Process creation is heavy-weight while thread creation is light-weight")


def result(answer, chunks, question=""):
    return AgentResult(answer, retrieved=chunks, standalone_question=question)


def test_picks_only_the_sentence_of_the_answer():
    chunks = [chunk(2, 0.6, TASKS), chunk(5, 0.5, "Spell checking is on another page.")]
    assert find_passage(result("It is spell checking [p. 2].", chunks), 2) == (["• Spell checking"], True)


def test_each_page_uses_the_sentence_that_cites_it():
    chunks = [chunk(1, 0.6, "Threads share memory.\nKernels are old."),
              chunk(2, 0.5, "Kernels are multithreaded.\nThreads share memory.")]
    answer = "Threads share memory. [p. 1] Kernels are multithreaded [p. 2]."
    assert find_passage(result(answer, chunks), 1) == (["Threads share memory."], True)
    assert find_passage(result(answer, chunks), 2) == (["Kernels are multithreaded."], True)


def test_no_match_falls_back_to_the_best_chunk():
    chunks = [chunk(2, 0.3, "Second chunk."), chunk(2, 0.6, TASKS)]
    assert find_passage(result("Something else entirely [p. 2].", chunks), 2) == ([TASKS], False)


def test_marks_text_at_the_right_place():
    plain, found = highlight_page(PDF, 2, ["these words are not there"])
    assert found == 0
    marked, found = highlight_page(PDF, 2, ["Spell checking"])
    assert found == 1
    changed = ImageChops.difference(marked, plain).getbbox()
    left, top, right, bottom = changed
    assert right - left < plain.width / 2 and bottom - top < plain.height / 10  # one short line


def test_spaces_line_breaks_and_hyphens_do_not_matter():
    assert highlight_page(PDF, 2, ["Process  creation is\nheavyweight"])[1] == 1


def test_scanned_page_has_no_text_to_mark():
    image, found = highlight_page(SCAN, 1, ["any text"])
    assert found == 0
    assert image.size[0] > 0


def test_a_list_answer_marks_every_item():
    chunks = [chunk(2, 0.6, TASKS)]
    answer = "Tasks are update display, fetch data and spell checking [p. 2]."
    assert find_passage(result(answer, chunks), 2) == (
        ["• Update display", "• Fetch data", "• Spell checking"], True)


def test_answer_without_useful_words_uses_the_question():
    chunks = [chunk(3, 0.6, "Qwen runs locally.\nNo model will be trained.")]
    found = find_passage(result("No [p. 3].", chunks, "Will a model be trained?"), 3)
    assert found == (["No model will be trained."], True)
