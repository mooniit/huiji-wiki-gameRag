from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from game_rag_app.rag.chunking import chunk_text, normalize_text, sha256_bytes, sha256_text
from game_rag_app.storage.repositories import DocumentRepository, StoredChunk


DuplicateReason = Literal["duplicate_file", "duplicate_content", "empty_text", "unsupported_file"]


@dataclass(frozen=True)
class DocumentRecord:
    knowledge_base_id: str
    file_name: str
    file_hash: str
    content_hash: str
    text: str


@dataclass(frozen=True)
class IndexingResult:
    added_files: int = 0
    duplicate_files: int = 0
    duplicate_contents: int = 0
    duplicate_chunks: int = 0
    unsupported_files: int = 0
    empty_files: int = 0
    added_chunks: int = 0


@dataclass
class DedupIndex:
    file_hashes: set[str] | None = None
    content_hashes: set[str] | None = None

    def __post_init__(self) -> None:
        self.file_hashes = self.file_hashes or set()
        self.content_hashes = self.content_hashes or set()

    def remember(self, file_hash: str, content_hash: str) -> None:
        self.file_hashes.add(file_hash)
        self.content_hashes.add(content_hash)


def extract_txt(path: Path) -> str:
    encodings = ("utf-8", "utf-8-sig", "gb18030", "gbk")
    last_error: UnicodeDecodeError | None = None
    for encoding in encodings:
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError as exc:
            last_error = exc
    if last_error:
        raise last_error
    return ""


def extract_pdf(path: Path) -> str:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    page_texts = [page.extract_text() or "" for page in reader.pages]
    return "\n\n".join(page_texts)


def extract_document_text(path: Path) -> str | None:
    suffix = path.suffix.lower()
    if suffix == ".txt":
        return extract_txt(path)
    if suffix == ".pdf":
        return extract_pdf(path)
    return None


def prepare_document(
    path: Path,
    knowledge_base_id: str,
    dedup: DedupIndex,
) -> DocumentRecord | DuplicateReason:
    raw_bytes = path.read_bytes()
    file_hash = sha256_bytes(raw_bytes)
    if file_hash in dedup.file_hashes:
        return "duplicate_file"

    text = extract_document_text(path)
    if text is None:
        return "unsupported_file"
    normalized = normalize_text(text)
    if not normalized:
        return "empty_text"

    content_hash = sha256_text(normalized)
    if content_hash in dedup.content_hashes:
        return "duplicate_content"

    dedup.remember(file_hash, content_hash)
    return DocumentRecord(
        knowledge_base_id=knowledge_base_id,
        file_name=path.name,
        file_hash=file_hash,
        content_hash=content_hash,
        text=text,
    )


class DocumentIndexingService:
    def __init__(self, conn, vector_store) -> None:
        self.documents = DocumentRepository(conn)
        self.vector_store = vector_store

    def index_files(self, knowledge_base_id: str, paths: list[Path]) -> IndexingResult:
        collection_id = f"docs:{knowledge_base_id}"
        self.documents.delete_orphan_documents(collection_id)
        dedup = DedupIndex(
            file_hashes=self.documents.existing_file_hashes(collection_id),
            content_hashes=self.documents.existing_content_hashes(collection_id),
        )
        added_files = 0
        duplicate_files = 0
        duplicate_contents = 0
        unsupported_files = 0
        empty_files = 0
        duplicate_chunks = 0
        added_chunks = 0

        for path in paths:
            prepared = prepare_document(path, knowledge_base_id, dedup)
            if prepared == "duplicate_file":
                duplicate_files += 1
                continue
            if prepared == "duplicate_content":
                duplicate_contents += 1
                continue
            if prepared == "unsupported_file":
                unsupported_files += 1
                continue
            if prepared == "empty_text":
                empty_files += 1
                continue

            indexed_chunks, indexed_duplicates = self._index_prepared_record(collection_id, knowledge_base_id, prepared)
            added_files += 1
            added_chunks += indexed_chunks
            duplicate_chunks += indexed_duplicates

        return IndexingResult(
            added_files=added_files,
            duplicate_files=duplicate_files,
            duplicate_contents=duplicate_contents,
            duplicate_chunks=duplicate_chunks,
            unsupported_files=unsupported_files,
            empty_files=empty_files,
            added_chunks=added_chunks,
        )

    def index_text_documents(self, knowledge_base_id: str, documents: list[tuple[str, str]]) -> IndexingResult:
        collection_id = f"docs:{knowledge_base_id}"
        self.documents.delete_orphan_documents(collection_id)
        dedup = DedupIndex(
            file_hashes=self.documents.existing_file_hashes(collection_id),
            content_hashes=self.documents.existing_content_hashes(collection_id),
        )
        added_files = 0
        duplicate_files = 0
        duplicate_contents = 0
        empty_files = 0
        duplicate_chunks = 0
        added_chunks = 0

        for file_name, text in documents:
            normalized = normalize_text(text)
            if not normalized:
                empty_files += 1
                continue
            file_hash = sha256_text(f"{file_name}\0{normalized}")
            if file_hash in dedup.file_hashes:
                duplicate_files += 1
                continue
            content_hash = sha256_text(normalized)
            if content_hash in dedup.content_hashes:
                duplicate_contents += 1
                continue
            dedup.remember(file_hash, content_hash)
            prepared = DocumentRecord(
                knowledge_base_id=knowledge_base_id,
                file_name=file_name,
                file_hash=file_hash,
                content_hash=content_hash,
                text=text,
            )
            indexed_chunks, indexed_duplicates = self._index_prepared_record(collection_id, knowledge_base_id, prepared)
            added_files += 1
            added_chunks += indexed_chunks
            duplicate_chunks += indexed_duplicates

        return IndexingResult(
            added_files=added_files,
            duplicate_files=duplicate_files,
            duplicate_contents=duplicate_contents,
            duplicate_chunks=duplicate_chunks,
            empty_files=empty_files,
            added_chunks=added_chunks,
        )

    def _index_prepared_record(
        self,
        collection_id: str,
        knowledge_base_id: str,
        prepared: DocumentRecord,
    ) -> tuple[int, int]:
        document = self.documents.add_document(
            collection_id=collection_id,
            file_name=prepared.file_name,
            file_hash=prepared.file_hash,
            content_hash=prepared.content_hash,
        )
        chunks = chunk_text(prepared.text, source_id=prepared.file_name)
        duplicate_chunks = 0
        seen_chunk_hashes: set[str] = set()
        unique_chunks = []
        for chunk in chunks:
            if chunk.chunk_hash in seen_chunk_hashes:
                duplicate_chunks += 1
                continue
            seen_chunk_hashes.add(chunk.chunk_hash)
            unique_chunks.append(chunk)

        chunk_ids = [f"{collection_id}:{document.id}:{chunk.index}" for chunk in unique_chunks]
        metadatas = [
            {
                "collection_id": collection_id,
                "source_type": "docs",
                "knowledge_base_id": knowledge_base_id,
                "file_name": prepared.file_name,
                "chunk_hash": chunk.chunk_hash,
                "paragraph": str(chunk.index),
            }
            for chunk in unique_chunks
        ]
        texts = [chunk.text for chunk in unique_chunks]
        if texts:
            try:
                self.vector_store.add_texts(collection_id, texts=texts, ids=chunk_ids, metadatas=metadatas)
            except Exception:
                self.documents.delete_documents(collection_id, [document.id])
                raise
            self.documents.add_chunks(
                [
                    StoredChunk(
                        chunk_id=chunk_id,
                        document_id=document.id,
                        collection_id=collection_id,
                        chunk_index=chunk.index,
                        chunk_hash=chunk.chunk_hash,
                        text=chunk.text,
                    )
                    for chunk_id, chunk in zip(chunk_ids, unique_chunks)
                ]
            )
        return len(unique_chunks), duplicate_chunks

    def delete_documents(self, knowledge_base_id: str, document_ids: list[int]) -> None:
        collection_id = f"docs:{knowledge_base_id}"
        chunk_ids = self.documents.chunk_ids_for_documents(collection_id, document_ids)
        if chunk_ids:
            self.vector_store.delete_ids(collection_id, chunk_ids)
        self.documents.delete_documents(collection_id, document_ids)
