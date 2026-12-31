"""Streamlit app (ORBIX): upload a PDF and ask questions about it.

Run with: streamlit run app.py
"""

from __future__ import annotations

import os
import urllib.request
from uuid import uuid4

import streamlit as st

import pipeline
from config import AppConfig, index_settings, load_config
from features import buddy, export, study, summarize
from qwen.agent import AgentResult, Turn
from search import highlight
from tracking.feedback import (
    FEEDBACK_FILE,
    feedback_record,
    load_feedback,
    save_feedback,
)
from tracking.metrics import (
    ANSWERS_FILE,
    answer_record,
    append_jsonl,
    read_jsonl,
    summarize_answers,
)
from tracking.mlflow_log import LoggedLLM
from ui import orbix_ui as ox

DEMO, QWEN = "Demo (no AI)", "Qwen (Ollama)"
VIEWS = {"Summary": summarize.show, "Study": study.show, "Read": buddy.show}
S = st.session_state


@st.cache_resource(show_spinner="Loading the search model...")
def get_retriever(chroma_dir: str):
    # Imported here because it loads torch and chromadb, which is slow.
    from search.retrieval import Retriever

    return Retriever(chroma_dir)


@st.cache_data(ttl=10, show_spinner=False)
def ollama_reachable(url: str) -> bool:
    """Quick check for the sidebar, so the user always sees if Ollama is up."""
    try:
        with urllib.request.urlopen(f"{url.rstrip('/')}/api/tags", timeout=1):
            return True
    except OSError:
        return False


def load_document(config: AppConfig) -> None:
    """Upload box. Ingests each new file once and starts a fresh chat for it."""
    upload = st.file_uploader("Upload a PDF", type="pdf")
    file_id = upload.file_id if upload else None
    if file_id != S.get("file_id"):
        S.update(file_id=file_id, file_name=upload.name if upload else "", document=None,
                 upload_error=None, chat=[], selected=None)
        if upload:
            try:
                retriever = get_retriever(str(config.chroma_dir))
                with st.spinner("Reading the PDF..."):
                    S.document = pipeline.ingest(upload.getvalue(), retriever, config)
            except pipeline.UploadError as exc:
                S.upload_error = str(exc)
            except Exception:
                # Allow a retry on the next rerun, and let Streamlit show the real error.
                S.file_id = None
                raise

    if S.get("upload_error"):
        ox.notice("error", "upload", "This PDF could not be read.", S.upload_error)
    document = S.get("document")
    if document:
        ox.document_card(S.get("file_name", ""), document.page_count, document.warnings)


def show_settings(config: AppConfig) -> None:
    with st.expander("Settings"):
        settings = {
            "top_k": config.agent.top_k,
            "threshold": config.agent.threshold,
            "prompt": config.agent.qa_prompt,
            "model": config.model,
        }
        if S.get("document"):  # the search modules are already loaded
            settings |= index_settings()
        st.text("\n".join(f"{name} = {value}" for name, value in settings.items()))
        st.caption("Change these in config.yaml.")


def excerpts(result: AgentResult) -> list[dict]:
    return [{"page": int(c["pdf_page_index"]), "score": c["score"], "text": c["text"]}
            for c in result.retrieved]


def show_result(result: AgentResult, answer_id: str, mode: str) -> None:
    """One answer, with its notices. A pressed [p. N] selects that page for the evidence panel."""
    error = pipeline.error_message(result)
    if error:
        if result.not_found:  # the model failed, so "not found" would be misleading
            ox.model_error(answer_id)
        else:
            ox.notice("error", answer_id, error)
    if not (error and result.not_found):
        if result.not_found:
            ox.not_found(answer_id, result.closest_pages)
        else:
            selected = S.selected[1] if S.get("selected") and S.selected[0] == answer_id else None
            page = ox.answer(result.answer, answer_id, selected, quoted=mode == DEMO)
            if page and page != selected:
                S.selected = (answer_id, page)
                st.rerun()
    if result.citation_check_failed:
        ox.citation_warning(answer_id)


def show_evidence(result: AgentResult | None, page: int | None, document) -> None:
    """Evidence panel. With "Show on the PDF page", the page picture is highlighted (search/highlight.py)."""
    if result is None:
        return ox.evidence_panel([], None)
    page = page or (result.citations[0] if result.citations else None)
    image = None
    if page in result.citations and document.pdf_bytes and st.toggle("Show on the PDF page", key="ox-highlight"):
        texts, exact = highlight.find_passage(result, page)
        image, found = highlight.highlight_page(document.pdf_bytes, page, texts)
        if not found:
            st.caption("The text could not be marked here. The page may be a scan.")
        elif exact:
            st.caption("Yellow = the text that best matches the answer.")
        else:
            st.caption("No close match, so the whole excerpt is yellow.")
    ox.evidence_panel(excerpts(result), page, page_image=image)


def show_feedback(answer_id: str, result: AgentResult, mode: str, config: AppConfig) -> None:
    """👍/👎 under an answer. Saves metadata only, never the question or answer."""
    key = f"feedback_{answer_id}"

    def save() -> None:
        if S[key] is not None:
            save_feedback(feedback_record(
                answer_id, S[key] == 1, result, mode="demo" if mode == DEMO else "qwen",
                model="demo" if mode == DEMO else config.model, qa_prompt=config.agent.qa_prompt))

    st.feedback("thumbs", key=key, on_change=save)


def chat_page() -> None:
    config, mode = S.config, S.mode
    if mode == DEMO:
        ox.demo_banner()
    document = S.get("document")
    if not document:
        st.title("Ask your PDF")
        st.write("Upload a PDF in the sidebar to start.")
        return

    left, right = st.columns([3, 2], gap="large")
    with left:
        if not S.chat:
            st.markdown("#### Ask a question about the document")
            st.caption("Answers come only from your PDF, with the page for each fact.")
        for answer_id, question, result, answer_mode in S.chat:
            ox.question(question, answer_id)
            show_result(result, answer_id, answer_mode)
            show_feedback(answer_id, result, answer_mode, config)
        if S.chat:  # save buttons (features/export.py)
            name = S.get("file_name") or "document"
            chat = [(q, r) for _, q, r, _ in S.chat]
            export.download_buttons(export.chat_markdown(chat, name), export.file_stem(name, "chat"))
    with right:
        shown = [(a, r) for a, _, r, _ in S.chat if r.retrieved]
        chosen = next(((a, r) for a, r in shown if S.get("selected") and S.selected[0] == a),
                      shown[-1] if shown else (None, None))
        page = S.selected[1] if S.get("selected") and S.selected[0] == chosen[0] else None
        show_evidence(chosen[1], page, document)

    question = st.chat_input("Ask a question about the document")
    if question and question.strip():
        with left:
            ox.question(question, "new")
            waiting = st.empty()
            with waiting:
                ox.thinking()
        # Failed, not-found and other-mode answers would only confuse the follow-up rewrite.
        history = [Turn(q, r.answer) for _, q, r, m in S.chat
                   if m == mode and not r.errors and not r.not_found]
        llm = pipeline.demo_llm() if mode == DEMO else LoggedLLM(pipeline.ollama_llm(config), "chat", question)
        result = pipeline.ask(question, document, get_retriever(str(config.chroma_dir)),
                              llm, config, history)
        answer_id = uuid4().hex
        append_jsonl(answer_record(answer_id, result, mode="demo" if mode == DEMO else "qwen",
                                   model="demo" if mode == DEMO else config.model,
                                   qa_prompt=config.agent.qa_prompt), ANSWERS_FILE)
        # Redraw so the new answer is shown by the loop above, with its feedback buttons.
        S.chat.append((answer_id, question, result, mode))
        S.selected = None
        st.rerun()


def tool_page(name: str):
    """Summary, Study and Read: they need a PDF and Qwen."""

    def page() -> None:
        document = S.get("document")
        if not document:
            st.title(name)
            st.write("Upload a PDF in the sidebar to start.")
            return
        if S.mode == DEMO:
            st.title(name)
            ox.needs_qwen(name.lower())
            return
        llm = LoggedLLM(pipeline.ollama_llm(S.config), name.lower())  # every call is saved in MLflow
        VIEWS[name](document, llm, get_retriever(str(S.config.chroma_dir)))

    page.__name__ = name.lower()  # Streamlit uses it for the page address
    return page


def stats_page() -> None:
    """Speed, not found, errors and ratings, from the saved metadata."""
    st.title("Stats")
    answers = read_jsonl(ANSWERS_FILE)
    mode = st.radio("Show", ["All", "Qwen", "Demo"], horizontal=True)
    if mode != "All":
        answers = [a for a in answers if a["mode"] == mode.lower()]
    ids = {a["answer_id"] for a in answers}
    stats = summarize_answers(answers, [r for r in load_feedback(FEEDBACK_FILE) if r["answer_id"] in ids])
    if not stats["answers"]:
        st.write("No answers yet. Ask a question in Chat, then come back.")
        return

    def show(value, unit=""):
        return "–" if value is None else f"{value:.1f}{unit}" if isinstance(value, float) else f"{value}{unit}"

    rows = [[("Answers", show(stats["answers"]), None),
             ("Typical time", show(stats["median_s"], " s"), "Median answer time"),
             ("Slowest 5%", show(stats["p95_s"], " s"), "95th percentile answer time")],
            [("Not found", show(stats["not_found_pct"], "%"), None),
             ("Errors", show(stats["error_pct"], "%"), None),
             ("Rated 👍", show(stats["thumbs_up_pct"], "%"), f"Out of {stats['rated']} rated answers")]]
    for row in rows:
        for column, (label, value, note) in zip(st.columns(3, gap="large"), row):
            with column:
                st.metric(label, value)
                if note:
                    st.caption(note)
    st.subheader("Answers by feature")
    st.table({"Feature": [name.capitalize() for name in stats["by_feature"]],
              "Count": list(stats["by_feature"].values())})
    if stats["errors_by_type"]:
        st.subheader("Errors by type")
        st.table({"Error": list(stats["errors_by_type"]), "Count": list(stats["errors_by_type"].values())})
    st.caption("Saved on this computer in the monitoring folder. These numbers hold no "
               "questions, answers or PDF text. With Qwen, each question and answer is also saved in MLflow "
               "on this computer, in the runs folder.")


def main() -> None:
    ox.setup()  # page settings, theme CSS and logo, in place of st.set_page_config
    S.config = load_config()
    S.setdefault("chat", [])
    S.setdefault("selected", None)  # (answer_id, page) of the pressed citation

    page = st.navigation([st.Page(chat_page, title="Chat", default=True),
                          *(st.Page(tool_page(name), title=name, url_path=name.lower()) for name in VIEWS),
                          st.Page(stats_page, title="Stats")], position="top")

    with st.sidebar:
        load_document(S.config)
        # Users always get Qwen. Demo is only for tests: set DEMO_MODE=1 before starting the app.
        S.mode = DEMO if os.environ.get("DEMO_MODE") == "1" else QWEN
        ox.mode_status(S.mode == QWEN, S.mode == QWEN and ollama_reachable(S.config.ollama_url))
        show_settings(S.config)
        if st.button("Clear chat"):
            S.chat, S.selected = [], None
        ox.privacy_badge()

    page.run()


if __name__ == "__main__":
    main()
