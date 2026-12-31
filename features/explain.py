"""Explain text that the user picked from a page. The Read page itself is in features/buddy.py."""

from qwen.agent import _format_context, check_citations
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
