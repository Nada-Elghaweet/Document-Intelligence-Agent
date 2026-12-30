from conftest import chunk

from search.bm25 import BM25Retriever


def test_chunk_with_the_rare_word_is_first():
    search = BM25Retriever()
    chunks = [chunk(1, 0, "threads share memory"), chunk(2, 0, "threads have registers")]
    index_id = search.index_document({"doc_id": "doc", "chunks": chunks})
    hits = search.search("which registers do threads have", doc_id="doc", index_id=index_id)
    assert hits[0]["pdf_page_index"] == 2
