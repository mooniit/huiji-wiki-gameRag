from dataclasses import dataclass
import json
import sqlite3


@dataclass(frozen=True)
class KnowledgeBase:
    collection_id: str
    source_type: str
    name: str
    home_url: str | None
    api_url: str | None


@dataclass(frozen=True)
class ChatMessage:
    collection_id: str
    role: str
    content: str
    citations: list[dict[str, str]] | None = None


@dataclass(frozen=True)
class Document:
    id: int
    collection_id: str
    file_name: str
    file_hash: str
    content_hash: str


@dataclass(frozen=True)
class StoredChunk:
    chunk_id: str
    document_id: int
    collection_id: str
    chunk_index: int
    chunk_hash: str
    text: str


class KnowledgeBaseRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def create_docs_kb(self, knowledge_base_id: str, name: str) -> KnowledgeBase:
        collection_id = f"docs:{knowledge_base_id}"
        self.conn.execute(
            """
            INSERT INTO knowledge_bases (collection_id, source_type, name)
            VALUES (?, 'docs', ?)
            """,
            (collection_id, name),
        )
        self.conn.commit()
        return KnowledgeBase(collection_id, "docs", name, None, None)

    def create_wiki_kb(self, game_slug: str, name: str, home_url: str, api_url: str) -> KnowledgeBase:
        collection_id = f"wiki:{game_slug}"
        self.conn.execute(
            """
            INSERT INTO knowledge_bases (collection_id, source_type, name, home_url, api_url)
            VALUES (?, 'wiki', ?, ?, ?)
            ON CONFLICT(collection_id) DO UPDATE SET
                name = excluded.name,
                home_url = excluded.home_url,
                api_url = excluded.api_url
            """,
            (collection_id, name, home_url, api_url),
        )
        self.conn.commit()
        return KnowledgeBase(collection_id, "wiki", name, home_url, api_url)

    def get_by_collection_id(self, collection_id: str) -> KnowledgeBase | None:
        row = self.conn.execute(
            """
            SELECT collection_id, source_type, name, home_url, api_url
            FROM knowledge_bases
            WHERE collection_id = ?
            """,
            (collection_id,),
        ).fetchone()
        if row is None:
            return None
        return KnowledgeBase(row["collection_id"], row["source_type"], row["name"], row["home_url"], row["api_url"])

    def list_knowledge_bases(self) -> list[KnowledgeBase]:
        rows = self.conn.execute(
            """
            SELECT collection_id, source_type, name, home_url, api_url
            FROM knowledge_bases
            ORDER BY created_at
            """
        ).fetchall()
        return [
            KnowledgeBase(row["collection_id"], row["source_type"], row["name"], row["home_url"], row["api_url"])
            for row in rows
        ]

    def loaded_wiki_slugs(self) -> set[str]:
        rows = self.conn.execute(
            """
            SELECT collection_id
            FROM knowledge_bases
            WHERE source_type = 'wiki'
            """
        ).fetchall()
        return {
            row["collection_id"].removeprefix("wiki:")
            for row in rows
            if str(row["collection_id"]).startswith("wiki:")
        }

    def delete_by_collection_id(self, collection_id: str) -> None:
        self.conn.execute(
            "DELETE FROM chat_messages WHERE collection_id = ?",
            (collection_id,),
        )
        self.conn.execute(
            "DELETE FROM document_chunks WHERE collection_id = ?",
            (collection_id,),
        )
        self.conn.execute(
            "DELETE FROM documents WHERE collection_id = ?",
            (collection_id,),
        )
        self.conn.execute(
            "DELETE FROM knowledge_bases WHERE collection_id = ?",
            (collection_id,),
        )
        self.conn.commit()


class ChatRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def add_message(
        self,
        collection_id: str,
        role: str,
        content: str,
        citations: list[dict[str, str]] | None = None,
    ) -> None:
        self.conn.execute(
            """
            INSERT INTO chat_messages (collection_id, role, content, citations_json)
            VALUES (?, ?, ?, ?)
            """,
            (collection_id, role, content, json.dumps(citations or [], ensure_ascii=False)),
        )
        self.conn.commit()

    def list_messages(self, collection_id: str) -> list[ChatMessage]:
        rows = self.conn.execute(
            """
            SELECT collection_id, role, content, citations_json
            FROM chat_messages
            WHERE collection_id = ?
            ORDER BY id
            """,
            (collection_id,),
        ).fetchall()
        return [
            ChatMessage(
                row["collection_id"],
                row["role"],
                row["content"],
                citations=_parse_citations(row["citations_json"]),
            )
            for row in rows
        ]


def _parse_citations(value: str | None) -> list[dict[str, str]]:
    if not value:
        return []
    try:
        citations = json.loads(value)
    except json.JSONDecodeError:
        return []
    if not isinstance(citations, list):
        return []
    return [item for item in citations if isinstance(item, dict)]


class DocumentRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def existing_file_hashes(self, collection_id: str) -> set[str]:
        rows = self.conn.execute(
            "SELECT file_hash FROM documents WHERE collection_id = ?",
            (collection_id,),
        ).fetchall()
        return {row["file_hash"] for row in rows}

    def existing_content_hashes(self, collection_id: str) -> set[str]:
        rows = self.conn.execute(
            "SELECT content_hash FROM documents WHERE collection_id = ?",
            (collection_id,),
        ).fetchall()
        return {row["content_hash"] for row in rows}

    def add_document(
        self,
        collection_id: str,
        file_name: str,
        file_hash: str,
        content_hash: str,
    ) -> Document:
        cursor = self.conn.execute(
            """
            INSERT INTO documents (collection_id, file_name, file_hash, content_hash)
            VALUES (?, ?, ?, ?)
            """,
            (collection_id, file_name, file_hash, content_hash),
        )
        self.conn.commit()
        return Document(cursor.lastrowid, collection_id, file_name, file_hash, content_hash)

    def add_chunks(self, chunks: list[StoredChunk]) -> None:
        self.conn.executemany(
            """
            INSERT INTO document_chunks
                (document_id, collection_id, chunk_id, chunk_index, chunk_hash, text)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    chunk.document_id,
                    chunk.collection_id,
                    chunk.chunk_id,
                    chunk.chunk_index,
                    chunk.chunk_hash,
                    chunk.text,
                )
                for chunk in chunks
            ],
        )
        self.conn.commit()

    def delete_orphan_documents(self, collection_id: str) -> None:
        self.conn.execute(
            """
            DELETE FROM documents
            WHERE collection_id = ?
              AND id NOT IN (
                  SELECT DISTINCT document_id
                  FROM document_chunks
                  WHERE collection_id = ?
              )
            """,
            (collection_id, collection_id),
        )
        self.conn.commit()

    def list_documents(self, collection_id: str) -> list[Document]:
        rows = self.conn.execute(
            """
            SELECT id, collection_id, file_name, file_hash, content_hash
            FROM documents
            WHERE collection_id = ?
            ORDER BY id
            """,
            (collection_id,),
        ).fetchall()
        return [
            Document(row["id"], row["collection_id"], row["file_name"], row["file_hash"], row["content_hash"])
            for row in rows
        ]

    def chunk_ids_for_documents(self, collection_id: str, document_ids: list[int]) -> list[str]:
        if not document_ids:
            return []
        placeholders = ",".join("?" for _ in document_ids)
        rows = self.conn.execute(
            f"""
            SELECT chunk_id
            FROM document_chunks
            WHERE collection_id = ? AND document_id IN ({placeholders})
            ORDER BY id
            """,
            (collection_id, *document_ids),
        ).fetchall()
        return [row["chunk_id"] for row in rows]

    def delete_documents(self, collection_id: str, document_ids: list[int]) -> None:
        if not document_ids:
            return
        placeholders = ",".join("?" for _ in document_ids)
        self.conn.execute(
            f"DELETE FROM document_chunks WHERE collection_id = ? AND document_id IN ({placeholders})",
            (collection_id, *document_ids),
        )
        self.conn.execute(
            f"DELETE FROM documents WHERE collection_id = ? AND id IN ({placeholders})",
            (collection_id, *document_ids),
        )
        self.conn.commit()
