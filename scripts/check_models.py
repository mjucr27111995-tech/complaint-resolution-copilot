"""
Quick check that both deployed models answer.

Usage:
    .venv\\Scripts\\python scripts/check_models.py
"""

import os

from dotenv import load_dotenv
from openai import AzureOpenAI

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
load_dotenv(os.path.join(ROOT, ".env"))

client = AzureOpenAI(
    azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
    api_key=os.environ["AZURE_OPENAI_KEY"],
    api_version=os.environ["AZURE_OPENAI_API_VERSION"],
)

# 1. Chat model
reply = client.chat.completions.create(
    model=os.environ["CHAT_MODEL"],
    temperature=0,
    messages=[{"role": "user", "content": "In one short sentence: what does Regulation E cover?"}],
)
print("Chat model (" + os.environ["CHAT_MODEL"] + "):")
print("  " + reply.choices[0].message.content)

# 2. Embedding model
emb = client.embeddings.create(model=os.environ["EMBEDDING_MODEL"], input="investigate within 10 business days")
vector = emb.data[0].embedding
print("Embedding model (" + os.environ["EMBEDDING_MODEL"] + "):")
print("  vector length:", len(vector), " first 5 numbers:", [round(x, 4) for x in vector[:5]])
