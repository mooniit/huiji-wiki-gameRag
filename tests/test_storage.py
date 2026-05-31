from pathlib import Path
import threading

from game_rag_app.storage.db import connect, initialize_schema
from game_rag_app.storage.repositories import ChatRepository, KnowledgeBaseRepository


def test_chat_history_is_isolated_by_collection(tmp_path: Path) -> None:
    conn = connect(tmp_path / "app.sqlite3")
    initialize_schema(conn)
    chats = ChatRepository(conn)

    chats.add_message("wiki:arknights", "user", "问题A")
    chats.add_message("docs:kb-1", "user", "问题B")

    assert [message.content for message in chats.list_messages("wiki:arknights")] == ["问题A"]
    assert [message.content for message in chats.list_messages("docs:kb-1")] == ["问题B"]


def test_chat_message_persists_citations(tmp_path: Path) -> None:
    conn = connect(tmp_path / "app.sqlite3")
    initialize_schema(conn)
    chats = ChatRepository(conn)

    chats.add_message(
        "wiki:arknights",
        "assistant",
        "回答内容",
        citations=[{"title": "新手攻略", "url": "https://example.com"}],
    )

    message = chats.list_messages("wiki:arknights")[0]
    assert message.citations == [{"title": "新手攻略", "url": "https://example.com"}]


def test_knowledge_base_create_and_list(tmp_path: Path) -> None:
    conn = connect(tmp_path / "app.sqlite3")
    initialize_schema(conn)
    repo = KnowledgeBaseRepository(conn)

    repo.create_docs_kb("kb-1", "空洞骑士-全攻略")

    items = repo.list_knowledge_bases()
    assert items[0].collection_id == "docs:kb-1"
    assert items[0].name == "空洞骑士-全攻略"


def test_delete_knowledge_base_by_collection_id(tmp_path: Path) -> None:
    conn = connect(tmp_path / "app.sqlite3")
    initialize_schema(conn)
    repo = KnowledgeBaseRepository(conn)
    repo.create_wiki_kb(
        game_slug="arknights",
        name="明日方舟",
        home_url="https://arknights.huijiwiki.com/",
        api_url="https://arknights.huijiwiki.com/api.php",
    )

    repo.delete_by_collection_id("wiki:arknights")

    assert repo.get_by_collection_id("wiki:arknights") is None
    assert repo.loaded_wiki_slugs() == set()


def test_sqlite_connection_can_be_used_by_background_loader_thread(tmp_path: Path) -> None:
    conn = connect(tmp_path / "app.sqlite3")
    initialize_schema(conn)
    errors: list[BaseException] = []

    def load_in_background() -> None:
        try:
            KnowledgeBaseRepository(conn).create_wiki_kb(
                game_slug="arknights",
                name="明日方舟",
                home_url="https://arknights.huijiwiki.com/",
                api_url="https://arknights.huijiwiki.com/api.php",
            )
        except BaseException as exc:
            errors.append(exc)

    thread = threading.Thread(target=load_in_background)
    thread.start()
    thread.join()

    assert errors == []
    assert KnowledgeBaseRepository(conn).loaded_wiki_slugs() == {"arknights"}
