from game_rag_app.rag.prompts import build_no_reference_message, build_qa_messages


def test_mediawiki_no_reference_message_includes_wiki_home() -> None:
    message = build_no_reference_message(
        source_type="wiki",
        wiki_home_url="https://arknights.huijiwiki.com/wiki/",
        knowledge_base_name="明日方舟",
    )

    assert "该内容目前没有参考" in message
    assert "https://arknights.huijiwiki.com/wiki/" in message


def test_docs_no_reference_message_suggests_source_documents() -> None:
    message = build_no_reference_message(
        source_type="docs",
        wiki_home_url=None,
        knowledge_base_name="空洞骑士-全攻略",
    )

    assert "当前知识库没有参考" in message
    assert "空洞骑士-全攻略" in message


def test_qa_prompt_requires_retrieved_context() -> None:
    messages = build_qa_messages(
        question="怎么培养前期角色？",
        contexts=["来源A：先升级核心角色。"],
        collection_name="wiki:arknights",
    )

    system_text = messages[0]["content"]
    assert "只能根据参考资料回答" in system_text
    assert "没有具体参考文献" in system_text
    assert messages[-1]["content"] == "怎么培养前期角色？"
