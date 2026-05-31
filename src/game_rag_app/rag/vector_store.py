from collections.abc import Callable
import hashlib
from pathlib import Path
import re
import shutil
import sqlite3
from typing import Any

import chromadb

from game_rag_app.rag.retrieval import RetrievedChunk


ChromaClientFactory = Callable[[str], Any]
EMBEDDING_BATCH_SIZE = 10
CHROMA_COLLECTION_METADATA = {"hnsw:space": "cosine"}


def _default_client_factory(path: str) -> chromadb.PersistentClient:
    return chromadb.PersistentClient(path=path)


def chroma_collection_name(logical_collection_id: str) -> str:
    prefix = logical_collection_id.split(":", 1)[0] or "kb"
    safe_prefix = re.sub(r"[^A-Za-z0-9_-]+", "-", prefix).strip("-_") or "kb"
    digest = hashlib.sha256(logical_collection_id.encode("utf-8")).hexdigest()[:24]
    return f"{safe_prefix}-{digest}"


class ChromaVectorStore:
    def __init__(
        self,
        persist_path: Path,
        embedding_client: Any,
        client_factory: ChromaClientFactory = _default_client_factory,
    ) -> None:
        self.persist_path = persist_path
        self.client_factory = client_factory
        self.client = client_factory(str(persist_path))
        self.embedding_client = embedding_client

    def add_texts(
        self,
        collection_id: str,
        texts: list[str],
        ids: list[str],
        metadatas: list[dict[str, str]],
    ) -> None:
        collection = self.client.get_or_create_collection(
            chroma_collection_name(collection_id),
            metadata=CHROMA_COLLECTION_METADATA,
        )
        for start in range(0, len(texts), EMBEDDING_BATCH_SIZE):
            end = start + EMBEDDING_BATCH_SIZE
            batch_texts = texts[start:end]
            batch_ids = ids[start:end]
            batch_metadatas = metadatas[start:end]
            embeddings = self.embedding_client.embed(batch_texts)
            collection.add(ids=batch_ids, documents=batch_texts, embeddings=embeddings, metadatas=batch_metadatas)

    def query(self, collection_id: str, question: str, top_k: int) -> list[RetrievedChunk]:
        try:
            collection = self.client.get_collection(chroma_collection_name(collection_id))
        except Exception:
            return []
        query_embedding = self.embedding_client.embed([question])[0]
        result = collection.query(query_embeddings=[query_embedding], n_results=top_k)
        documents = result.get("documents", [[]])[0]
        metadatas = result.get("metadatas", [[]])[0]
        distances = result.get("distances", [[]])[0]
        distance_space = (getattr(collection, "metadata", None) or {}).get("hnsw:space")

        chunks: list[RetrievedChunk] = []
        for text, metadata, distance in zip(documents, metadatas, distances):
            score = _distance_to_score(float(distance), distance_space)
            chunks.append(RetrievedChunk(text=text, score=score, metadata=metadata or {}))
        return chunks

    def delete_ids(self, collection_id: str, ids: list[str]) -> None:
        if not ids:
            return
        collection = self.client.get_or_create_collection(chroma_collection_name(collection_id))
        collection.delete(ids=ids)

    def delete_collection(self, collection_id: str) -> None:
        collection_name = chroma_collection_name(collection_id)
        try:
            self.client.delete_collection(collection_name)
        except Exception:
            pass
        self._close_client()
        self._prune_unreferenced_segment_dirs()
        self.client = self.client_factory(str(self.persist_path))

    def _close_client(self) -> None:
        close = getattr(self.client, "close", None)
        if callable(close):
            close()

    def _prune_unreferenced_segment_dirs(self) -> None:
        active_segment_ids = _active_segment_ids(self.persist_path)
        for item in self.persist_path.iterdir():
            if not item.is_dir() or not _is_uuid_dir_name(item.name):
                continue
            if item.name in active_segment_ids:
                continue
            shutil.rmtree(item, ignore_errors=True)


def _active_segment_ids(persist_path: Path) -> set[str]:
    db_path = persist_path / "chroma.sqlite3"
    if not db_path.exists():
        return set()
    try:
        conn = sqlite3.connect(db_path)
        rows = conn.execute("SELECT id FROM segments").fetchall()
        conn.close()
    except sqlite3.Error:
        return set()
    return {str(row[0]) for row in rows}


def _is_uuid_dir_name(name: str) -> bool:
    return bool(re.match(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", name))


def _distance_to_score(distance: float, distance_space: str | None) -> float:
    if distance_space == "cosine":
        return 1.0 - distance
    return 1.0 / (1.0 + max(distance, 0.0))
