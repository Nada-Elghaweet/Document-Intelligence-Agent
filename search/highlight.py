"""Show where an answer comes from: draw the cited PDF page with the text marked in yellow.

1. find_passage():   pick the sentences of the retrieved chunks that match the answer best.
2. highlight_page(): find that text on the PDF page and draw yellow boxes on it.
"""

from __future__ import annotations

import re
import unicodedata

import pypdfium2 as pdfium
from PIL import Image, ImageDraw

from qwen.agent import AgentResult, parse_citations

SCALE = 2                       # 2 = sharp enough to read, still fast to draw
YELLOW = (255, 220, 0, 90)
KEEP = 0.4                      # extra sentences must score at least 40% of the best one

# Common words say nothing about where the answer is.
STOP_WORDS = set(re.findall(r"\w+", """
    a an and any are as at be been both by can could did do does each for from had has have how if
    in into is it its may more most no not of on only or other should so such than that the their
    them then there these they this those to used uses using was were what when where which while
    who why will with would you your"""))


def find_passage(result: AgentResult, page: int) -> tuple[list[str], bool]:
    """Text to mark on one cited page. Returns (texts, exact).

    ``exact`` is False when no sentence matches the answer. Then the text is the whole
    best chunk of that page.
    """
    chunks = [c for c in result.retrieved if int(c["pdf_page_index"]) == page]
    if not chunks:
        return [], False
    sentences = list(dict.fromkeys(s for c in chunks for s in _sentences(c["text"])))
    words = {s: _words(s) for s in sentences}
    question = _words(result.standalone_question)

    marked = []
    for claim in _claims(result.answer, page):
        # An answer like "No." has no words to search for, so use the question.
        missing = _words(claim) or question
        size, best = len(missing), 0
        # Take the best sentence, then more sentences for the parts it does not cover
        # (an answer can list things that are in different bullet points).
        while missing:
            scores = {s: _score(words[s], missing, question, words) for s in sentences}
            sentence = max(scores, key=scores.get)
            shared = words[sentence] & missing
            # One shared word can be luck, unless it is most of a short answer like "Ollama."
            if not best and len(shared) < 2 and 2 * len(shared) < size:
                break
            best = best or scores[sentence]
            if not shared or scores[sentence] < KEEP * best:
                break
            marked.append(sentence)
            missing = missing - shared
    if marked:
        return [s for s in sentences if s in marked], True
    return [max(chunks, key=lambda c: c["score"])["text"]], False


def highlight_page(pdf_bytes: bytes, page_number: int, texts: list[str]) -> tuple[Image.Image, int]:
    """Return (page image, number of texts found). ``page_number`` starts at 1."""
    pdf = pdfium.PdfDocument(pdf_bytes)
    try:
        page = pdf[page_number - 1]
        bitmap = page.render(scale=SCALE)
        image = bitmap.to_pil().convert("RGBA")
        to_pixels = bitmap.get_posconv(page).to_bitmap  # also correct for rotated pages
        textpage = page.get_textpage()
        letters, positions = _page_letters(textpage)

        layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)
        found = 0
        for text in texts:
            wanted = _letters(text)
            start = letters.find(wanted) if wanted else -1
            if start < 0:
                continue
            found += 1
            first, last = positions[start], positions[start + len(wanted) - 1]
            for i in range(textpage.count_rects(first, last - first + 1)):
                left, bottom, right, top = textpage.get_rect(i)
                (x0, y0), (x1, y1) = to_pixels(left, top), to_pixels(right, bottom)
                draw.rectangle([min(x0, x1) - 2, min(y0, y1) - 2, max(x0, x1) + 2, max(y0, y1) + 2],
                               fill=YELLOW)
        return Image.alpha_composite(image, layer).convert("RGB"), found
    finally:
        pdf.close()


def show(result: AgentResult, document, number: int) -> None:
    """A switch under an answer that shows the cited pages. ``number`` keeps switches apart."""
    import streamlit as st  # imported here because the GitHub checks do not install it

    if not result.citations or document is None or not document.pdf_bytes:
        return
    if not st.toggle("Show on the PDF page", key=f"highlight_{number}"):
        return
    for page in result.citations:
        texts, exact = find_passage(result, page)
        image, found = highlight_page(document.pdf_bytes, page, texts)
        if not found:
            note = "The text could not be marked here. The page may be a scan."
        elif exact:
            note = "Yellow = the text that best matches the answer."
        else:
            note = "No close match, so the whole excerpt is yellow."
        st.image(image, caption=f"Page {page}. {note}")


def _claims(answer: str, page: int) -> list[str]:
    """The sentences of the answer that cite this page."""
    # "It is fast. [p. 2]" -> "It is fast [p. 2]." so the citation stays with its sentence.
    text = re.sub(r"([.!?])\s*((?:\[\s*pp?\.[^\]]*\]\s*)+)", r" \2\1 ", answer)
    return [s for s in _sentences(text) if page in parse_citations(s)] or [answer]


def _sentences(text: str) -> list[str]:
    # Not after "p." because of citations such as [p. 2].
    return [s.strip() for s in re.split(r"\n+|(?<=[.!?])(?<!\bp\.)(?<!\bpp\.)\s+", text) if s.strip()]


def _words(text: str) -> set[str]:
    text = re.sub(r"\[\s*pp?\.[^\]]*\]", " ", unicodedata.normalize("NFKC", text).lower())
    words = re.findall(r"\w+(?:\.\d+)?", text)
    # Drop a plural "s", so "chunk" matches "chunks".
    return {w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w
            for w in words if w not in STOP_WORDS}


def _score(sentence: set[str], answer: set[str], question: set[str],
           words: dict[str, set[str]]) -> float:
    """How well a sentence matches. Words of the answer count double. Rare words count more
    than words that are in many sentences."""
    def total(shared: set[str]) -> float:
        return sum(1 / sum(word in other for other in words.values()) for word in shared)

    if not sentence & answer:  # the question alone is not enough: it does not hold the answer
        return 0
    return 2 * total(sentence & answer) + total((sentence & question) - answer)


def _letters(text: str) -> str:
    """Only letters and digits. The chunk text was cleaned, so spaces, line breaks and
    hyphens can be different from the PDF, but the letters and digits are the same."""
    return "".join(c for c in unicodedata.normalize("NFKC", text).lower() if c.isalnum())


def _page_letters(textpage) -> tuple[str, list[int]]:
    """The page's letters and digits, and the PDF position of each one."""
    letters, positions = [], []
    for i in range(textpage.count_chars()):
        for letter in _letters(chr(pdfium.raw.FPDFText_GetUnicode(textpage, i))):
            letters.append(letter)
            positions.append(i)
    return "".join(letters), positions
