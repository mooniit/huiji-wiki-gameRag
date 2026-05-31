from collections.abc import Callable
import hashlib
import math
import re
from typing import Any

from openai import OpenAI

from game_rag_app.rag.config import AppConfig


OpenAIClientFactory = Callable[[str, str], Any]


def _default_client_factory(api_key: str, base_url: str) -> OpenAI:
    return OpenAI(api_key=api_key, base_url=base_url)


class DashScopeEmbeddingClient:
    def __init__(
        self,
        api_key: str,
        config: AppConfig | None = None,
        client_factory: OpenAIClientFactory = _default_client_factory,
    ) -> None:
        self.config = config or AppConfig()
        self.client = client_factory(api_key, self.config.dashscope_base_url)

    def embed(self, texts: list[str]) -> list[list[float]]:
        response = self.client.embeddings.create(
            model=self.config.dashscope_embedding_model,
            input=texts,
            dimensions=self.config.embedding_dimensions,
        )
        return [item.embedding for item in response.data]


class LocalHashEmbeddingClient:
    def __init__(self, dimensions: int = 384) -> None:
        self.dimensions = dimensions

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [_hash_embed(text, self.dimensions) for text in texts]


class LMEmbeddingClient:
    def __init__(
        self,
        api_key: str,
        config: AppConfig | None = None,
        client_factory: OpenAIClientFactory = _default_client_factory,
    ) -> None:
        self.config = config or AppConfig()
        self.client = client_factory(api_key, self.config.lm_base_url)

    def embed(self, texts: list[str]) -> list[list[float]]:
        response = self.client.embeddings.create(
            model=self.config.lm_embedding_model,
            input=texts,
        )
        return [item.embedding for item in response.data]


def _hash_embed(text: str, dimensions: int) -> list[float]:
    vector = [0.0] * dimensions
    tokens = re.findall(r"[\w\u4e00-\u9fff]+", text.lower())
    for token in tokens or [text]:
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        index = int.from_bytes(digest[:4], "big") % dimensions
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vector[index] += sign
    length = math.sqrt(sum(value * value for value in vector))
    if not length:
        return vector
    return [value / length for value in vector]


class DeepSeekChatClient:
    def __init__(
        self,
        api_key: str,
        config: AppConfig | None = None,
        client_factory: OpenAIClientFactory = _default_client_factory,
    ) -> None:
        self.config = config or AppConfig()
        self.client = client_factory(api_key, self.config.deepseek_base_url)

    def answer(self, messages: list[dict[str, str]]) -> str:
        response = self.client.chat.completions.create(
            model=self.config.deepseek_chat_model,
            messages=messages,
            temperature=0.2,
        )
        return response.choices[0].message.content or ""
