from pathlib import Path
import re
import sqlite3

from game_rag_app.sources.documents import DocumentIndexingService, IndexingResult
from game_rag_app.storage.repositories import Document, DocumentRepository, KnowledgeBase, KnowledgeBaseRepository


class DocumentKnowledgeBaseController:
    def __init__(self, conn: sqlite3.Connection, vector_store) -> None:
        self.knowledge_bases = KnowledgeBaseRepository(conn)
        self.documents = DocumentRepository(conn)
        self.indexing = DocumentIndexingService(conn, vector_store)

    def create_knowledge_base(self, name: str) -> KnowledgeBase:
        cleaned_name = name.strip()
        if not cleaned_name:
            raise ValueError("知识库名称不能为空")
        return self.knowledge_bases.create_docs_kb(_slugify(cleaned_name), cleaned_name)

    def list_knowledge_bases(self) -> list[KnowledgeBase]:
        return [item for item in self.knowledge_bases.list_knowledge_bases() if item.source_type == "docs"]

    def list_documents(self, collection_id: str) -> list[Document]:
        return self.documents.list_documents(collection_id)

    def upload_files(self, collection_id: str, paths: list[Path]) -> IndexingResult:
        knowledge_base_id = _knowledge_base_id_from_collection(collection_id)
        return self.indexing.index_files(knowledge_base_id, paths)

    def create_demo_knowledge_base(self) -> tuple[KnowledgeBase, IndexingResult]:
        knowledge_base_id = "rag-demo"
        existing = self.knowledge_bases.get_by_collection_id(f"docs:{knowledge_base_id}")
        knowledge_base = existing or self.knowledge_bases.create_docs_kb(knowledge_base_id, "RAG 测试用例")
        result = self.indexing.index_text_documents(
            knowledge_base_id,
            [
                (
                    "测试-空洞骑士-地图.txt",
                    "遗忘十字路是测试知识库中的起始区域。建议先获取地图、羽毛笔和指南针，再向苍绿之径推进。"
                    "如果玩家迷路，可以优先寻找制图师的哼唱声，并在长椅处更新地图。" * 8,
                ),
                (
                    "测试-空洞骑士-Boss.txt",
                    "假骑士是测试知识库中的早期 Boss。推荐观察跳跃和落锤节奏，在冲击波结束后靠近输出。"
                    "血量不足时先拉开距离治疗，不要贪刀。" * 8,
                ),
            ],
        )
        return knowledge_base, result

    def delete_documents(self, collection_id: str, document_ids: list[int]) -> None:
        knowledge_base_id = _knowledge_base_id_from_collection(collection_id)
        self.indexing.delete_documents(knowledge_base_id, document_ids)


def _knowledge_base_id_from_collection(collection_id: str) -> str:
    if not collection_id.startswith("docs:"):
        raise ValueError(f"不是文档知识库 collection：{collection_id}")
    return collection_id.removeprefix("docs:")


def _slugify(name: str) -> str:
    normalized = re.sub(r"\s+", "-", name.strip().lower())
    normalized = re.sub(r"[^0-9a-zA-Z\u4e00-\u9fff_-]+", "", normalized)
    return normalized or "knowledge-base"
