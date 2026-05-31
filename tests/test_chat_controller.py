from pathlib import Path

from game_rag_app.rag.retrieval import RetrievedChunk
from game_rag_app.storage.db import connect, initialize_schema
from game_rag_app.storage.repositories import ChatRepository, KnowledgeBaseRepository
from game_rag_app.ui.chat_controller import ChatController


class FakeVectorStore:
    def query(self, collection_id: str, question: str, top_k: int) -> list[RetrievedChunk]:
        return [
            RetrievedChunk(
                text="测试资料说假骑士落锤后可以反击。",
                score=0.9,
                metadata={"file_name": "测试-Boss.txt", "paragraph": "0"},
            )
        ]


class FakeChatClient:
    def __init__(self) -> None:
        self.messages: list[list[dict[str, str]]] = []

    def answer(self, messages: list[dict[str, str]]) -> str:
        self.messages.append(messages)
        return "假骑士落锤后再反击。"


def test_chat_controller_answers_and_persists_messages(tmp_path: Path) -> None:
    conn = connect(tmp_path / "app.sqlite3")
    initialize_schema(conn)
    KnowledgeBaseRepository(conn).create_docs_kb("rag-demo", "RAG 测试用例")
    chat_client = FakeChatClient()
    controller = ChatController(conn, FakeVectorStore(), chat_client)

    result = controller.ask("docs:rag-demo", "假骑士怎么打？")

    assert result.answer == "假骑士落锤后再反击。"
    assert result.citations[0]["file_name"] == "测试-Boss.txt"
    messages = ChatRepository(conn).list_messages("docs:rag-demo")
    assert [(message.role, message.content) for message in messages] == [
        ("user", "假骑士怎么打？"),
        ("assistant", "假骑士落锤后再反击。"),
    ]
    assert messages[1].citations == [{"file_name": "测试-Boss.txt", "paragraph": "0"}]


def test_chat_controller_lists_knowledge_bases_and_history(tmp_path: Path) -> None:
    conn = connect(tmp_path / "app.sqlite3")
    initialize_schema(conn)
    KnowledgeBaseRepository(conn).create_docs_kb("rag-demo", "RAG 测试用例")
    ChatRepository(conn).add_message("docs:rag-demo", "assistant", "历史回答")
    controller = ChatController(conn, FakeVectorStore(), FakeChatClient())

    assert [item.name for item in controller.list_knowledge_bases()] == ["RAG 测试用例"]
    assert [item.content for item in controller.list_messages("docs:rag-demo")] == ["历史回答"]
