"""
Turn text into a dense vector (1,536 numbers) with the Azure OpenAI
embedding model. Used when indexing the law paragraphs and when searching.
"""

import os

from dotenv import load_dotenv
from openai import AzureOpenAI

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
load_dotenv(os.path.join(ROOT, ".env"))

EMBEDDING_MODEL = os.environ["EMBEDDING_MODEL"]
DIMENSIONS = 1536  # text-embedding-3-small returns 1,536 numbers

_client = AzureOpenAI(
    azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
    api_key=os.environ["AZURE_OPENAI_KEY"],
    api_version=os.environ["AZURE_OPENAI_API_VERSION"],
)


def embed(texts):
    """texts: a list of strings -> a list of vectors (same order)."""
    response = _client.embeddings.create(model=EMBEDDING_MODEL, input=texts)
    vectors = []
    for item in response.data:
        vectors.append(item.embedding)
    return vectors
