# Search test results: MiniLM and BM25

Date: 30 December 2026

We asked the same questions with two kinds of search:

- **MiniLM:** finds text with a similar meaning (`all-MiniLM-L6-v2` with ChromaDB).
- **BM25:** finds text with the same words (`bm25.py`).

| Score (top 5 results) | MiniLM | BM25 |
|---|---|---|
| Page Recall@5 | 1.00 (23 of 23) | 0.96 (22 of 23) |
| Evidence Recall@5 | 1.00 (23 of 23) | 0.91 (21 of 23) |
| Evidence MRR@5 | 0.88 | 0.81 |

- **Page Recall@5:** how often the right page is in the top 5.
- **Evidence Recall@5:** how often the right text is in the top 5.
- **MRR@5:** how high the right text is in the list. 1.00 means always first.

MiniLM scored higher than BM25 on all three scores.

**Limit:** this is a small test, with 23 questions on two PDFs of 5 pages each. The scores may be different on longer documents.

## Settings

- Questions: the 23 questions in `samples/retrieval_questions.json` that have an answer in the PDF
- PDFs: `samples/proposal_pages_7-11.pdf` and `samples/threads_pages_3-7.pdf`
- Chunk size: 200 tokens, with a target overlap of 40 tokens
- Results per question: 5
- BM25: k1 = 1.5, b = 0.75

## Run it again

```
python evaluate_retrieval.py --run-dir runs/compare --search minilm
python evaluate_retrieval.py --run-dir runs/compare --search bm25
python -m mlflow ui --backend-store-uri sqlite:///runs/compare/mlflow.db
```

Then open `http://127.0.0.1:5000` and choose `pdf-retrieval`.
