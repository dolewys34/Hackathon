"""
index_knowledge.py — Crea el índice de Azure AI Search (el knowledge base de Foundry IQ) y sube los
documentos sintéticos de data/knowledge/, chunked por secciones (##).

Env (de .env o exportadas):
  AZURE_SEARCH_ENDPOINT=https://<svc>.search.windows.net
  AZURE_SEARCH_KEY=<admin key>
  AZURE_SEARCH_INDEX=certcoach-knowledge   (opcional)

Uso:  python3 foundry_iq/index_knowledge.py
"""
from __future__ import annotations

import glob
import os
import re

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    SearchableField,
    SearchFieldDataType,
    SearchIndex,
    SimpleField,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENDPOINT = os.environ["AZURE_SEARCH_ENDPOINT"]
KEY = os.environ["AZURE_SEARCH_KEY"]
INDEX = os.environ.get("AZURE_SEARCH_INDEX", "certcoach-knowledge")


def chunk_markdown(text: str, source: str) -> list[dict]:
    """Divide el .md en chunks por encabezados de nivel 2 (## ...)."""
    parts = re.split(r"\n(?=## )", text)
    chunks = []
    for i, part in enumerate(parts):
        body = part.strip()
        if not body:
            continue
        m = re.match(r"#+\s*(.+)", body)
        title = m.group(1).strip() if m else source
        chunks.append({"id": f"{source}-{i}", "title": title[:120], "source": source, "content": body})
    return chunks


def main() -> None:
    fields = [
        SimpleField(name="id", type=SearchFieldDataType.String, key=True),
        SearchableField(name="title", type=SearchFieldDataType.String),
        SimpleField(name="source", type=SearchFieldDataType.String, filterable=True, facetable=True),
        SearchableField(name="content", type=SearchFieldDataType.String),
    ]
    SearchIndexClient(ENDPOINT, AzureKeyCredential(KEY)).create_or_update_index(
        SearchIndex(name=INDEX, fields=fields))
    print(f"✅ Índice '{INDEX}' creado/actualizado")

    docs: list[dict] = []
    for path in sorted(glob.glob(os.path.join(ROOT, "data", "knowledge", "*.md"))):
        source = os.path.basename(path)[:-3]  # sin .md
        with open(path, encoding="utf-8") as f:
            docs.extend(chunk_markdown(f.read(), source))

    SearchClient(ENDPOINT, INDEX, AzureKeyCredential(KEY)).upload_documents(docs)
    print(f"✅ Subidos {len(docs)} chunks desde {len(set(d['source'] for d in docs))} documentos")
    for d in docs:
        print(f"   - {d['id']}: {d['title']}")


if __name__ == "__main__":
    main()
