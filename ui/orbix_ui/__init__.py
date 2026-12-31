"""ORBIX interface pieces for Streamlit.

Call setup() once at the top of the app, then use the functions below.
Text from the PDF, the model and the user is always escaped before it is drawn.
"""

from __future__ import annotations

import base64
import html
import re
from pathlib import Path

import streamlit as st

_HERE = Path(__file__).parent
_ASSETS = _HERE.parent / "assets"
_CITATION = re.compile(r"\[p\. ?(\d+)\]")

_ORBIT = (
    '<svg viewBox="0 0 40 40" aria-hidden="true">'
    '<circle cx="20" cy="20" r="15.5" fill="none" stroke="var(--ox-line)" stroke-width="3"/>'
    '<path d="M15 12.5h6.5l4 4V27.5H15z" fill="var(--ox-ink)"/>'
    '<g class="dot"><circle cx="20" cy="4.5" r="4.5" fill="#FFD84D" stroke="var(--ox-ink)" stroke-width="2"/></g>'
    "</svg>"
)

# Answers draw their citations as real buttons. This needs Streamlit 1.51 or newer.
# On older versions answer() shows the pages as buttons under the text instead.
_ANSWER_CSS = """
:host, .a { font-family: var(--st-font); color: var(--st-text-color); }
.a { font-size: 1.12rem; line-height: 1.65; max-width: 62ch; }
.a.quoted { font-family: Literata, Georgia, serif; }
.a p { margin: 0 0 .6em; } .a ul { margin: 0; padding-left: 1.2em; } .a li { margin-bottom: .55em; }
button { font: 600 .94em var(--st-font); border: 0; border-radius: 4px; padding: 1px 6px; margin: 0 1px;
  background: #FFE68A; color: #14272B; cursor: pointer; white-space: nowrap; }
button:hover { background: #FFD84D; }
button[aria-pressed=true] { box-shadow: inset 0 0 0 2px #14272B; }
button:focus-visible { outline: 3px solid var(--st-primary-color); outline-offset: 2px; }
"""
_ANSWER_JS = r"""
export default function ({ parentElement, data, setTriggerValue }) {
  const root = parentElement.querySelector(".a");
  root.replaceChildren();
  root.classList.toggle("quoted", data.quoted);
  let list = null;
  for (const line of data.text.split("\n")) {
    if (!line.trim()) continue;
    const bullet = /^\s*[-*\u2022]\s+/.test(line);
    if (bullet && !list) { list = document.createElement("ul"); root.append(list); }
    if (!bullet) list = null;
    const row = document.createElement(bullet ? "li" : "p");
    for (const part of line.replace(/^\s*[-*\u2022]\s+/, "").split(/(\[p\. ?\d+\])/)) {
      const m = part.match(/^\[p\. ?(\d+)\]$/);
      if (!m) { row.append(part); continue; }
      const b = document.createElement("button");
      b.textContent = `[p. ${m[1]}]`;
      b.setAttribute("aria-label", `Show page ${m[1]}`);
      b.setAttribute("aria-pressed", String(Number(m[1]) === data.selected));
      b.onclick = () => setTriggerValue("page", Number(m[1]));
      row.append(b);
    }
    (bullet ? list : root).append(row);
  }
}
"""

# Read page: the page text with a small bar that appears under the selected words.
# isolate_styles=False, so style.css applies and the browser can read the selection.
_SELECT_HTML = """<div class="ox-page ox-select"><p class="ox-doc"></p><p class="ox-soft ox-number"></p>
<div class="ox-buddy-bar" role="toolbar" aria-label="ORBIX" hidden></div></div>"""
_SELECT_JS = r"""
export default function ({ parentElement, data, setTriggerValue }) {
  const root = parentElement.querySelector(".ox-select");
  const words = root.querySelector(".ox-doc"), bar = root.querySelector(".ox-buddy-bar");
  if (words.textContent !== data.text) words.textContent = data.text;
  root.querySelector(".ox-number").textContent = data.number;
  let text = "", pressing = false;

  const icon = document.createElement("img");
  icon.src = data.icon; icon.alt = "";
  const note = document.createElement("span");
  note.textContent = "Select a shorter part";
  const buttons = Object.entries(data.actions).map(([action, label]) => {
    const b = document.createElement("button");
    b.type = "button"; b.textContent = label;
    b.onclick = () => {
      setTriggerValue("pick", { action, text });
      // On a phone the panel is under the page, so scroll to it only when it is out of view.
      const panel = document.querySelector(".st-key-ox-buddy");
      if (panel?.getBoundingClientRect().top > window.innerHeight - 80) panel.scrollIntoView();
    };
    return b;
  });
  bar.replaceChildren(icon, note, ...buttons);

  function update() {
    const selection = document.getSelection();
    bar.hidden = true;
    if (pressing || !selection.rangeCount || selection.isCollapsed) return;
    const range = selection.getRangeAt(0).cloneRange();
    if (!range.intersectsNode(words)) return;
    // Keep only the part inside the page text.
    if (!words.contains(range.startContainer)) range.setStart(words, 0);
    if (!words.contains(range.endContainer)) range.setEnd(words, words.childNodes.length);
    text = range.toString().trim();
    if (!text) return;
    const tooLong = text.length > data.max;
    note.hidden = !tooLong;
    buttons.forEach((b) => { b.hidden = tooLong; });
    bar.hidden = false;
    const box = root.getBoundingClientRect(), end = [...range.getClientRects()].at(-1);
    const top = Math.min(end.bottom + 8, window.innerHeight - bar.offsetHeight - 12);
    bar.style.top = `${Math.max(top - box.top, 0)}px`;
    bar.style.left = `${Math.max(Math.min(end.right - box.left - 40, box.width - bar.offsetWidth - 8), 8)}px`;
  }

  // This function runs again on every rerun, so drop the listeners of the last run first.
  root.oxStop?.abort();
  const stop = root.oxStop = new AbortController(), on = { signal: stop.signal };
  bar.addEventListener("pointerdown", (e) => e.stopPropagation(), on);
  bar.addEventListener("mousedown", (e) => e.preventDefault(), on);  // keep the text selected
  document.addEventListener("pointerdown", () => { pressing = true; }, on);
  for (const name of ["pointerup", "pointercancel"])
    document.addEventListener(name, () => { pressing = false; setTimeout(update); }, on);
  document.addEventListener("selectionchange", update, on);
  update();
  return () => stop.abort();
}
"""

_answer_component = None
_select_component = None


def setup() -> None:
    """Page settings, CSS and logo. Call once, before any other Streamlit call."""
    global _answer_component, _select_component
    st.set_page_config(page_title="ORBIX", page_icon=str(_ASSETS / "orbix-mark.svg"), layout="wide")
    st.html(f"<style>{(_HERE / 'style.css').read_text(encoding='utf-8')}</style>")
    dark = getattr(getattr(st, "context", None), "theme", None)
    name = "dark" if dark is not None and dark.type == "dark" else "light"
    st.logo(str(_ASSETS / f"orbix-logo-{name}.svg"), icon_image=str(_ASSETS / "orbix-mark.svg"), size="large")
    v2 = getattr(st.components, "v2", None)
    if v2 is not None:
        _answer_component = v2.component(
            "orbix_answer", html='<div class="a"></div>', css=_ANSWER_CSS, js=_ANSWER_JS
        )
        _select_component = v2.component(
            "orbix_select", html=_SELECT_HTML, js=_SELECT_JS, isolate_styles=False
        )


def _html(body: str) -> None:
    st.html(body)


def _marked(text: str, highlight: str = "") -> str:
    """Escape PDF text and highlight one passage in it."""
    if highlight and highlight in text:
        before, after = text.split(highlight, 1)
        return f"{html.escape(before)}<mark>{html.escape(highlight)}</mark>{html.escape(after)}"
    return html.escape(text)


# ---------- Sidebar ----------

def document_card(name: str, pages: int, warnings: list[str] | None = None) -> None:
    _html(f'<p class="ox-doc">{html.escape(name)}</p><p class="ox-soft">{pages} pages ready</p>')
    if warnings:
        with st.expander(f"Warnings ({len(warnings)})", icon=":material/warning:"):
            for warning in warnings:
                st.text(warning)


def mode_status(qwen: bool, reachable: bool) -> None:
    """Show under the mode choice, so the mode and Ollama's state are always visible."""
    if not qwen:
        _html('<p class="ox-soft">Quotes the closest text. Ollama is not needed.</p>')
    elif reachable:
        _html('<p class="ox-good">✓ Ollama connected</p>')
    else:
        _html('<p class="ox-bad">✕ Ollama not reachable</p>'
              '<p class="ox-soft">Start Ollama to get answers.</p>')


def privacy_badge() -> None:
    st.markdown(":material/lock: **Runs locally**  \nYour PDF stays on this computer")


# ---------- Notices ----------

def notice(kind: str, key: str, title: str, body: str = "") -> None:
    """kind: 'info', 'search', 'error' or 'demo'."""
    icon = {"search": "search", "info": "info", "error": "error", "demo": "format_quote"}[kind]
    with st.container(key=f"ox-note-{kind}-{key}", gap="small"):
        st.markdown(f":material/{icon}: **{title}**")
        if body:
            st.markdown(body)


def demo_banner() -> None:
    notice("demo", "banner", "Demo mode", "Answers quote the closest text. They are not real AI answers.")


def not_found(key: str, pages: list[int]) -> None:
    near = f"Closest pages: {', '.join(map(str, pages))}.  \n" if pages else ""
    notice("search", key, "I couldn't find this in the document.",
           near + "Try a specific question using words from the document.")


def citation_warning(key: str) -> None:
    notice("info", key, "Some citations are missing or were removed.", "Check the evidence before you rely on this answer.")


def model_error(key: str) -> None:
    notice("error", key, "Qwen could not answer.", "Check that Ollama is running, then ask again. "
           "This does not mean the answer is missing from the PDF.")


def needs_qwen(key: str) -> None:
    notice("info", key, "This page needs Qwen.", "The app was started in Demo mode, which has no AI.")


def thinking(label: str = "Searching the document...") -> None:
    """Draw inside st.empty(), then replace it with the answer."""
    # st.html removes SVG, so this one uses st.markdown.
    st.markdown(f'<div class="ox-orbit" role="status">{_ORBIT}<span>{html.escape(label)}</span></div>',
                unsafe_allow_html=True)


# ---------- Chat ----------

def question(text: str, key: str) -> None:
    with st.container(key=f"ox-q-{key}"):
        st.text(text)


def cited_pages(text: str) -> list[int]:
    return list(dict.fromkeys(int(n) for n in _CITATION.findall(text)))


def answer(text: str, key: str, selected: int | None = None, quoted: bool = False) -> int | None:
    """Draw an answer. Returns the page number when the user presses a citation.

    quoted=True sets the text in the PDF serif. Use it for Demo mode, which only quotes.
    """
    if _answer_component is not None:
        result = _answer_component(data={"text": text, "selected": selected, "quoted": quoted},
                                   key=f"ox-a-{key}", on_page_change=lambda: None)
        return result.page
    safe = _CITATION.sub(r'<span class="ox-cite">[p. \1]</span>', html.escape(text))
    _html(f'<div class="{"ox-doc" if quoted else ""}">{safe}</div>')
    picked = None
    with st.container(horizontal=True):
        for page in cited_pages(text):
            if st.button(f"Show p. {page}", key=f"ox-a-{key}-{page}"):
                picked = page
    return picked


def evidence_panel(excerpts: list[dict], selected: int | None, page_image: bytes | None = None,
                   empty: str = "The pages behind each answer appear here.") -> None:
    """excerpts: [{'page': 41, 'score': 0.71, 'text': '...'}], best match first.

    page_image is the slot for the planned feature: pass a picture of the page
    with the passage highlighted, and it takes the place of the text.
    """
    with st.container(key="ox-evidence"):
        if not excerpts:
            st.markdown("**Evidence**")
            _html(f'<p class="ox-soft">{html.escape(empty)}</p>')
            return
        on_page = [e for e in excerpts if e["page"] == selected] or excerpts[:1]
        top = on_page[0]
        st.markdown(f"#### Evidence, page {top['page']}")
        if page_image:
            st.image(page_image, caption=f"Page {top['page']}", width="stretch")
        else:
            _html(f'<div class="ox-page"><p class="ox-doc"><mark>{html.escape(top["text"])}</mark></p></div>')
        with st.expander(f"Evidence ({len(excerpts)} excerpts)", expanded=False):
            for e in excerpts:
                st.markdown(f"**Page {e['page']}** (score {e['score']:.2f})")
                _html(f'<p class="ox-doc">{html.escape(e["text"])}</p>')


# ---------- Study ----------

def quiz_item(number: int, item: dict, key: str) -> None:
    """item: {'question', 'options', 'answer', 'why', 'page'}. The answer shows only after a pick."""
    store = f"ox-picked-{key}"
    widget = f"ox-quiz-{key}"

    def save() -> None:
        st.session_state[store] = st.session_state[widget]

    picked = st.session_state.get(store)
    _html(f'<h5 class="ox-quiz">{number}. {html.escape(item["question"])}</h5>')
    if picked is None:
        st.radio(item["question"], item["options"], index=None, key=widget,
                 on_change=save, label_visibility="collapsed")
        return
    rows = ""
    for option in item["options"]:
        right, mine = option == item["answer"], option == picked
        sign = "✓" if right else "✕" if mine else ""
        note = " (your answer)" if mine else ""
        kind = "ox-good" if right else "ox-bad" if mine else ""
        rows += f'<li class="{kind}"><span aria-hidden="true">{sign}</span>{html.escape(option)}{note}</li>'
    result = ('<p class="ox-good">✓ Correct</p>' if picked == item["answer"]
              else f'<p class="ox-bad">✕ Answer: {html.escape(item["answer"])}</p>')
    _html(f'<ul class="ox-options">{rows}</ul>{result}<p>{html.escape(item["why"])} '
          f'<span class="ox-cite">[p. {item["page"]}]</span></p>')


def flashcard(card: dict, key: str) -> None:
    """card: {'question', 'answer', 'page'}."""
    state = f"ox-card-open-{key}"
    is_open = st.session_state.get(state, False)
    with st.container(key=f"ox-card-{'back' if is_open else 'front'}-{key}"):
        _html(f'<p class="ox-soft">{html.escape(card["question"])}</p>' if is_open
              else f'<h4 class="ox-front">{html.escape(card["question"])}</h4>')
        if is_open:
            _html(f'<p style="font-size:1.2rem">{html.escape(card["answer"])} '
                  f'<span class="ox-cite">[p. {card["page"]}]</span></p>')
        if st.button("Show question" if is_open else "Show answer", key=f"ox-turn-{key}"):
            st.session_state[state] = not is_open
            st.rerun()


# ---------- Read ----------

def reading_page(number: int, text: str, highlight: str = "") -> None:
    _html(f'<div class="ox-page"><p class="ox-doc">{_marked(text, highlight)}</p>'
          f'<p class="ox-soft" style="text-align:center;margin-top:1.25rem">{number}</p></div>')


def _buddy_icon() -> str:
    svg = (_ASSETS / "orbix-student.svg").read_bytes()
    return "data:image/svg+xml;base64," + base64.b64encode(svg).decode()


def selectable_page(number: int, text: str, actions: dict[str, str], max_chars: int) -> dict | None:
    """A page the user can select text on. Returns {'action', 'text'} when a button is pressed."""
    if _select_component is None:  # old Streamlit: the paste box still works
        reading_page(number, text)
        return None
    return _select_component(
        data={"number": number, "text": text, "actions": actions, "max": max_chars, "icon": _buddy_icon()},
        key="ox-select", on_pick_change=lambda: None).pick


def buddy_panel():
    """The panel next to the page. Use it as: with buddy_panel(): ..."""
    panel = st.container(key="ox-buddy")
    with panel:
        _html(f'<div class="ox-buddy-title"><img src="{_buddy_icon()}" alt=""><strong>ORBIX</strong></div>')
    return panel


def buddy_hint() -> None:
    _html('<p class="ox-soft">Select text on the page, then press Explain, Summary or Quiz.</p>')


def buddy_quote(label: str, text: str, page: int) -> None:
    """What the answer is about: the button and the start of the selected text."""
    short = " ".join(text.split())
    short = short if len(short) <= 160 else short[:160].rstrip() + "…"
    _html(f'<p class="ox-soft">{html.escape(label)}, page {page}</p>'
          f'<p class="ox-doc ox-buddy-quote">{html.escape(short)}</p>')
