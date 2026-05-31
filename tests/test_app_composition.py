from pathlib import Path

from game_rag_app.app import AppServices, DisabledVectorStore, build_services
from game_rag_app.rag.config import AppConfig
from game_rag_app.rag.vector_store import ChromaVectorStore
from game_rag_app.ui.chat_controller import ChatController
from game_rag_app.ui.document_controller import DocumentKnowledgeBaseController
from game_rag_app.ui.mediawiki_controller import MediaWikiController


def test_build_services_without_lm_or_dashscope_key_uses_disabled_vector_store(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("DASHSCOPE_API_KEY", raising=False)
    monkeypatch.delenv("LM_API_KEY", raising=False)
    config = AppConfig(data_dir=tmp_path / "data")

    services = build_services(config)

    assert isinstance(services, AppServices)
    assert isinstance(services.vector_store, DisabledVectorStore)
    assert isinstance(services.chat_controller, ChatController)
    assert isinstance(services.document_controller, DocumentKnowledgeBaseController)
    assert isinstance(services.mediawiki_controller, MediaWikiController)
    assert config.sqlite_path.exists()


def test_build_services_uses_lm_provider_by_default_when_lm_api_key_exists(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("DASHSCOPE_API_KEY", raising=False)
    monkeypatch.delenv("GAME_RAG_EMBEDDING_PROVIDER", raising=False)
    monkeypatch.setenv("LM_API_KEY", "lm-key")
    config = AppConfig(data_dir=tmp_path / "data")

    services = build_services(config)

    assert isinstance(services.vector_store, ChromaVectorStore)


def test_build_services_local_embedding_provider_does_not_need_dashscope_key(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("DASHSCOPE_API_KEY", raising=False)
    monkeypatch.setenv("GAME_RAG_EMBEDDING_PROVIDER", "local-hash")
    config = AppConfig(data_dir=tmp_path / "data")

    services = build_services(config)

    assert isinstance(services.vector_store, ChromaVectorStore)


def test_build_services_lm_embedding_provider_uses_lm_api_key(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("DASHSCOPE_API_KEY", raising=False)
    monkeypatch.setenv("GAME_RAG_EMBEDDING_PROVIDER", "lm")
    monkeypatch.setenv("LM_API_KEY", "lm-key")
    config = AppConfig(data_dir=tmp_path / "data")

    services = build_services(config)

    assert isinstance(services.vector_store, ChromaVectorStore)
