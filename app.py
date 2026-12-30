"""Streamlit app: upload a PDF and ask questions about it.

Run with: streamlit run app.py
"""

from __future__ import annotations

from uuid import uuid4

import streamlit as st

import explain
import export
import highlight
import pipeline
import study
import summarize
from agent import AgentResult, Turn
from config import AppConfig, index_settings, load_config
from feedback import FEEDBACK_FILE, feedback_record, load_feedback, save_feedback
from metrics import (
    ANSWERS_FILE,
    answer_record,
    append_jsonl,
    read_jsonl,
    summarize_answers,
)
from mlflow_log import LoggedLLM

DEMO, QWEN = "Demo (no AI)", "Qwen (Ollama)"
VIEWS = {"Summary": summarize.show, "Study": study.show, "Read": explain.show}
AVATARS = {"user": ":material/person:", "assistant": ":material/auto_stories:"}


@st.cache_resource(show_spinner="Loading the search model...")
def get_retriever(chroma_dir: str):
    # Imported here because it loads torch and chromadb, which is slow.
    from retrieval import Retriever

    return Retriever(chroma_dir)


def load_document(config: AppConfig) -> None:
    """Upload box. Ingests each new file once and starts a fresh chat for it."""
    upload = st.file_uploader("Upload a PDF", type="pdf")
    file_id = upload.file_id if upload else None
    if file_id != st.session_state.get("file_id"):
        st.session_state.update(file_id=file_id, document=None, upload_error=None, chat=[],
                                file_name=upload.name if upload else None)
        if upload:
            try:
                retriever = get_retriever(str(config.chroma_dir))
                with st.spinner("Reading the PDF..."):
                    st.session_state.document = pipeline.ingest(upload.getvalue(), retriever, config)
            except pipeline.UploadError as exc:
                st.session_state.upload_error = str(exc)
            except Exception:
                # Allow a retry on the next rerun, and let Streamlit show the real error.
                st.session_state.file_id = None
                raise

    if st.session_state.get("upload_error"):
        st.error(st.session_state.upload_error)
    document = st.session_state.get("document")
    if document:
        st.success(f"{document.page_count} pages ready")
        if document.warnings:
            with st.expander(f"Warnings ({len(document.warnings)})"):
                for warning in document.warnings:
                    st.text(warning)


def show_settings(config: AppConfig) -> None:
    with st.expander("Settings"):
        settings = {
            "top_k": config.agent.top_k,
            "threshold": config.agent.threshold,
            "prompt": config.agent.qa_prompt,
            "model": config.model,
        }
        if st.session_state.get("document"):  # the search modules are already loaded
            settings |= index_settings()
        for name, value in settings.items():
            st.text(f"{name}: {value}")
        st.caption("Change these in config.yaml.")


def show_result(result: AgentResult, document=None, number=0) -> None:
    error = pipeline.error_message(result)
    if error:
        st.warning(error)
    # If the model failed, "not found" would be misleading: the retry never ran.
    if not (error and result.not_found):
        st.markdown(result.answer)
        if result.not_found:
            if result.closest_pages:
                st.caption("Closest pages: " + ", ".join(map(str, result.closest_pages)))
            st.caption("Try a specific question using words from the document.")
    if result.citation_check_failed:
        st.warning("Some citations are missing or were removed. Check the evidence below.")
    highlight.show(result, document, number)
    if result.retrieved:
        with st.expander(f"Evidence ({len(result.retrieved)} excerpts)"):
            for chunk in result.retrieved:
                st.markdown(f"**Page {chunk['pdf_page_index']}** (score {chunk['score']:.2f})")
                st.text(chunk["text"])


def show_feedback(answer_id: str, result: AgentResult, mode: str, config: AppConfig) -> None:
    """👍/👎 under an answer. Saves metadata only, never the question or answer."""
    key = f"feedback_{answer_id}"

    def save() -> None:
        if st.session_state[key] is not None:
            save_feedback(feedback_record(
                answer_id, st.session_state[key] == 1, result, mode="demo" if mode == DEMO else "qwen",
                model="demo" if mode == DEMO else config.model, qa_prompt=config.agent.qa_prompt))

    st.feedback("thumbs", key=key, on_change=save)


def show_stats() -> None:
    """Speed, not found, errors and ratings, from the saved metadata."""
    st.subheader("Stats")
    answers = read_jsonl(ANSWERS_FILE)
    mode = st.radio("Answers", ["All", "Qwen", "Demo"], horizontal=True)
    if mode != "All":
        answers = [a for a in answers if a["mode"] == mode.lower()]
    ids = {a["answer_id"] for a in answers}
    stats = summarize_answers(answers, [r for r in load_feedback(FEEDBACK_FILE) if r["answer_id"] in ids])
    if not stats["answers"]:
        st.info("No answers yet. Ask a question in Chat, then come back.")
        return

    def show(value, unit=""):
        return "–" if value is None else f"{value:.1f}{unit}" if isinstance(value, float) else f"{value}{unit}"

    row1, row2 = st.columns(3), st.columns(3)
    row1[0].metric("Answers", stats["answers"])
    row1[1].metric("Typical time", show(stats["median_s"], " s"), help="Median answer time")
    row1[2].metric("Slowest 5%", show(stats["p95_s"], " s"), help="95th percentile answer time")
    row2[0].metric("Not found", show(stats["not_found_pct"], "%"))
    row2[1].metric("Errors", show(stats["error_pct"], "%"))
    row2[2].metric("👍", show(stats["thumbs_up_pct"], "%"), help=f"Out of {stats['rated']} rated answers")
    if stats["errors_by_type"]:
        st.write("**Errors by type**")
        st.table({"Error": list(stats["errors_by_type"]), "Count": list(stats["errors_by_type"].values())})
    st.caption("Saved on this computer in the monitoring folder. These numbers hold no "
               "questions, answers or PDF text. With Qwen, each question and answer is also saved in MLflow "
               "on this computer, in the runs folder.")


def main() -> None:
    st.set_page_config(page_title="Document Intelligence Agent", page_icon="📄")
    config = load_config()
    st.session_state.setdefault("chat", [])

    with st.sidebar:
        load_document(config)
        mode = st.radio("Answers from", [DEMO, QWEN])
        view = st.radio("Page", ["Chat", *VIEWS, "Stats"])
        show_settings(config)
        if st.button("Clear chat"):
            st.session_state.chat = []

    st.title("📄 Document Intelligence Agent")
    st.caption("Ask questions about your PDF and get answers with page citations.")
    if mode == DEMO:
        st.info("Demo mode: answers quote the closest text. They are not real AI answers.")

    if view == "Stats":
        show_stats()
        return

    document = st.session_state.get("document")
    if not document:
        st.write("Upload a PDF in the sidebar to start.")
        return

    if view != "Chat":
        if mode == DEMO:
            st.warning("Choose Qwen (Ollama) in the sidebar to use this page.")
            return
        llm = LoggedLLM(pipeline.ollama_llm(config), view.lower())
        VIEWS[view](document, llm, get_retriever(str(config.chroma_dir)))
        return

    for number, (answer_id, question, result, answer_mode) in enumerate(st.session_state.chat):
        st.chat_message("user", avatar=AVATARS["user"]).text(question)
        with st.chat_message("assistant", avatar=AVATARS["assistant"]):
            show_result(result, document, number)
            show_feedback(answer_id, result, answer_mode, config)

    if st.session_state.chat:
        name = st.session_state.get("file_name") or "document"
        chat = [(q, r) for _, q, r, _ in st.session_state.chat]
        export.download_buttons(export.chat_markdown(chat, name), export.file_stem(name, "chat"))

    question = st.chat_input("Ask a question about the document")
    if question and question.strip():
        st.chat_message("user", avatar=AVATARS["user"]).text(question)
        # Failed, not-found and other-mode answers would only confuse the follow-up rewrite.
        history = [Turn(q, r.answer) for _, q, r, m in st.session_state.chat
                   if m == mode and not r.errors and not r.not_found]
        llm = pipeline.demo_llm() if mode == DEMO else LoggedLLM(pipeline.ollama_llm(config), "chat", question)
        with st.spinner("Searching the document..."):
            result = pipeline.ask(question, document, get_retriever(str(config.chroma_dir)),
                                  llm, config, history)
        answer_id = uuid4().hex
        append_jsonl(answer_record(answer_id, result, mode="demo" if mode == DEMO else "qwen",
                                   model="demo" if mode == DEMO else config.model,
                                   qa_prompt=config.agent.qa_prompt), ANSWERS_FILE)
        # Redraw so the new answer is shown by the loop above, with its feedback buttons.
        st.session_state.chat.append((answer_id, question, result, mode))
        st.rerun()


if __name__ == "__main__":
    main()
