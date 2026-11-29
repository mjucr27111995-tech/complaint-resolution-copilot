"""
Knowledge base search (Part A).

search_regulations(question, regulation=None, top=3, mode="hybrid")
    -> list of {citation, paragraph_id, regulation, heading, text, url, score}

mode:
    "keyword" - sparse only (BM25 on the words)
    "hybrid"  - sparse + dense (vector), merged by Azure with RRF  [default]

regulation = "Reg E" or "Reg Z" limits the search to one law (from the
product -> regulation lookup table).

Run directly to try a question:
    .venv\\Scripts\\python src/kb_search.py "your question" [Reg E|Reg Z|both] [keyword|hybrid]
"""

import os
import sys

from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizedQuery
from dotenv import load_dotenv

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
load_dotenv(os.path.join(ROOT, ".env"))

from embeddings import embed  # noqa: E402

_client = SearchClient(
    os.environ["AZURE_SEARCH_ENDPOINT"],
    os.environ["AZURE_SEARCH_INDEX"],
    AzureKeyCredential(os.environ["AZURE_SEARCH_KEY"]),
)


def search_regulations(question, regulation=None, top=3, mode="hybrid"):
    if regulation:
        filter_text = "regulation eq '" + regulation + "'"
    else:
        filter_text = None

    vector_queries = None
    if mode == "hybrid":
        question_vector = embed([question])[0]
        vector_queries = [VectorizedQuery(vector=question_vector, k_nearest_neighbors=top, fields="text_vector")]

    results = _client.search(
        search_text=question,            # sparse side (keyword)
        vector_queries=vector_queries,   # dense side (vector), only in hybrid mode
        filter=filter_text,
        top=top,
        select=["citation", "paragraph_id", "regulation", "heading", "text", "url"],
    )

    hits = []
    for r in results:
        hits.append({
            "citation": r["citation"],
            "paragraph_id": r["paragraph_id"],
            "regulation": r["regulation"],
            "heading": r["heading"],
            "text": r["text"],
            "url": r["url"],
            "score": round(r["@search.score"], 4),
        })
    return hits


if __name__ == "__main__":
    question = sys.argv[1] if len(sys.argv) > 1 else "How long does the bank have to investigate an account error?"
    regulation = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] in ("Reg E", "Reg Z") else None
    mode = sys.argv[3] if len(sys.argv) > 3 else "hybrid"
    print("Question:", question)
    print("Mode:", mode, "| Only in:", regulation or "both laws")
    print()
    for i, h in enumerate(search_regulations(question, regulation, mode=mode), start=1):
        body = h["text"].split("\n", 1)[1]
        print(str(i) + ". " + h["citation"] + "   (score " + str(h["score"]) + ")")
        print("   " + body[:150].replace("\n", " ") + "...")
        print("   " + h["url"])
        print()
