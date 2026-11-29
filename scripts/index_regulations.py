"""
Step 4c + 5c: create the Azure AI Search index and upload the 40 law paragraphs,
with both sides needed for hybrid search:

  - sparse (keyword, BM25): built automatically by Azure from the
    "searchable" text fields
  - dense (vector): text_vector field, 1,536 numbers per paragraph from the
    Azure OpenAI embedding model

Usage:
    .venv\\Scripts\\python scripts/index_regulations.py

Reads:  .env, data/regulation_chunks.json
"""

import json
import os
import re
import sys

from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    HnswAlgorithmConfiguration,
    SearchableField,
    SearchField,
    SearchFieldDataType,
    SearchIndex,
    SimpleField,
    VectorSearch,
    VectorSearchProfile,
)
from dotenv import load_dotenv

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
load_dotenv(os.path.join(ROOT, ".env"))

from embeddings import DIMENSIONS, embed  # noqa: E402

ENDPOINT = os.environ["AZURE_SEARCH_ENDPOINT"]
KEY = os.environ["AZURE_SEARCH_KEY"]
INDEX = os.environ["AZURE_SEARCH_INDEX"]


def make_key(paragraph_id):
    """Search keys may only contain letters, digits, _ - =
    so "1005.11(c)(1)" becomes "1005_11_c_1"."""
    return re.sub(r"[^A-Za-z0-9]+", "_", paragraph_id).strip("_")


def build_index():
    # The columns of the index:
    #   searchable  = used by keyword search
    #   filterable  = can be used in a filter, e.g. regulation eq 'Reg E'
    fields = [
        SimpleField(name="key", type=SearchFieldDataType.String, key=True),
        SimpleField(name="paragraph_id", type=SearchFieldDataType.String, filterable=True),
        SimpleField(name="regulation", type=SearchFieldDataType.String, filterable=True, facetable=True),
        SimpleField(name="citation", type=SearchFieldDataType.String),
        SearchableField(name="heading", type=SearchFieldDataType.String, analyzer_name="en.microsoft"),
        SearchableField(name="text", type=SearchFieldDataType.String, analyzer_name="en.microsoft"),
        SimpleField(name="url", type=SearchFieldDataType.String),
        # NEW in 5c: the dense vector column
        SearchField(
            name="text_vector",
            type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
            searchable=True,
            vector_search_dimensions=DIMENSIONS,
            vector_search_profile_name="vector-profile",
        ),
    ]

    # How to search the vectors: HNSW = fast "find the closest vectors"
    vector_search = VectorSearch(
        algorithms=[HnswAlgorithmConfiguration(name="hnsw")],
        profiles=[VectorSearchProfile(name="vector-profile", algorithm_configuration_name="hnsw")],
    )
    return SearchIndex(name=INDEX, fields=fields, vector_search=vector_search)


def main():
    credential = AzureKeyCredential(KEY)

    # Step 1: create or update the index (adds the text_vector column if missing)
    SearchIndexClient(ENDPOINT, credential).create_or_update_index(build_index())
    print("Index ready:", INDEX)

    # Step 2: load the 40 paragraphs
    with open(os.path.join(ROOT, "data", "regulation_chunks.json"), encoding="utf-8") as f:
        chunks = json.load(f)

    # Step 3: get one vector per paragraph (one call for all 40)
    vectors = embed([c["text"] for c in chunks])
    print("Got", len(vectors), "vectors of", len(vectors[0]), "numbers")

    # Step 4: build the documents (one row per paragraph)
    documents = []
    for c, v in zip(chunks, vectors):
        documents.append({
            "key": make_key(c["id"]),
            "paragraph_id": c["id"],
            "regulation": c["regulation"],
            "citation": c["citation"],
            "heading": c["heading"],
            "text": c["text"],
            "url": c["url"],
            "text_vector": v,
        })

    # Step 5: upload (replaces the old rows that had no vector)
    results = SearchClient(ENDPOINT, INDEX, credential).upload_documents(documents)
    ok = 0
    for r in results:
        if r.succeeded:
            ok = ok + 1
    print("Uploaded", ok, "of", len(documents), "paragraphs")


if __name__ == "__main__":
    main()
