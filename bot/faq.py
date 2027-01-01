"""FAQ search (the "retrieval" in RAG). Each row of faq.csv is one chunk in Chroma."""

import csv
import hashlib
from functools import lru_cache
from pathlib import Path
from threading import Lock

from chromadb.config import Settings
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_google_genai import GoogleGenerativeAIEmbeddings

from bot import config

FAQ_FILE = config.PROJECT_DIR / "data" / "faq.csv"

# Questions about every branch need one FAQ per branch. When measured, "What are all your
# branch phone numbers?" needed the closest 14. The FAQs are short, so this costs little.
RESULTS = 15


def load_faqs() -> list[Document]:
    """One FAQ per chunk, in the "title | text" format that Gemini Embedding 2 expects."""
    with open(FAQ_FILE, encoding="utf-8-sig", newline="") as file:
        return [
            Document(
                id=row["faq_id"],
                page_content=f"title: {row['question']} | text: {row['answer']}",
                metadata={
                    "category": row["category"],
                    "question": row["question"],
                    "answer": row["answer"],
                },
            )
            for row in csv.DictReader(file)
        ]


def build_store(embeddings: Embeddings, folder: Path) -> Chroma:
    """Open the saved FAQ index, creating it the first time."""
    faqs = load_faqs()

    # The name depends on the FAQs and the model, so changing either builds a new index.
    contents = config.EMBEDDING_MODEL + "".join(faq.page_content for faq in faqs)
    fingerprint = hashlib.sha256(contents.encode()).hexdigest()[:12]

    store = Chroma(
        collection_name=f"faq-{fingerprint}",
        embedding_function=embeddings,
        persist_directory=str(folder),
        collection_configuration={"hnsw": {"space": "cosine"}},
        client_settings=Settings(
            anonymized_telemetry=False, is_persistent=True, persist_directory=str(folder)
        ),
    )
    if len(store.get(include=[])["ids"]) != len(faqs):
        store.add_documents(faqs)
    return store


_store_lock = Lock()


def get_store() -> Chroma:
    """The real FAQ index. The lock stops two visitors from opening it at the same moment."""
    with _store_lock:
        return _open_store()


@lru_cache
def _open_store() -> Chroma:
    """Opened once with Gemini embeddings, then reused."""
    config.check_provider("EMBEDDING_PROVIDER")
    embeddings = GoogleGenerativeAIEmbeddings(
        model=config.EMBEDDING_MODEL,
        google_api_key=config.get_embedding_key(),
    )
    return build_store(embeddings, config.CHROMA_DIR)


def search_faqs(question: str) -> list[dict]:
    """Return the FAQs closest in meaning to the question, closest first."""
    found = get_store().similarity_search(
        f"task: question answering | query: {question}", k=RESULTS
    )
    return [
        {"question": faq.metadata["question"], "answer": faq.metadata["answer"]}
        for faq in found
    ]
