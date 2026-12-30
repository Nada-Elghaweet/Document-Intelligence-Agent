"""Study mode: make quiz questions and flashcards from the document."""

import json
import random

from features import export
from qwen.llm import LLMError
from qwen.prompts import render_prompt

TRIES = 2  # ask again once if Qwen's reply for a chunk is not usable
MAX_CALLS_PER_ITEM = 3  # stop after count * 3 Qwen calls in total, even if items are missing


def _same(text):
    return " ".join(str(text).casefold().split())


def parse_item(reply, chunk, kind):
    """Return a checked item, or None if the reply is not usable."""
    try:
        item = json.loads(reply[reply.index("{"):reply.rindex("}") + 1])
    except ValueError:
        return None  # broken JSON
    if not isinstance(item, dict):
        return None
    needed = ["question", "answer", "source"]
    if kind == "quiz":
        needed += ["options", "explanation"]
    if not all(item.get(name) for name in needed):
        return None
    if _same(item["source"]) not in _same(chunk["text"]):
        return None  # the proof is not in the document
    if kind == "quiz":
        options = item["options"]
        if not isinstance(options, list) or len({_same(o) for o in options}) != 4:
            return None  # not 4 different options
        if item["answer"] not in options:
            return None
    item["page"] = int(chunk["pdf_page_index"])  # the page comes from the chunk, never from Qwen
    return item


def spread(pool, count):
    """Order the chunks so the first ``count`` are evenly spread; the rest are spares."""
    picks = sorted({int(i * len(pool) / count) for i in range(min(count, len(pool)))})
    return [pool[i] for i in picks] + [c for i, c in enumerate(pool) if i not in picks]


def make_items(chunks, llm, kind, count, first_page, last_page, seed=0):
    """Ask Qwen for one item per chunk until there are ``count`` good, different items."""
    first_page, last_page = sorted((first_page, last_page))
    pool = sorted((c for c in chunks
                   if first_page <= c["pdf_page_index"] <= last_page and len(c["text"]) > 150),
                  key=lambda c: c["pdf_page_index"])
    rng = random.Random(seed)
    items, seen, calls = [], set(), 0
    for chunk in spread(pool, count):
        if len(items) == count or calls >= count * MAX_CALLS_PER_ITEM:
            break
        prompt = render_prompt("quiz_v1" if kind == "quiz" else "flashcard_v1", text=chunk["text"])
        for attempt in range(TRIES):
            calls += 1
            reply = llm.generate(prompt, temperature=0.3 * attempt, max_tokens=400).text
            item = parse_item(reply, chunk, kind)
            if item and _same(item["question"]) not in seen:
                seen.add(_same(item["question"]))
                if kind == "quiz":
                    rng.shuffle(item["options"])  # so the right answer is not always first
                items.append(item)
                break
    return sorted(items, key=lambda item: item["page"])


def show(document, llm, retriever):
    import streamlit as st  # imported here because the GitHub checks do not install it

    from ui import orbix_ui as ox
    st.title("Study")
    kind = st.radio("Make", ["quiz", "flashcards"], horizontal=True, format_func=str.capitalize)
    first_col, last_col = st.columns(2)
    first = first_col.number_input("From page", 1, document.page_count, 1)
    last = last_col.number_input("To page", 1, document.page_count, document.page_count)
    count = st.slider("How many", 3, 15, 5)
    saved = st.session_state.setdefault("study", {})
    key = (document.doc_id, kind)
    if st.button("Create", type="primary"):
        waiting = st.empty()
        with waiting:
            ox.thinking("Writing questions...")
        try:
            saved[key] = make_items(document.chunks, llm, kind, count, first, last)
            # new keys, so picks from the last quiz do not carry over
            st.session_state["study_round"] = st.session_state.get("study_round", 0) + 1
        except LLMError as exc:
            ox.notice("error", "study", f"Qwen could not finish ({exc.kind}).",
                      "Check that Ollama is running, then try again.")
        waiting.empty()
        if key in saved and len(saved[key]) < count:
            ox.notice("info", "study-fewer", f"Only {len(saved[key])} of {count} passed the checks.",
                      "So there are fewer than you asked for.")
    round_ = st.session_state.get("study_round", 0)
    for number, item in enumerate(saved.get(key, []), start=1):
        item_key = f"{document.doc_id}-{kind}-{round_}-{number}"
        if kind == "flashcards":
            ox.flashcard(item, item_key)
        else:  # the answer, explanation and page appear only after the user answers
            ox.quiz_item(number, {**item, "why": item["explanation"]}, item_key)
    items = saved.get(key, [])
    if items:  # save buttons (features/export.py)
        name = st.session_state.get("file_name") or "document"
        export.download_buttons(export.study_markdown(items, kind, name), export.file_stem(name, kind),
                                export.study_csv(items, kind))
