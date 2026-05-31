import sqlite3

from game_rag_app.rag.retrieval import AnswerResult, answer_question
from game_rag_app.storage.repositories import ChatMessage, ChatRepository, KnowledgeBase, KnowledgeBaseRepository


class ChatController:
    def __init__(self, conn: sqlite3.Connection, vector_store, chat_client) -> None:
        self.knowledge_bases = KnowledgeBaseRepository(conn)
        self.chats = ChatRepository(conn)
        self.vector_store = vector_store
        self.chat_client = chat_client

    def list_knowledge_bases(self) -> list[KnowledgeBase]:
        return self.knowledge_bases.list_knowledge_bases()

    def list_messages(self, collection_id: str) -> list[ChatMessage]:
        return self.chats.list_messages(collection_id)

    def ask(self, collection_id: str, question: str) -> AnswerResult:
        cleaned_question = question.strip()
        if not cleaned_question:
            raise ValueError("问题不能为空")
        knowledge_base = self.knowledge_bases.get_by_collection_id(collection_id)
        if knowledge_base is None:
            raise ValueError("请选择一个已加载的知识库")
        result = answer_question(
            question=cleaned_question,
            collection_id=knowledge_base.collection_id,
            collection_name=knowledge_base.name,
            source_type=knowledge_base.source_type,
            wiki_home_url=knowledge_base.home_url,
            vector_store=self.vector_store,
            chat_client=self.chat_client,
        )
        self.chats.add_message(knowledge_base.collection_id, "user", cleaned_question)
        self.chats.add_message(knowledge_base.collection_id, "assistant", result.answer, citations=result.citations)
        return result
