# Test results: search (MiniLM and BM25) and Qwen answers

Date: 30 December 2026

We asked the same questions with two kinds of search:

- **MiniLM:** finds text with a similar meaning (`all-MiniLM-L6-v2` with ChromaDB).
- **BM25:** finds text with the same words (`search/bm25.py`).

## Test 1: 23 questions on 2 short PDFs

| Score (top 5 results) | MiniLM | BM25 |
|---|---|---|
| Page Recall@5 | 1.00 (23 of 23) | 0.96 (22 of 23) |
| Evidence Recall@5 | 1.00 (23 of 23) | 0.91 (21 of 23) |
| Evidence MRR@5 | 0.88 | 0.81 |

- **Page Recall@5:** how often the right page is in the top 5.
- **Evidence Recall@5:** how often the right text is in the top 5.
- **MRR@5:** how high the right text is in the list. 1.00 means always first.

MiniLM scored higher than BM25 on all three scores.

**Limit:** this is a small test, with 23 questions on two PDFs of 5 pages each.

## Test 2: 71 questions on 16 longer PDFs

The questions are in `samples/public_questions.json`. They use research papers (Qasper) and contracts (CUAD), from 2 to 11 pages each.

| Score (top 5 results) | MiniLM | BM25 |
|---|---|---|
| Page Recall@5 | 0.80 (57 of 71) | 0.92 (65 of 71) |
| Evidence Recall@5 | 0.66 (47 of 71) | 0.80 (57 of 71) |
| Evidence MRR@5 | 0.53 | 0.62 |

BM25 scored higher than MiniLM on all three scores here. So neither search is always the best, and using both together is a good next step.

## Qwen answer test

`qwen3:4b-instruct` with MiniLM search and threshold 0.20.

| Score | Test 1 (28 questions) | Test 2 (80 questions) |
|---|---|---|
| Correct answers | 91% (21 of 23) | 73% (52 of 71) |
| Correct "not found" | 100% (5 of 5) | 100% (9 of 9) |
| Wrong "not found" | 9% (2 of 23) | 15% (11 of 71) |
| Right page cited | 100% (21 of 21) | 78% (47 of 60) |
| Time per answer (median) | 1.0 s | 1.2 s |
| Time per answer (p95) | 3.1 s | 3.6 s |
| Speed | 45 tokens/s | 45 tokens/s |

Laptop: Intel Core 7 240H, NVIDIA RTX 3050.

**Limit:** answers are marked automatically. An answer counts as correct when it has at least half of the words of the expected answer, so some marks can be wrong (for example, "60 days" can pass for "30 days"). The answers have not been checked by hand yet.

## Bigger test: 500 questions

`samples/questions_500.json` has 500 questions on 108 PDFs (2 to 64 pages). 443 have an answer in the PDF and 57 do not. It includes the 80 questions of test 2.

| Score (top 5 results, 443 questions) | MiniLM | BM25 |
|---|---|---|
| Page Recall@5 | 0.86 (382 of 443) | 0.92 (407 of 443) |
| Evidence Recall@5 | 0.78 (346 of 443) | 0.86 (382 of 443) |
| Evidence MRR@5 | 0.63 | 0.71 |

BM25 scored higher than MiniLM on all three scores.

Answers from `qwen3:4b-instruct` with MiniLM search and threshold 0.20:

| Score | Result |
|---|---|
| Correct answers | 80% (353 of 443) |
| Correct "not found" | 100% (57 of 57) |
| Wrong "not found" | 14% (61 of 443) |
| Right page cited | 89% (339 of 382) |
| Time per answer (median) | 1.5 s |
| Time per answer (p95) | 4.9 s |
| Speed | 43 tokens/s |

These answers are also marked automatically. The laptop was in use during this test, so the times can be a little slower than normal.

Where the questions and PDFs come from: `samples/public/SOURCES.md`.

## Final answer test (Task 5)

`qwen3:4b-instruct` with MiniLM search.

**Step 1: choose the threshold.** We tried 8 thresholds on the 45 questions in `samples/questions_dev.json`.

| Threshold | Correct answers | Correct "not found" | Wrong "not found" |
|---|---|---|---|
| 0.15 | 76% | 100% | 18% |
| **0.20** | **76%** | **100%** | **18%** |
| 0.25 | 76% | 100% | 18% |
| 0.30 | 71% | 100% | 24% |
| 0.35 | 71% | 100% | 26% |
| 0.40 | 74% | 100% | 24% |
| 0.45 | 55% | 100% | 45% |
| 0.50 | 39% | 100% | 61% |

0.15, 0.20 and 0.25 have the same scores, so we took the middle one: **0.20**. The app already uses it.

**Step 2: the final test.** We ran the 88 questions in `samples/questions_test.json` once with 0.20.

| Score | Result |
|---|---|
| Correct answers | 79% (60 of 76) |
| Correct "not found" | 100% (12 of 12) |
| Wrong "not found" | 11% (8 of 76) |
| Right page cited | 87% (59 of 68) |
| Time per answer (median) | 1.2 s |
| Time per answer (p95) | 3.6 s |
| Speed | 45 tokens/s |

**Limit:** the two sets have different questions but use mostly the same PDFs. The answers are marked automatically.

**Step 3: check by hand.** `evaluation/review/answers_manar.xlsx` and `evaluation/review/answers_maya.xlsx` have the same 30 answers from the final test, picked at random (26 with an answer in the PDF, 4 without). Each person scores alone: 1 = correct, 0 = wrong. The scores are not filled in yet.

## Settings

- Test 1 questions: the 23 questions in `samples/retrieval_questions.json` that have an answer in the PDF
- Test 1 PDFs: `samples/proposal_pages_7-11.pdf` and `samples/threads_pages_3-7.pdf`
- Chunk size: 200 tokens, with a target overlap of 40 tokens
- Results per question: 5
- BM25: k1 = 1.5, b = 0.75

## Run it again

Test 1:

```
python -m evaluation.evaluate_retrieval --run-dir runs/compare --search minilm
python -m evaluation.evaluate_retrieval --run-dir runs/compare --search bm25
python -m mlflow ui --backend-store-uri sqlite:///runs/mlflow.db
```

For the other tests, add `--questions samples/public_questions.json` or `--questions samples/questions_500.json`, and use a new `--run-dir`.

Then open `http://127.0.0.1:5000` and choose `pdf-retrieval`.
