import csv
import io

from features.export import (
    chat_markdown,
    file_stem,
    markdown_pdf,
    study_csv,
    study_markdown,
    summary_markdown,
)
from qwen.agent import AgentResult

QUIZ = [{"question": "What do threads share?", "options": ["Memory", "Stack", "Registers", "PC"],
         "answer": "Memory", "explanation": "Threads of one process share its memory.", "page": 3}]
CARDS = [{"question": "What does a thread own?", "answer": "Registers & stack", "page": 2}]


def test_chat_has_answers_pages_and_not_found():
    chat = [("What do threads share?", AgentResult(answer="Code and data [p. 3].", citations=[3, 3])),
            ("Who won the cup?", AgentResult(answer="", not_found=True, closest_pages=[2, 4])),
            ("Hello?", AgentResult(answer="", errors=["llm_timeout"]))]
    text = chat_markdown(chat, "threads.pdf")
    assert text.startswith("# Chat: threads.pdf")
    assert "## 1. What do threads share?" in text and "Code and data [p. 3]." in text
    assert "Pages cited: 3" in text
    assert "Not found in the document. Closest pages: 2, 4." in text
    assert "No answer: llm_timeout." in text


def test_summary_markdown():
    text = summary_markdown("  Threads are light.  ", "Short summary", "threads.pdf")
    assert text.startswith("# Summary (Short summary): threads.pdf") and text.endswith("Threads are light.\n")


def test_quiz_csv_columns_and_unicode():
    rows = list(csv.reader(io.StringIO(study_csv(QUIZ + [{**QUIZ[0], "question": "ما هو الخيط؟"}], "quiz")
                                       .decode("utf-8-sig"))))
    assert rows[0] == ["question", "option_1", "option_2", "option_3", "option_4", "answer", "explanation", "page"]
    assert rows[1] == ["What do threads share?", "Memory", "Stack", "Registers", "PC", "Memory",
                       "Threads of one process share its memory.", "3"]
    assert rows[2][0] == "ما هو الخيط؟"


def test_flashcards_csv_and_markdown():
    rows = list(csv.reader(io.StringIO(study_csv(CARDS, "flashcards").decode("utf-8-sig"))))
    assert rows == [["question", "answer", "page"], ["What does a thread own?", "Registers & stack", "2"]]
    text = study_markdown(QUIZ, "quiz", "t.pdf")
    assert "- Stack" in text and "Answer: Memory [p. 3]" in text and "Why: Threads" in text


def test_pdf_is_valid_even_with_special_characters():
    pdf = markdown_pdf(study_markdown(CARDS, "flashcards", "a <b> & c.pdf") + "\nText with <tags> & ampersands.\n")
    assert pdf.startswith(b"%PDF") and len(pdf) > 500


def test_file_stem_is_safe():
    assert file_stem("My Notes (v2).pdf", "chat") == "My_Notes_v2_chat"
    assert file_stem("...pdf", "quiz").endswith("_quiz")
