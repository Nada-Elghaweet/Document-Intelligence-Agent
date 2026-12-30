"""Save the chat, summary, quiz and flashcards as files (Markdown, PDF, CSV).

The files go straight to the user's browser as downloads. Nothing is saved on this computer.
The PDF uses reportlab's built-in fonts, which cannot draw Arabic or emoji (they show as boxes);
Markdown and CSV keep every character.
"""

from __future__ import annotations

import csv
import io
import re
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape

NOT_FOUND = "Not found in the document."


def _title(kind: str, file_name: str) -> list[str]:
    return [f"# {kind}: {file_name}", "", f"Saved on {date.today().isoformat()} from the Document Intelligence Agent.", ""]


def chat_markdown(chat, file_name: str) -> str:
    """``chat`` is a list of (question, result) pairs; ``result`` is an AgentResult."""
    lines = _title("Chat", file_name)
    for number, (question, result) in enumerate(chat, start=1):
        lines += [f"## {number}. {question.strip()}", ""]
        if result.not_found:
            closest = ", ".join(str(p) for p in result.closest_pages)
            lines.append(NOT_FOUND + (f" Closest pages: {closest}." if closest else ""))
        elif result.errors:
            lines.append("No answer: " + ", ".join(result.errors) + ".")
        else:
            lines.append(result.answer.strip())
            if result.citations:
                lines += ["", "Pages cited: " + ", ".join(str(p) for p in sorted(set(result.citations)))]
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def summary_markdown(text: str, kind: str, file_name: str) -> str:
    return "\n".join(_title(f"Summary ({kind})", file_name) + [text.strip()]) + "\n"


def study_markdown(items, kind: str, file_name: str) -> str:
    lines = _title("Quiz" if kind == "quiz" else "Flashcards", file_name)
    for number, item in enumerate(items, start=1):
        lines += [f"## {number}. {item['question']}", ""]
        if kind == "quiz":
            lines += [f"- {option}" for option in item["options"]] + [""]
        lines.append(f"Answer: {item['answer']} [p. {item['page']}]")
        if item.get("explanation"):
            lines.append(f"Why: {item['explanation']}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def study_csv(items, kind: str) -> bytes:
    """One row per card or question. UTF-8 with a BOM, so Excel shows every character."""
    out = io.StringIO()
    writer = csv.writer(out)
    if kind == "quiz":
        writer.writerow(["question", "option_1", "option_2", "option_3", "option_4", "answer", "explanation", "page"])
        for item in items:
            options = (list(item["options"]) + [""] * 4)[:4]
            writer.writerow([item["question"], *options, item["answer"], item.get("explanation", ""), item["page"]])
    else:
        writer.writerow(["question", "answer", "page"])
        for item in items:
            writer.writerow([item["question"], item["answer"], item["page"]])
    return out.getvalue().encode("utf-8-sig")


def markdown_pdf(markdown: str) -> bytes:
    """A simple PDF of the Markdown made by this module: headings, bullets and paragraphs."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    styles = getSampleStyleSheet()
    story = []
    for line in markdown.splitlines():
        if not line.strip():
            story.append(Spacer(1, 6))
            continue
        match = re.match(r"(#+) (.*)", line)
        if match:
            style = styles["Title"] if len(match.group(1)) == 1 else styles["Heading3"]
            story.append(Paragraph(escape(match.group(2)), style))
        elif line.startswith("- "):
            story.append(Paragraph(escape(line[2:]), styles["Normal"], bulletText="•"))
        else:
            story.append(Paragraph(escape(line), styles["Normal"]))
    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=A4, title="Document Intelligence Agent").build(story)
    return out.getvalue()


def file_stem(file_name: str, kind: str) -> str:
    stem = re.sub(r"[^\w-]+", "_", Path(file_name).stem).strip("_") or "document"
    return f"{stem}_{kind}"


def download_buttons(markdown: str, stem: str, csv_bytes: bytes | None = None, key: str = "") -> None:
    """Streamlit buttons to save as Markdown and PDF (and CSV when given)."""
    import streamlit as st  # imported here because the GitHub checks do not install it

    columns = st.columns(3 if csv_bytes is not None else 2)
    columns[0].download_button("Save as Markdown", markdown.encode("utf-8"), f"{stem}.md",
                               "text/markdown", key=f"md_{key}{stem}")
    columns[1].download_button("Save as PDF", markdown_pdf(markdown), f"{stem}.pdf",
                               "application/pdf", key=f"pdf_{key}{stem}")
    if csv_bytes is not None:
        columns[2].download_button("Save as CSV", csv_bytes, f"{stem}.csv", "text/csv", key=f"csv_{key}{stem}")
