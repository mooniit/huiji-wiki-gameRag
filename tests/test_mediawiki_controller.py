from game_rag_app.sources.mediawiki import GameEntry, HuijiAccessBlockedError
from game_rag_app.storage.db import connect, initialize_schema
from game_rag_app.ui.mediawiki_controller import MediaWikiController, MediaWikiUserFacingError


HOME_HTML = """
{
  "groupedList": {
    "网游与手游": [
      {"prefix": "arknights", "sitename": "明日方舟"}
    ],
    "单机与桌游": [
      {"prefix": "stardew", "sitename": "星露谷物语"}
    ]
  }
}
"""


class FakeHomeClient:
    def fetch_home_html(self) -> str:
        return HOME_HTML


class FakeIndexingService:
    def __init__(self) -> None:
        self.indexed: list[GameEntry] = []

    def index_game(self, game: GameEntry):
        self.indexed.append(game)
        return "indexed"


class BlockedHomeClient:
    def fetch_home_html(self) -> str:
        raise HuijiAccessBlockedError("Cloudflare challenge")


class BlockedIndexingService(FakeIndexingService):
    def index_game(self, game: GameEntry):
        raise HuijiAccessBlockedError("Cloudflare challenge")


class FailingIndexingService(FakeIndexingService):
    def index_game(self, game: GameEntry):
        raise RuntimeError("vector write failed")


class FakeVectorStore:
    def __init__(self) -> None:
        self.deleted_collections: list[str] = []

    def delete_collection(self, collection_id: str) -> None:
        self.deleted_collections.append(collection_id)


def test_discover_games_separates_loaded_and_unloaded(tmp_path) -> None:
    conn = connect(tmp_path / "app.sqlite3")
    initialize_schema(conn)
    indexing = FakeIndexingService()
    controller = MediaWikiController(conn, FakeHomeClient(), indexing)

    state = controller.discover_games()

    assert [game.name for game in state.unloaded_games] == ["明日方舟", "星露谷物语"]
    assert state.loaded_games == []


def test_load_game_indexes_and_moves_to_loaded(tmp_path) -> None:
    conn = connect(tmp_path / "app.sqlite3")
    initialize_schema(conn)
    indexing = FakeIndexingService()
    controller = MediaWikiController(conn, FakeHomeClient(), indexing)
    state = controller.discover_games()

    result = controller.load_game(state.unloaded_games[0])
    refreshed = controller.discover_games()

    assert result == "indexed"
    assert [game.slug for game in indexing.indexed] == ["arknights"]
    assert [game.slug for game in refreshed.loaded_games] == ["arknights"]
    assert [game.slug for game in refreshed.unloaded_games] == ["stardew"]


def test_discover_games_reports_blocked_access_as_user_facing_error(tmp_path) -> None:
    conn = connect(tmp_path / "app.sqlite3")
    initialize_schema(conn)
    controller = MediaWikiController(conn, BlockedHomeClient(), FakeIndexingService())

    try:
        controller.discover_games()
    except MediaWikiUserFacingError as error:
        assert "灰机 Wiki 当前阻止脚本访问" in str(error)
        assert "稍后重试" in str(error)
    else:
        raise AssertionError("Expected MediaWikiUserFacingError")


def test_load_game_reports_blocked_access_as_user_facing_error(tmp_path) -> None:
    conn = connect(tmp_path / "app.sqlite3")
    initialize_schema(conn)
    game = GameEntry(name="明日方舟", home_url="https://arknights.huijiwiki.com/wiki/", slug="arknights")
    controller = MediaWikiController(conn, FakeHomeClient(), BlockedIndexingService())

    try:
        controller.load_game(game)
    except MediaWikiUserFacingError as error:
        assert "灰机 Wiki 当前阻止脚本访问" in str(error)
        assert "稍后重试" in str(error)
    else:
        raise AssertionError("Expected MediaWikiUserFacingError")


def test_load_game_rolls_back_metadata_and_vectors_on_failure(tmp_path) -> None:
    conn = connect(tmp_path / "app.sqlite3")
    initialize_schema(conn)
    vector_store = FakeVectorStore()
    game = GameEntry(name="明日方舟", home_url="https://arknights.huijiwiki.com/", slug="arknights")
    controller = MediaWikiController(conn, FakeHomeClient(), FailingIndexingService(), vector_store=vector_store)

    try:
        controller.load_game(game)
    except RuntimeError as error:
        assert "vector write failed" in str(error)
    else:
        raise AssertionError("Expected indexing failure")

    refreshed = controller.discover_games()
    assert [item.slug for item in refreshed.unloaded_games] == ["arknights", "stardew"]
    assert vector_store.deleted_collections == ["wiki:arknights"]


def test_delete_loaded_game_removes_collection_and_returns_to_unloaded(tmp_path) -> None:
    conn = connect(tmp_path / "app.sqlite3")
    initialize_schema(conn)
    indexing = FakeIndexingService()
    vector_store = FakeVectorStore()
    controller = MediaWikiController(conn, FakeHomeClient(), indexing, vector_store=vector_store)
    game = controller.discover_games().unloaded_games[0]
    controller.load_game(game)

    controller.delete_game(game)
    refreshed = controller.discover_games()

    assert refreshed.loaded_games == []
    assert [item.slug for item in refreshed.unloaded_games] == ["arknights", "stardew"]
    assert vector_store.deleted_collections == ["wiki:arknights"]
