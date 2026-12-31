"""Read page: select text on the page, then press Explain, Summary or Quiz.

The answer appears in the ORBIX panel next to the page.
"""

import time
from uuid import uuid4

from features.explain import explain, page_text
from features.study import TRIES, parse_item
from pipeline import DEFAULT_ERROR_MESSAGE, ERROR_MESSAGES
from qwen.agent import check_citations
from qwen.llm import LLMError
from qwen.prompts import render_prompt
from tracking.metrics import ANSWERS_FILE, append_jsonl, buddy_record

ACTIONS = {"explain": "Explain", "summary": "Summary", "quiz": "Quiz"}
MAX_SELECTION = 3000  # characters, so the prompt fits in Qwen's 4,096 tokens
MIN_QUIZ = 40  # a few words are not enough for a question
QUIZ_REJECTED = "quiz_rejected"  # Qwen answered, but the question did not pass the checks


def summarize_selection(selection, page, llm):
    prompt = render_prompt("summary_selection_v1", selection=selection, page=str(page))
    return check_citations(llm.generate(prompt, max_tokens=250).text, {page})[0]


def quiz_selection(selection, page, llm):
    """One checked question about the selected text, or None if no reply was usable."""
    prompt = render_prompt("quiz_v1", text=selection)
    for attempt in range(TRIES):
        reply = llm.generate(prompt, temperature=0.3 * attempt, max_tokens=400).text
        item = parse_item(reply, {"text": selection, "pdf_page_index": page}, "quiz")
        if item:
            item["options"].sort(key=str.casefold)  # so the right answer is not always first
            return item
    return None


def clean_pick(pick):
    """Check what the browser sent. Returns (action, text), or None if it is not usable."""
    if not isinstance(pick, dict) or pick.get("action") not in ACTIONS:
        return None
    text = pick.get("text")
    if not isinstance(text, str) or not text.strip() or len(text.strip()) > MAX_SELECTION:
        return None
    return pick["action"], text.strip()


def run(action, selection, page, document, llm, retriever, file=ANSWERS_FILE):
    """Do one action and count it for monitoring (never the text). Returns what the panel shows."""
    llm.question = selection  # shown next to this call in MLflow
    result, error, start = None, None, time.perf_counter()
    try:
        if action == "explain":
            result = explain(selection, page, document, llm, retriever)
        elif action == "summary":
            result = summarize_selection(selection, page, llm)
        else:
            result = quiz_selection(selection, page, llm)
            error = None if result else QUIZ_REJECTED
    except LLMError as exc:
        error = exc.kind
    answer_id = uuid4().hex
    append_jsonl(buddy_record(answer_id, action, time.perf_counter() - start,
                              model=llm.model, error=error), file)
    return {"id": answer_id, "action": action, "selection": selection, "page": page,
            "result": result, "error": error}


def show_answer(answer):
    """Draw one answer. Returns the page number if the user pressed a citation."""
    from ui import orbix_ui as ox
    ox.buddy_quote(ACTIONS[answer["action"]], answer["selection"], answer["page"])
    if answer["error"] == QUIZ_REJECTED:
        ox.notice("info", "buddy", "No good question came out of this text.", "Select a longer part and try again.")
    elif answer["error"]:
        ox.notice("error", "buddy", "Qwen could not finish.",
                  ERROR_MESSAGES.get(answer["error"], DEFAULT_ERROR_MESSAGE))
    elif answer["action"] == "quiz":
        ox.quiz_item(1, {**answer["result"], "why": answer["result"]["explanation"]}, answer["id"])
    else:
        return ox.answer(answer["result"], f"buddy-{answer['id']}")
    return None


def show(document, llm, retriever):
    import streamlit as st  # imported here because the GitHub checks do not install it

    from ui import orbix_ui as ox
    state = st.session_state
    st.title("Read")
    page_key, answer_key = f"read-page-{document.doc_id}", f"buddy-{document.doc_id}"
    if "read_go" in state:  # a citation was pressed: open that page
        state[page_key] = state.pop("read_go")
    left, right = st.columns([3, 2], gap="large")
    with left:
        page = st.number_input("Page", 1, document.page_count, key=page_key)
        text = page_text(document.chunks, page)
        if text:
            pick = clean_pick(ox.selectable_page(page, text, ACTIONS, MAX_SELECTION))
        else:
            pick = None
            ox.reading_page(page, "This page has no text.")
    with right, ox.buddy_panel():
        answer_slot = st.empty()
        with st.expander("Or paste text here"):
            pasted = st.text_area("Text from this page", max_chars=MAX_SELECTION, height=120)
            with st.container(horizontal=True):
                for action, label in ACTIONS.items():
                    if st.button(label, key=f"buddy-paste-{action}") and pasted.strip():
                        pick = action, pasted.strip()
        if pick and pick[0] == "quiz" and len(pick[1]) < MIN_QUIZ:
            with answer_slot.container():
                ox.notice("info", "buddy-short", "Select a bit more text.", "A quiz needs at least one full sentence.")
            return
        if pick:
            with answer_slot:
                ox.thinking("Thinking...")
            state[answer_key] = run(*pick, page, document, llm, retriever)
        with answer_slot.container():
            if answer_key not in state:
                ox.buddy_hint()
                return
            pressed = show_answer(state[answer_key])
    if pressed and pressed != page:
        state["read_go"] = pressed
        st.rerun()
