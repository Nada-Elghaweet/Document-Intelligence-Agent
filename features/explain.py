"""Reading mode: explain text that the user picked from a page."""

from qwen.agent import _format_context, check_citations
from qwen.llm import LLMError
from qwen.prompts import render_prompt

TOP_K = 4


def page_text(chunks, page):
    """Rebuild one page from its chunks, without the repeated overlap."""
    text, end = "", 0
    for chunk in chunks:
        if chunk["pdf_page_index"] != page or "char_start" not in chunk:
            continue
        if chunk["char_start"] >= end:
            text += "\n" + chunk["text"]
        else:
            text += chunk["text"][end - chunk["char_start"]:]
        end = max(end, chunk["char_end"])
    return text.strip()


def explain(selection, page, document, llm, retriever):
    here = [c for c in document.chunks if c["pdf_page_index"] == page
            and " ".join(selection.split()) in " ".join(c["text"].split())][:1]
    found = retriever.search(selection, doc_id=document.doc_id, index_id=document.index_id,
                             top_k=TOP_K)
    known = {c["chunk_id"] for c in here}
    context = here + [c for c in found if c["chunk_id"] not in known]
    prompt = render_prompt("explain_v1", selection=selection, page=str(page),
                           context=_format_context(context))
    reply = llm.generate(prompt, max_tokens=350).text
    return check_citations(reply, {int(c["pdf_page_index"]) for c in context})[0]


def show(document, llm, retriever):
    import streamlit as st  # imported here because the GitHub checks do not install it

    from ui import orbix_ui as ox
    st.title("Read")
    left, right = st.columns([3, 2], gap="large")
    with left:
        page = st.number_input("Page", 1, document.page_count, 1)
        ox.reading_page(page, page_text(document.chunks, page) or "This page has no text.")
    with right:
        selection = st.text_area("Copy the text you don't understand and paste it here",
                                 max_chars=1000, height=140)
        if st.button("Explain", type="primary") and selection.strip():
            llm.question = selection.strip()  # shown next to this call in MLflow
            waiting = st.empty()
            with waiting:
                ox.thinking("Thinking...")
            try:
                text = explain(selection.strip(), page, document, llm, retriever)
                waiting.empty()
                ox.answer(text, "read")
            except LLMError as exc:
                waiting.empty()
                ox.notice("error", "read", "Qwen could not finish.", str(exc))
