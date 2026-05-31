from dataclasses import dataclass
from typing import Protocol

from game_rag_app.rag.prompts import SourceType, build_no_reference_message, build_qa_messages


@dataclass(frozen=True)
class RetrievedChunk:
    text: str
    score: float
    metadata: dict[str, str]


@dataclass(frozen=True)
class AnswerResult:
    answer: str
    citations: list[dict[str, str]]


class VectorStoreProtocol(Protocol):
    def query(self, collection_id: str, question: str, top_k: int) -> list[RetrievedChunk]:
        ...


class ChatClientProtocol(Protocol):
    def answer(self, messages: list[dict[str, str]]) -> str:
        ...


def answer_question(
    question: str,
    collection_id: str,
    collection_name: str,
    source_type: SourceType,
    wiki_home_url: str | None,
    vector_store: VectorStoreProtocol,
    chat_client: ChatClientProtocol,
    threshold: float = 0.15,
    top_k: int = 6,
) -> AnswerResult:
    chunks = [
        chunk
        for chunk in vector_store.query(collection_id, question, top_k)
        if chunk.score >= threshold
    ]
    if not chunks:
        return AnswerResult(
            answer=build_no_reference_message(source_type, wiki_home_url, collection_name),
            citations=[],
        )

    contexts = [chunk.text for chunk in chunks]
    messages = build_qa_messages(question, contexts, collection_id)
    answer = chat_client.answer(messages)
    return AnswerResult(answer=answer, citations=[chunk.metadata for chunk in chunks])
