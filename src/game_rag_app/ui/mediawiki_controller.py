from dataclasses import dataclass
from typing import Protocol
import sqlite3

from game_rag_app.sources.mediawiki import (
    GameEntry,
    HuijiAccessBlockedError,
    derive_api_url,
    parse_huiji_games,
)
from game_rag_app.storage.repositories import KnowledgeBaseRepository


class MediaWikiUserFacingError(RuntimeError):
    pass


class HomeClientProtocol(Protocol):
    def fetch_home_html(self) -> str:
        ...


class IndexingServiceProtocol(Protocol):
    def index_game(self, game: GameEntry):
        ...


class VectorStoreProtocol(Protocol):
    def delete_collection(self, collection_id: str) -> None:
        ...


@dataclass(frozen=True)
class MediaWikiGameState:
    loaded_games: list[GameEntry]
    unloaded_games: list[GameEntry]


class MediaWikiController:
    def __init__(
        self,
        conn: sqlite3.Connection,
        home_client: HomeClientProtocol,
        indexing_service: IndexingServiceProtocol,
        vector_store: VectorStoreProtocol | None = None,
    ) -> None:
        self.knowledge_bases = KnowledgeBaseRepository(conn)
        self.home_client = home_client
        self.indexing_service = indexing_service
        self.vector_store = vector_store
        self._cached_games: list[GameEntry] = []

    def discover_games(self) -> MediaWikiGameState:
        try:
            if hasattr(self.home_client, "fetch_game_discovery_data"):
                html = self.home_client.fetch_game_discovery_data()
            else:
                html = self.home_client.fetch_home_html()
        except HuijiAccessBlockedError as exc:
            raise MediaWikiUserFacingError(_blocked_access_message()) from exc
        self._cached_games = parse_huiji_games(html)
        loaded_slugs = self.knowledge_bases.loaded_wiki_slugs()
        loaded = [game for game in self._cached_games if game.slug in loaded_slugs]
        unloaded = [game for game in self._cached_games if game.slug not in loaded_slugs]
        return MediaWikiGameState(loaded_games=loaded, unloaded_games=unloaded)

    def load_game(self, game: GameEntry):
        collection_id = f"wiki:{game.slug}"
        try:
            result = self.indexing_service.index_game(game)
        except HuijiAccessBlockedError as exc:
            self._delete_collection_data(collection_id)
            raise MediaWikiUserFacingError(_blocked_access_message()) from exc
        except Exception:
            self._delete_collection_data(collection_id)
            raise
        self.knowledge_bases.create_wiki_kb(
            game_slug=game.slug,
            name=game.name,
            home_url=game.home_url,
            api_url=derive_api_url(game.home_url),
        )
        return result

    def delete_game(self, game: GameEntry) -> None:
        self._delete_collection_data(f"wiki:{game.slug}")

    def _delete_collection_data(self, collection_id: str) -> None:
        if self.vector_store:
            self.vector_store.delete_collection(collection_id)
        self.knowledge_bases.delete_by_collection_id(collection_id)


def _blocked_access_message() -> str:
    return "灰机 Wiki 当前阻止脚本访问，可能触发了站点防护。请稍后重试，或先在浏览器中确认该站点可以正常打开。"
