# Streamlit app image. Qwen runs in the separate ollama service.
FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# CPU build of torch: the default Linux one adds several GB of GPU files we do not use.
RUN pip install --no-cache-dir torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

RUN useradd --create-home app && mkdir chroma_db monitoring runs && chown app chroma_db monitoring runs
USER app

# Download MiniLM now (pinned in search/retrieval.py), so the app starts without internet.
COPY pdf/ pdf/
COPY search/__init__.py search/retrieval.py search/
RUN python -c "from sentence_transformers import SentenceTransformer; from tokenizers import Tokenizer; from pdf import prepare_chunks; from search import retrieval; SentenceTransformer(retrieval.EMBEDDING_MODEL, revision=retrieval.MODEL_REVISION, device='cpu'); Tokenizer.from_pretrained(prepare_chunks.TOKENIZER_MODEL)"
ENV HF_HUB_OFFLINE=1

COPY . .

EXPOSE 8501
HEALTHCHECK --start-period=60s CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=3)"]
CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.headless=true", "--browser.gatherUsageStats=false"]
