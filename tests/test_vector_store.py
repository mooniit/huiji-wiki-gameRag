from pathlib import Path
import re

from game_rag_app.rag.vector_store import ChromaVectorStore, chroma_collection_name


class FakeEmbeddingClient:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(texts)
        return [[float(index), 0.0] for index, _ in enumerate(texts)]


class FakeCollection:
    def __init__(self, metadata=None) -> None:
        self.add_calls: list[dict] = []
        self.metadata = metadata or {}
        self.distance = 0.2

    def add(self, **kwargs) -> None:
        self.add_calls.append(kwargs)

    def query(self, **kwargs) -> dict:
        return {
            "documents": [["命中文本"]],
            "metadatas": [[{"title": "来源"}]],
            "distances": [[self.distance]],
        }


class FakePersistentClient:
    def __init__(self, path: str) -> None:
        self.path = path
        self.collections: dict[str, FakeCollection] = {}
        self.collection_metadata: dict[str, dict] = {}

    def get_or_create_collection(self, name: str, metadata=None) -> FakeCollection:
        if metadata is not None:
            self.collection_metadata[name] = metadata
        self.collections.setdefault(name, FakeCollection(metadata))
        return self.collections[name]

    def get_collection(self, name: str) -> FakeCollection:
        if name not in self.collections:
            raise ValueError("collection not found")
        return self.collections[name]

    def delete_collection(self, name: str) -> None:
        del self.collections[name]

    def close(self) -> None:
        return None


def test_chroma_vector_store_adds_to_named_collection(tmp_path: Path) -> None:
    clients: list[FakePersistentClient] = []

    def factory(path: str) -> FakePersistentClient:
        client = FakePersistentClient(path)
        clients.append(client)
        return client

    store = ChromaVectorStore(tmp_path, FakeEmbeddingClient(), client_factory=factory)
    store.add_texts(
        "wiki:arknights",
        texts=["文本A"],
        ids=["chunk-1"],
        metadatas=[{"title": "攻略"}],
    )

    collection = clients[0].collections[chroma_collection_name("wiki:arknights")]
    assert clients[0].collection_metadata[chroma_collection_name("wiki:arknights")] == {"hnsw:space": "cosine"}
    assert collection.add_calls[0]["documents"] == ["文本A"]
    assert collection.add_calls[0]["ids"] == ["chunk-1"]
    assert collection.add_calls[0]["metadatas"] == [{"title": "攻略"}]


def test_chroma_vector_store_batches_embedding_requests(tmp_path: Path) -> None:
    clients: list[FakePersistentClient] = []

    def factory(path: str) -> FakePersistentClient:
        client = FakePersistentClient(path)
        clients.append(client)
        return client

    embedding_client = FakeEmbeddingClient()
    store = ChromaVectorStore(tmp_path, embedding_client, client_factory=factory)
    texts = [f"文本{index}" for index in range(23)]
    ids = [f"chunk-{index}" for index in range(23)]
    metadatas = [{"index": str(index)} for index in range(23)]

    store.add_texts("wiki:arknights", texts=texts, ids=ids, metadatas=metadatas)

    assert [len(call) for call in embedding_client.calls] == [10, 10, 3]
    collection = clients[0].collections[chroma_collection_name("wiki:arknights")]
    assert [len(call["documents"]) for call in collection.add_calls] == [10, 10, 3]
    assert collection.add_calls[1]["ids"][0] == "chunk-10"
    assert collection.add_calls[2]["metadatas"][0] == {"index": "20"}


def test_chroma_collection_name_is_safe_for_chinese_logical_id() -> None:
    name = chroma_collection_name("docs:空洞骑士")

    assert name.startswith("docs-")
    assert all(char.isascii() for char in name)
    assert ":" not in name
    assert "空洞骑士" not in name
    assert chroma_collection_name("docs:空洞骑士") == name


def test_chroma_vector_store_query_converts_distance_to_score(tmp_path: Path) -> None:
    client = FakePersistentClient(str(tmp_path))
    client.get_or_create_collection(chroma_collection_name("docs:kb-1"), metadata={"hnsw:space": "cosine"})
    store = ChromaVectorStore(
        tmp_path,
        FakeEmbeddingClient(),
        client_factory=lambda path: client,
    )

    chunks = store.query("docs:kb-1", "问题", top_k=6)

    assert chunks[0].text == "命中文本"
    assert chunks[0].score == 0.8
    assert chunks[0].metadata == {"title": "来源"}


def test_chroma_vector_store_query_converts_legacy_l2_distance_to_positive_score(tmp_path: Path) -> None:
    client = FakePersistentClient(str(tmp_path))
    collection = client.get_or_create_collection(chroma_collection_name("docs:kb-1"))
    collection.distance = 1.8793
    store = ChromaVectorStore(
        tmp_path,
        FakeEmbeddingClient(),
        client_factory=lambda path: client,
    )

    chunks = store.query("docs:kb-1", "问题", top_k=6)

    assert round(chunks[0].score, 4) == 0.3473


def test_chroma_vector_store_query_uses_existing_collection_without_creating_empty_one(tmp_path: Path) -> None:
    client = FakePersistentClient(str(tmp_path))
    store = ChromaVectorStore(
        tmp_path,
        FakeEmbeddingClient(),
        client_factory=lambda path: client,
    )

    chunks = store.query("docs:kb-1", "问题", top_k=6)

    assert chunks == []
    assert chroma_collection_name("docs:kb-1") not in client.collection_metadata


def test_chroma_vector_store_deletes_logical_collection(tmp_path: Path) -> None:
    client = FakePersistentClient(str(tmp_path))
    store = ChromaVectorStore(
        tmp_path,
        FakeEmbeddingClient(),
        client_factory=lambda path: client,
    )
    store.add_texts("wiki:arknights", texts=["文本"], ids=["id-1"], metadatas=[{"title": "攻略"}])

    store.delete_collection("wiki:arknights")

    assert chroma_collection_name("wiki:arknights") not in client.collections


def test_chroma_vector_store_prunes_persisted_segment_files_after_delete(tmp_path: Path) -> None:
    store = ChromaVectorStore(tmp_path, FakeEmbeddingClient())
    before_dirs = _segment_dirs(tmp_path)
    store.add_texts("wiki:arknights", texts=["文本A", "文本B"], ids=["a", "b"], metadatas=[{"title": "攻略"}] * 2)

    assert _segment_dirs(tmp_path) != before_dirs

    store.delete_collection("wiki:arknights")

    assert _segment_dirs(tmp_path) == before_dirs


def _segment_dirs(path: Path) -> set[str]:
    uuid_dir = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
    return {item.name for item in path.iterdir() if item.is_dir() and uuid_dir.match(item.name)}
