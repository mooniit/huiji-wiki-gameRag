from game_rag_app.rag.retrieval import RetrievedChunk, answer_question


class FakeVectorStore:
    def __init__(self) -> None:
        self.queries: list[tuple[str, str, int]] = []

    def query(self, collection_id: str, question: str, top_k: int) -> list[RetrievedChunk]:
        self.queries.append((collection_id, question, top_k))
        return [
            RetrievedChunk(
                text="先锋干员可以优先培养费用回复能力。",
                score=0.82,
                metadata={"title": "新手攻略", "url": "https://example.com"},
            )
        ]


class FakeChatClient:
    def answer(self, messages: list[dict[str, str]]) -> str:
        assert "先锋干员可以优先培养费用回复能力" in messages[1]["content"]
        return "建议优先培养费用回复能力。"


def test_answer_question_uses_active_collection_only() -> None:
    store = FakeVectorStore()
    result = answer_question(
        question="先锋怎么培养？",
        collection_id="wiki:arknights",
        collection_name="明日方舟",
        source_type="wiki",
        wiki_home_url="https://arknights.huijiwiki.com/wiki/",
        vector_store=store,
        chat_client=FakeChatClient(),
        threshold=0.5,
    )

    assert store.queries == [("wiki:arknights", "先锋怎么培养？", 6)]
    assert result.answer == "建议优先培养费用回复能力。"
    assert result.citations[0]["title"] == "新手攻略"


def test_answer_question_no_reference_fallback() -> None:
    class EmptyStore(FakeVectorStore):
        def query(self, collection_id: str, question: str, top_k: int) -> list[RetrievedChunk]:
            return []

    result = answer_question(
        question="不存在的问题？",
        collection_id="wiki:arknights",
        collection_name="明日方舟",
        source_type="wiki",
        wiki_home_url="https://arknights.huijiwiki.com/wiki/",
        vector_store=EmptyStore(),
        chat_client=FakeChatClient(),
        threshold=0.5,
    )

    assert "该内容目前没有参考" in result.answer


def test_answer_question_accepts_moderate_local_embedding_score() -> None:
    class ModerateScoreStore(FakeVectorStore):
        def query(self, collection_id: str, question: str, top_k: int) -> list[RetrievedChunk]:
            return [
                RetrievedChunk(
                    text="攻略地图包含路线信息。",
                    score=0.29,
                    metadata={"title": "攻略地图"},
                )
            ]

    class AnyContextChatClient:
        def answer(self, messages: list[dict[str, str]]) -> str:
            assert "攻略地图包含路线信息" in messages[1]["content"]
            return "可以参考攻略地图。"

    result = answer_question(
        question="地图怎么走？",
        collection_id="wiki:jojo7th",
        collection_name="第七位替身使者维基",
        source_type="wiki",
        wiki_home_url="https://jojo7th.huijiwiki.com/",
        vector_store=ModerateScoreStore(),
        chat_client=AnyContextChatClient(),
    )

    assert result.answer == "可以参考攻略地图。"
    assert result.citations[0]["title"] == "攻略地图"
