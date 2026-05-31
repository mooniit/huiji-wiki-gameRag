from dataclasses import dataclass

import flet as ft

from game_rag_app.rag.config import (
    AppConfig,
    get_dashscope_api_key,
    get_deepseek_api_key,
    get_embedding_provider,
    get_lm_api_key,
)
from game_rag_app.rag.models import DashScopeEmbeddingClient, DeepSeekChatClient, LMEmbeddingClient, LocalHashEmbeddingClient
from game_rag_app.rag.vector_store import ChromaVectorStore
from game_rag_app.sources.mediawiki import HuijiHomeClient, MediaWikiApiClient, MediaWikiIndexingService
from game_rag_app.storage.db import connect, initialize_schema
from game_rag_app.ui.chat_controller import ChatController
from game_rag_app.ui.document_controller import DocumentKnowledgeBaseController
from game_rag_app.ui.main_view import build_main_view
from game_rag_app.ui.mediawiki_controller import MediaWikiController


@dataclass(frozen=True)
class AppServices:
    conn: object
    vector_store: object
    chat_controller: ChatController
    document_controller: DocumentKnowledgeBaseController
    mediawiki_controller: MediaWikiController


class DisabledVectorStore:
    def add_texts(self, *args, **kwargs) -> None:
        raise RuntimeError("缺少可用的 embedding 配置，无法生成向量并写入知识库。")

    def delete_ids(self, *args, **kwargs) -> None:
        return None


class DisabledChatClient:
    def answer(self, *args, **kwargs) -> str:
        raise RuntimeError("缺少 DEEPSEEK_API_KEY，无法调用问答模型。")


def _build_document_controller(config: AppConfig, conn) -> DocumentKnowledgeBaseController:
    dashscope_api_key = get_dashscope_api_key()
    if dashscope_api_key:
        embedding_client = DashScopeEmbeddingClient(dashscope_api_key, config=config)
        vector_store = ChromaVectorStore(config.chroma_path, embedding_client)
    else:
        vector_store = DisabledVectorStore()
    return DocumentKnowledgeBaseController(conn, vector_store)


def _build_vector_store(config: AppConfig):
    if get_embedding_provider() in {"local", "local-hash", "hash"}:
        embedding_client = LocalHashEmbeddingClient()
        return ChromaVectorStore(config.chroma_path, embedding_client)
    if get_embedding_provider() in {"lm", "lm-studio", "local-openai"}:
        lm_api_key = get_lm_api_key()
        if not lm_api_key:
            return DisabledVectorStore()
        embedding_client = LMEmbeddingClient(lm_api_key, config=config)
        return ChromaVectorStore(config.chroma_path, embedding_client)
    dashscope_api_key = get_dashscope_api_key()
    if not dashscope_api_key:
        return DisabledVectorStore()
    embedding_client = DashScopeEmbeddingClient(dashscope_api_key, config=config)
    return ChromaVectorStore(config.chroma_path, embedding_client)


def _build_mediawiki_controller(config: AppConfig, conn, vector_store) -> MediaWikiController:
    return MediaWikiController(
        conn,
        HuijiHomeClient(config.huiji_home_url),
        MediaWikiIndexingService(conn, vector_store, MediaWikiApiClient()),
        vector_store=vector_store,
    )


def _build_chat_client(config: AppConfig):
    deepseek_api_key = get_deepseek_api_key()
    if not deepseek_api_key:
        return DisabledChatClient()
    return DeepSeekChatClient(deepseek_api_key, config=config)


def build_services(config: AppConfig | None = None) -> AppServices:
    config = config or AppConfig()
    config.data_dir.mkdir(parents=True, exist_ok=True)
    conn = connect(config.sqlite_path)
    initialize_schema(conn)
    vector_store = _build_vector_store(config)
    chat_controller = ChatController(conn, vector_store, _build_chat_client(config))
    document_controller = DocumentKnowledgeBaseController(conn, vector_store)
    mediawiki_controller = _build_mediawiki_controller(config, conn, vector_store)
    return AppServices(
        conn=conn,
        vector_store=vector_store,
        chat_controller=chat_controller,
        document_controller=document_controller,
        mediawiki_controller=mediawiki_controller,
    )


def main(page: ft.Page) -> None:
    services = build_services()

    page.title = "Huiji Wiki Game RAG"
    page.window_width = 1280
    page.window_height = 820
    page.padding = 16
    page.add(build_main_view(page, services.document_controller, services.mediawiki_controller, services.chat_controller))


if __name__ == "__main__":
    ft.app(target=main)
