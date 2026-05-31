from game_rag_app.rag.config import AppConfig
from game_rag_app.rag.models import DashScopeEmbeddingClient, DeepSeekChatClient, LocalHashEmbeddingClient, LMEmbeddingClient


class FakeEmbeddingItem:
    def __init__(self, embedding: list[float]) -> None:
        self.embedding = embedding


class FakeEmbeddingResponse:
    def __init__(self) -> None:
        self.data = [FakeEmbeddingItem([0.1, 0.2]), FakeEmbeddingItem([0.3, 0.4])]


class FakeEmbeddings:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return FakeEmbeddingResponse()


class FakeChatMessage:
    content = "回答内容"


class FakeChoice:
    message = FakeChatMessage()


class FakeChatResponse:
    choices = [FakeChoice()]


class FakeCompletions:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return FakeChatResponse()


class FakeChat:
    def __init__(self) -> None:
        self.completions = FakeCompletions()


class FakeOpenAIClient:
    def __init__(self, api_key: str, base_url: str) -> None:
        self.api_key = api_key
        self.base_url = base_url
        self.embeddings = FakeEmbeddings()
        self.chat = FakeChat()


def test_dashscope_embedding_client_uses_configured_model() -> None:
    created: list[FakeOpenAIClient] = []

    def factory(api_key: str, base_url: str) -> FakeOpenAIClient:
        client = FakeOpenAIClient(api_key, base_url)
        created.append(client)
        return client

    config = AppConfig()
    client = DashScopeEmbeddingClient("dash-key", config=config, client_factory=factory)
    embeddings = client.embed(["a", "b"])

    assert created[0].api_key == "dash-key"
    assert created[0].base_url == config.dashscope_base_url
    assert embeddings == [[0.1, 0.2], [0.3, 0.4]]
    assert created[0].embeddings.calls[0]["model"] == "text-embedding-v4"
    assert created[0].embeddings.calls[0]["dimensions"] == 1024


def test_local_hash_embedding_client_is_deterministic_without_api() -> None:
    client = LocalHashEmbeddingClient(dimensions=32)

    first = client.embed(["空洞骑士 boss 攻略", "地图收集路线"])
    second = client.embed(["空洞骑士 boss 攻略"])

    assert len(first) == 2
    assert len(first[0]) == 32
    assert first[0] == second[0]
    assert any(value != 0 for value in first[0])


def test_lm_embedding_client_uses_local_openai_compatible_endpoint() -> None:
    created: list[FakeOpenAIClient] = []

    def factory(api_key: str, base_url: str) -> FakeOpenAIClient:
        client = FakeOpenAIClient(api_key, base_url)
        created.append(client)
        return client

    config = AppConfig()
    client = LMEmbeddingClient("lm-key", config=config, client_factory=factory)
    embeddings = client.embed(["测试A", "测试B"])

    assert created[0].api_key == "lm-key"
    assert created[0].base_url == "http://localhost:1234/v1"
    assert embeddings == [[0.1, 0.2], [0.3, 0.4]]
    assert created[0].embeddings.calls[0]["model"] == "text-embedding-bge-m3"
    assert created[0].embeddings.calls[0]["input"] == ["测试A", "测试B"]
    assert "dimensions" not in created[0].embeddings.calls[0]


def test_lm_embedding_client_uses_model_from_environment(monkeypatch) -> None:
    monkeypatch.setenv("LM_EMBEDDING_MODEL", "custom-local-embedding")
    created: list[FakeOpenAIClient] = []

    def factory(api_key: str, base_url: str) -> FakeOpenAIClient:
        client = FakeOpenAIClient(api_key, base_url)
        created.append(client)
        return client

    client = LMEmbeddingClient("lm-key", client_factory=factory)

    client.embed(["测试"])

    assert created[0].embeddings.calls[0]["model"] == "custom-local-embedding"


def test_deepseek_chat_client_uses_configured_model() -> None:
    created: list[FakeOpenAIClient] = []

    def factory(api_key: str, base_url: str) -> FakeOpenAIClient:
        client = FakeOpenAIClient(api_key, base_url)
        created.append(client)
        return client

    config = AppConfig()
    client = DeepSeekChatClient("deep-key", config=config, client_factory=factory)
    answer = client.answer([{"role": "user", "content": "hi"}])

    assert created[0].api_key == "deep-key"
    assert created[0].base_url == config.deepseek_base_url
    assert answer == "回答内容"
    assert created[0].chat.completions.calls[0]["model"] == "deepseek-v4-flash"
    assert created[0].chat.completions.calls[0]["temperature"] == 0.2
