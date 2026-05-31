from pathlib import Path

from game_rag_app.sources.documents import DocumentIndexingService
from game_rag_app.storage.db import connect, initialize_schema
from game_rag_app.storage.repositories import DocumentRepository, KnowledgeBaseRepository


class FakeVectorStore:
    def __init__(self) -> None:
        self.add_calls: list[dict] = []
        self.delete_calls: list[dict] = []

    def add_texts(
        self,
        collection_id: str,
        texts: list[str],
        ids: list[str],
        metadatas: list[dict[str, str]],
    ) -> None:
        self.add_calls.append(
            {
                "collection_id": collection_id,
                "texts": texts,
                "ids": ids,
                "metadatas": metadatas,
            }
        )

    def delete_ids(self, collection_id: str, ids: list[str]) -> None:
        self.delete_calls.append({"collection_id": collection_id, "ids": ids})


class FailingVectorStore(FakeVectorStore):
    def add_texts(
        self,
        collection_id: str,
        texts: list[str],
        ids: list[str],
        metadatas: list[dict[str, str]],
    ) -> None:
        raise RuntimeError("vector write failed")


def test_index_documents_skips_duplicates_and_writes_chunks(tmp_path: Path) -> None:
    conn = connect(tmp_path / "app.sqlite3")
    initialize_schema(conn)
    KnowledgeBaseRepository(conn).create_docs_kb("kb-1", "空洞骑士-全攻略")
    vector_store = FakeVectorStore()
    service = DocumentIndexingService(conn, vector_store)

    first = tmp_path / "guide-a.txt"
    duplicate_file = tmp_path / "guide-a-copy.txt"
    duplicate_content = tmp_path / "guide-b.txt"
    first.write_text("攻略 内容。" * 220, encoding="utf-8")
    duplicate_file.write_bytes(first.read_bytes())
    duplicate_content.write_text("攻略   内容。" * 220, encoding="utf-8")

    result = service.index_files("kb-1", [first, duplicate_file, duplicate_content])

    assert result.added_files == 1
    assert result.duplicate_files == 1
    assert result.duplicate_contents == 1
    assert result.added_chunks > 0
    assert vector_store.add_calls[0]["collection_id"] == "docs:kb-1"
    assert all(metadata["file_name"] == "guide-a.txt" for metadata in vector_store.add_calls[0]["metadatas"])

    documents = DocumentRepository(conn).list_documents("docs:kb-1")
    assert [document.file_name for document in documents] == ["guide-a.txt"]


def test_index_text_documents_writes_named_samples_without_files(tmp_path: Path) -> None:
    conn = connect(tmp_path / "app.sqlite3")
    initialize_schema(conn)
    KnowledgeBaseRepository(conn).create_docs_kb("kb-1", "测试知识库")
    vector_store = FakeVectorStore()
    service = DocumentIndexingService(conn, vector_store)

    result = service.index_text_documents(
        "kb-1",
        [
            ("sample-a.txt", "地图路线。" * 220),
            ("sample-b.txt", "Boss 打法。" * 220),
        ],
    )

    assert result.added_files == 2
    assert result.added_chunks > 0
    assert [document.file_name for document in DocumentRepository(conn).list_documents("docs:kb-1")] == [
        "sample-a.txt",
        "sample-b.txt",
    ]
    assert vector_store.add_calls[0]["collection_id"] == "docs:kb-1"


def test_delete_document_removes_chunks_from_vector_store(tmp_path: Path) -> None:
    conn = connect(tmp_path / "app.sqlite3")
    initialize_schema(conn)
    KnowledgeBaseRepository(conn).create_docs_kb("kb-1", "空洞骑士-全攻略")
    vector_store = FakeVectorStore()
    service = DocumentIndexingService(conn, vector_store)

    guide = tmp_path / "guide.txt"
    guide.write_text("地图攻略。" * 220, encoding="utf-8")
    service.index_files("kb-1", [guide])
    document = DocumentRepository(conn).list_documents("docs:kb-1")[0]

    service.delete_documents("kb-1", [document.id])

    assert DocumentRepository(conn).list_documents("docs:kb-1") == []
    assert vector_store.delete_calls[0]["collection_id"] == "docs:kb-1"
    assert vector_store.delete_calls[0]["ids"]


def test_index_documents_rolls_back_document_when_vector_write_fails(tmp_path: Path) -> None:
    conn = connect(tmp_path / "app.sqlite3")
    initialize_schema(conn)
    KnowledgeBaseRepository(conn).create_docs_kb("kb-1", "空洞骑士-全攻略")
    service = DocumentIndexingService(conn, FailingVectorStore())

    guide = tmp_path / "guide.txt"
    guide.write_text("地图攻略。" * 220, encoding="utf-8")

    try:
        service.index_files("kb-1", [guide])
    except RuntimeError as error:
        assert "vector write failed" in str(error)
    else:
        raise AssertionError("Expected vector write failure")

    assert DocumentRepository(conn).list_documents("docs:kb-1") == []


def test_index_documents_ignores_previous_orphan_document(tmp_path: Path) -> None:
    conn = connect(tmp_path / "app.sqlite3")
    initialize_schema(conn)
    KnowledgeBaseRepository(conn).create_docs_kb("kb-1", "空洞骑士-全攻略")
    repo = DocumentRepository(conn)
    vector_store = FakeVectorStore()
    service = DocumentIndexingService(conn, vector_store)

    guide = tmp_path / "guide.txt"
    guide.write_text("地图攻略。" * 220, encoding="utf-8")
    repo.add_document(
        collection_id="docs:kb-1",
        file_name="guide.txt",
        file_hash="orphan-file-hash",
        content_hash="orphan-content-hash",
    )

    result = service.index_files("kb-1", [guide])
    documents = repo.list_documents("docs:kb-1")

    assert result.added_files == 1
    assert result.duplicate_files == 0
    assert [document.file_name for document in documents] == ["guide.txt"]
    assert vector_store.add_calls
