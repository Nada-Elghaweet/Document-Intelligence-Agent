# Starter files: what they are and how to use them

These files are ready-made code for the parts of our app that are still missing.
Each folder is one task. You copy the files into the project, test them, and fix what is weak.

**Important:** the code was tested with a fake AI model, not with the real Qwen. You must test it before the demo.

The full steps are in the guide: https://claude.ai/artifact/6ErU5So62P5KE8UJtGQaxP

## Who uses which folder

- **Manar:** `0-shared-base` (first), `manar-explain`, `manar-bm25`
- **Maya:** `maya-summary`, `maya-study`
- **Areej:** `areej-highlight`, `areej-export`
- **Nada:** `nada-metrics`, `nada-checks`
- **Everyone:** `everyone-testing`

The names are a suggestion. You can swap tasks.

## How to use a folder

1. Wait until `0-shared-base` is in `main` on GitHub. All the new pages need it.
2. Get the newest code: `git checkout main`, then `git pull`.
3. Make your own branch, for example: `git checkout -b maya/summary`. A branch is your own copy of the code.
4. Open your folder here. Copy everything **inside** it into the project folder.
   Copy what is inside, not the folder itself. If Windows asks to replace files, say yes.
5. Areej and Nada (metrics): also add a few lines to `app.py`. The guide shows the lines and the place.
6. Run the app and try it: `.venv\Scripts\python -m streamlit run app.py`
7. Send your branch to GitHub, open a pull request, and ask Nada to merge it.

Don't copy all the folders at once. Do one task at a time.

## Three kinds of files

- **`.py` files** are the code.
- **`.txt` files in `prompts`** are the instructions we give to Qwen, in normal English. If Qwen's answers are weak, change these first.
- **Files in `tests`** check the code automatically. You don't open them. Run them with: `.venv\Scripts\python -m pytest -q tests`

---

## Manar

### Folder `0-shared-base` (do this first)

It prepares the app for all the new pages.

- `app.py`: the app's screen. This version adds a menu with Chat, Summary, Study and Read. It replaces the old file.
- `pipeline.py`: reads the PDF and answers questions. This version also remembers the PDF's text, because the new pages need it. It replaces the old file.
- `features/summarize.py`, `features/study.py`, `features/explain.py`: empty pages that say "Coming soon". Maya and Manar replace them later with the real ones.
- `tests/test_pipeline.py`: checks `pipeline.py`. It replaces the old file.

### Folder `manar-explain` (needs the GPU)

The user pastes text they don't understand, and Qwen explains it.

- `features/explain.py`: the **Read** page. It shows a page's text, takes the pasted text, and shows the explanation.
- `qwen/prompts/explain_v1.txt`: tells Qwen how to explain.
- `tests/test_explain.py`: checks `features/explain.py`.

**Use it:** open the app, choose Qwen, upload a PDF, open **Read**, paste some text, and click **Explain**.

### Folder `manar-bm25`

It compares our search with an older search that only matches words. The older one is called BM25.

- `search/bm25.py`: the older search.
- `evaluation/evaluate_retrieval.py`: tests how well the search finds the right page. No GPU needed. It replaces the old file, and adds a choice between the two searches.
- `evaluation/evaluate_answers.py`: tests Qwen's answers. Needs the GPU. It replaces the old file, and adds the same choice.
- `tests/test_bm25.py`: checks `search/bm25.py`.

**Use it:** run this once with `minilm` (our search) and once with `bm25`, then compare the numbers:

    .venv\Scripts\python -m evaluation.evaluate_retrieval --run-dir runs/compare --search minilm
    .venv\Scripts\python -m evaluation.evaluate_retrieval --run-dir runs/compare --search bm25

---

## Maya

### Folder `maya-summary` (needs the GPU)

It makes a short summary of the full PDF.

- `features/summarize.py`: the **Summary** page. It summarizes the PDF part by part, then joins the parts.
- `qwen/prompts/summary_part_v1.txt`: tells Qwen how to summarize one part.
- `qwen/prompts/summary_final_v1.txt`: tells Qwen how to join the parts into one summary.
- `tests/test_summarize.py`: checks `features/summarize.py`.

**Use it:** open the app, choose Qwen, upload a PDF, open **Summary**, and click **Make summary**.

### Folder `maya-study` (needs the GPU)

It makes quizzes and flashcards from the PDF, with page numbers.

- `features/study.py`: the **Study** page. It makes the questions and removes the bad ones.
- `qwen/prompts/quiz_v1.txt`: tells Qwen how to write a quiz question.
- `qwen/prompts/flashcard_v1.txt`: tells Qwen how to write a flashcard.
- `tests/test_study.py`: checks `features/study.py`.

**Use it:** open the app, choose Qwen, upload a PDF, open **Study**, and click **Create**.

---

## Areej

### Folder `areej-highlight` (no GPU needed)

It shows the PDF page with the answer's text marked in yellow.

- `search/highlight.py`: draws the page and the yellow marks.
- `tests/test_highlight.py`: checks `search/highlight.py`.

**Use it:** add the lines from the guide to `app.py`. Then ask a question in the app and open **Evidence**.

### Folder `areej-export` (no GPU needed)

It saves the chat, summary, quizzes and flashcards as files.

- `features/export.py`: makes the Markdown (simple text), PDF and CSV (table) files.
- `tests/test_export.py`: checks `features/export.py`.

**Use it:** add the lines from the guide to `app.py`. Then ask a question and click **Save chat (PDF)**.
After Maya's pages are merged, add the save buttons to `features/summarize.py` and `features/study.py` too.

---

## Nada

### Folder `nada-metrics`

It shows how fast the app is, how many errors it has, and the likes and dislikes.

- `tracking/metrics.py`: saves the time and errors of each Qwen answer. It does not save the question or the PDF's text.
- `pages/1_Metrics.py`: the page that shows these numbers. Keep it inside the `pages` folder, so the app finds it.

**Use it:** add the lines from the guide to `app.py`. Someone with a GPU asks some questions with Qwen, then opens **Metrics**.

### Folder `nada-checks` (no GPU needed)

It adds two automatic checks on GitHub.

- `.github/workflows/ci.yml`: tells GitHub what to check. The new checks build the app with Docker, and test the search. It replaces the old file.

**Use it:** copy it, push, and open a pull request. GitHub runs the checks by itself.
You may not see the `.github` folder, because some programs hide it.
These two checks have not run on GitHub yet, so they may need a small fix.

---

## Everyone

### Folder `everyone-testing`

These are small tools for testing. They are not part of the app. **One person** adds them to the project, and the others get them with `git pull`.

- `check_questions.py` (everyone): checks the test questions you wrote. It tells you if a page number or a text is wrong. No GPU needed.
- `evaluation/combine_questions.py` (one person): joins everyone's questions into two files, one for choosing settings and one for the final scores. No GPU needed.
- `evaluation/evaluate_extra.py` (Manar and Maya): runs two tests with Qwen. `no-pdf` asks Qwen the questions without the PDF. `followups` tests follow-up chats. Needs the GPU.
- `make_review_sheet.py` (Manar and Maya): puts Qwen's answers in a table for Excel, so you can check them by hand. No GPU needed.

**Example:**

    .venv\Scripts\python check_questions.py samples/questions_manar.json

The guide has the commands for the other three.
