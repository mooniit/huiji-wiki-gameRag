from typing import Literal


SourceType = Literal["wiki", "docs"]


def build_no_reference_message(
    source_type: SourceType,
    wiki_home_url: str | None,
    knowledge_base_name: str,
) -> str:
    if source_type == "wiki":
        return f"该内容目前没有参考，可自行进入该游戏 Wiki 搜索：{wiki_home_url}"
    return f"当前知识库没有参考：{knowledge_base_name}。请检查源文档，或上传更相关的资料。"


def build_qa_messages(
    question: str,
    contexts: list[str],
    collection_name: str,
) -> list[dict[str, str]]:
    context_text = "\n\n".join(contexts)
    system_prompt = (
        "你是一个游戏攻略 RAG 助手。只能根据参考资料回答。"
        "如果没有具体参考文献，必须说明该内容目前没有参考，"
        "不要编造来源、数值、角色机制或攻略结论。"
        f"当前知识库：{collection_name}"
    )
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"参考资料：\n{context_text}"},
        {"role": "user", "content": question},
    ]
