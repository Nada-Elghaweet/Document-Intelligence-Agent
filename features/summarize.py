"""Summarize the whole document: summarize each part, then join the parts."""

from features import export
from qwen.agent import check_citations
from qwen.llm import LLMError
from qwen.prompts import render_prompt

PART_SIZE = 8  # chunks per part: about 1,600 tokens, so it fits in Qwen's 4,096
MAX_NOTES = 6000  # characters of notes per final call
LENGTHS = {"Short summary": "in 5 to 8 sentences", "Key points": "as 5 to 7 bullet points"}


def join_notes(notes, llm, length):
    """Merge notes. If they are too long for one call, merge them in groups first."""
    while len(notes) > 1 and sum(map(len, notes)) > MAX_NOTES:
        groups, size = [[]], 0
        for note in notes:
            if groups[-1] and size + len(note) > MAX_NOTES:
                groups.append([])
                size = 0
            groups[-1].append(note)
            size += len(note)
        if len(groups) >= len(notes):
            break  # cannot get shorter
        # keep one main fact per note, so the later parts are not squeezed out
        notes = [_final(group, llm, f"as {len(group)} bullet points, one per part") for group in groups]
    return _final(notes, llm, length)


def _final(notes, llm, length):
    """One Qwen call. Each note is labelled "Part i of n" so Qwen covers all of them."""
    labelled = "\n\n".join(f"Part {i} of {len(notes)}:\n{note}" for i, note in enumerate(notes, start=1))
    prompt = render_prompt("summary_final_v2", notes=labelled, length=length, count=str(len(notes)))
    return llm.generate(prompt, max_tokens=600).text


def format_part(chunks):
    """Chunk text with its page at the start AND the end, so Qwen does not mix up pages."""
    return "\n\n".join(f"[p. {c['pdf_page_index']}]\n{c['text'].strip()}\n(end of p. {c['pdf_page_index']})"
                       for c in chunks)


def summarize(chunks, llm, length="in 5 to 8 sentences", on_progress=lambda share: None):
    """Summary of ALL chunks (not only the search results). Returns "" if there is no text."""
    chunks = [c for c in chunks if c["text"].strip()]
    if not chunks:
        return ""  # nothing to summarize: do not call Qwen
    parts = [chunks[i:i + PART_SIZE] for i in range(0, len(chunks), PART_SIZE)]
    notes = []
    for number, part in enumerate(parts, start=1):
        prompt = render_prompt("summary_part_v1", context=format_part(part))
        notes.append(llm.generate(prompt, max_tokens=300).text)
        on_progress(number / len(parts))
    text = join_notes(notes, llm, length)
    pages = {int(c["pdf_page_index"]) for c in chunks}
    return check_citations(text, pages)[0]  # removes pages that do not exist


def show(document, llm, retriever):
    import streamlit as st  # imported here because the GitHub checks do not install it

    from ui import orbix_ui as ox
    st.title("Summary")
    st.caption("Reads every page, so long PDFs take a minute or two.")
    kind = st.radio("Type", list(LENGTHS), horizontal=True)
    saved = st.session_state.setdefault("summaries", {})
    key = (document.doc_id, kind)
    if st.button("Make summary", type="primary"):
        bar = st.progress(0.0, "Reading the document...")
        try:
            saved[key] = summarize(document.chunks, llm, LENGTHS[kind], bar.progress)
        except LLMError as exc:
            ox.notice("error", "summary", f"Qwen could not finish ({exc.kind}).",
                      "Check that Ollama is running, then try again.")
        bar.empty()
    if key in saved:
        if saved[key]:
            ox.answer(saved[key], f"summary-{kind}")
        else:
            ox.notice("info", "summary-empty", "No readable text was found in this document.")
    if saved.get(key):  # save buttons (features/export.py)
        name = st.session_state.get("file_name") or "document"
        export.download_buttons(export.summary_markdown(saved[key], kind, name), export.file_stem(name, "summary"))
