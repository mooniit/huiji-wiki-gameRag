from pathlib import Path

from game_rag_app.storage.db import connect, initialize_schema
from game_rag_app.ui.document_controller import DocumentKnowledgeBaseController
from game_rag_app.ui.sidebar import _file_paths_from_picker_result, _get_or_create_file_picker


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


def test_create_knowledge_base_lists_docs_collection(tmp_path: Path) -> None:
    conn = connect(tmp_path / "app.sqlite3")
    initialize_schema(conn)
    controller = DocumentKnowledgeBaseController(conn, FakeVectorStore())

    created = controller.create_knowledge_base("空洞骑士-全攻略")

    assert created.collection_id.startswith("docs:")
    assert created.name == "空洞骑士-全攻略"
    assert [item.name for item in controller.list_knowledge_bases()] == ["空洞骑士-全攻略"]


def test_upload_and_delete_selected_documents(tmp_path: Path) -> None:
    conn = connect(tmp_path / "app.sqlite3")
    initialize_schema(conn)
    vector_store = FakeVectorStore()
    controller = DocumentKnowledgeBaseController(conn, vector_store)
    kb = controller.create_knowledge_base("空洞骑士-全攻略")
    guide = tmp_path / "guide.txt"
    guide.write_text("地图攻略。" * 220, encoding="utf-8")

    result = controller.upload_files(kb.collection_id, [guide])
    documents = controller.list_documents(kb.collection_id)

    assert result.added_files == 1
    assert [document.file_name for document in documents] == ["guide.txt"]

    controller.delete_documents(kb.collection_id, [documents[0].id])

    assert controller.list_documents(kb.collection_id) == []
    assert vector_store.delete_calls[0]["collection_id"] == kb.collection_id


def test_create_demo_knowledge_base_indexes_small_fixed_sample(tmp_path: Path) -> None:
    conn = connect(tmp_path / "app.sqlite3")
    initialize_schema(conn)
    vector_store = FakeVectorStore()
    controller = DocumentKnowledgeBaseController(conn, vector_store)

    kb, result = controller.create_demo_knowledge_base()

    assert kb.name == "RAG 测试用例"
    assert kb.collection_id == "docs:rag-demo"
    assert result.added_files == 2
    assert [document.file_name for document in controller.list_documents(kb.collection_id)] == [
        "测试-空洞骑士-地图.txt",
        "测试-空洞骑士-Boss.txt",
    ]
    assert vector_store.add_calls


class FakePage:
    def __init__(self) -> None:
        self.services = []
        self.updated = False

    def update(self) -> None:
        self.updated = True


class FakePickedFile:
    def __init__(self, path: str | None) -> None:
        self.path = path


def test_get_or_create_file_picker_uses_page_services_list() -> None:
    page = FakePage()

    picker = _get_or_create_file_picker(page)

    assert picker in page.services
    assert page.updated
    assert _get_or_create_file_picker(page) is picker


def test_file_paths_from_picker_result_skips_empty_paths() -> None:
    files = [FakePickedFile("a.txt"), FakePickedFile(None), FakePickedFile("b.pdf")]

    assert _file_paths_from_picker_result(files) == [Path("a.txt"), Path("b.pdf")]
