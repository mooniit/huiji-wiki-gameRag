from dataclasses import dataclass, field
from pathlib import Path
import os


@dataclass(frozen=True)
class AppConfig:
    huiji_home_url: str = "https://www.huijiwiki.com/"
    dashscope_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    dashscope_embedding_model: str = "text-embedding-v4"
    embedding_dimensions: int = 1024
    lm_base_url: str = field(default_factory=lambda: os.getenv("LM_BASE_URL", "http://localhost:1234/v1"))
    lm_embedding_model: str = field(default_factory=lambda: os.getenv("LM_EMBEDDING_MODEL", "text-embedding-bge-m3"))
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_chat_model: str = "deepseek-v4-flash"
    data_dir: Path = Path("data")

    @property
    def sqlite_path(self) -> Path:
        return self.data_dir / "app.sqlite3"

    @property
    def chroma_path(self) -> Path:
        return self.data_dir / "chroma"


def get_dashscope_api_key() -> str | None:
    return os.getenv("DASHSCOPE_API_KEY")


def get_lm_api_key() -> str | None:
    return os.getenv("LM_API_KEY")


def get_embedding_provider() -> str:
    return os.getenv("GAME_RAG_EMBEDDING_PROVIDER", "lm").strip().lower()


def get_deepseek_api_key() -> str | None:
    return os.getenv("DEEPSEEK_API_KEY")
