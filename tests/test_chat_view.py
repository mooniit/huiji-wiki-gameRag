import flet as ft

from game_rag_app.rag.retrieval import AnswerResult
from game_rag_app.storage.repositories import ChatMessage, KnowledgeBase
from game_rag_app.ui.chat_view import build_chat_view
from game_rag_app.ui.selection_state import SelectionState


class FakeChatController:
    def __init__(self) -> None:
        self.questions: list[tuple[str, str]] = []
        self.messages = [
            ChatMessage("docs:rag-demo", "assistant", "历史回答", citations=[{"file_name": "历史来源.txt"}]),
        ]

    def list_knowledge_bases(self):
        return [KnowledgeBase("docs:rag-demo", "docs", "RAG 测试用例", None, None)]

    def list_messages(self, collection_id: str):
        assert collection_id == "docs:rag-demo"
        return self.messages

    def ask(self, collection_id: str, question: str):
        self.questions.append((collection_id, question))
        self.messages.extend(
            [
                ChatMessage(collection_id, "user", question),
                ChatMessage(collection_id, "assistant", "测试回答"),
            ]
        )
        return AnswerResult(answer="测试回答", citations=[{"file_name": "测试-Boss.txt", "paragraph": "0"}])


class FailingChatController(FakeChatController):
    def ask(self, collection_id: str, question: str):
        raise RuntimeError("Error code: 502 - upstream unavailable")


def test_chat_view_sends_question_to_selected_knowledge_base() -> None:
    controller = FakeChatController()
    view = build_chat_view(chat_controller=controller)
    input_field = _find_text_field(view)
    send_button = _find_button_with_text(view, "发送")

    input_field.value = "假骑士怎么打？"
    send_button.on_click(None)

    assert controller.questions == [("docs:rag-demo", "假骑士怎么打？")]
    texts = _collect_text_values(view)
    assert "测试回答" in texts
    assert "参考资料" in texts
    assert "来源：测试-Boss.txt #0" in texts


def test_chat_view_switches_when_selection_state_changes() -> None:
    controller = FakeChatController()
    selection_state = SelectionState()
    view = build_chat_view(chat_controller=controller, selection_state=selection_state)

    selection_state.select("docs:rag-demo")

    assert _find_dropdowns(view) == []
    assert "当前会话：RAG 测试用例" in _collect_text_values(view)
    assert any("自定义文档知识库：仅检索该知识库内的文件内容。" in text for text in _collect_text_values(view))
    assert "历史回答" in _collect_text_values(view)
    assert "参考资料" in _collect_text_values(view)
    assert "来源：历史来源.txt" in _collect_text_values(view)


def test_chat_view_renders_assistant_answer_as_markdown() -> None:
    controller = FakeChatController()
    controller.messages = [ChatMessage("docs:rag-demo", "assistant", "**加粗回答**")]

    view = build_chat_view(chat_controller=controller)

    markdown_controls = [item for item in _walk_controls(view) if isinstance(item, ft.Markdown)]
    assert any("**加粗回答**" in str(markdown.value) for markdown in markdown_controls)


def test_chat_view_citations_are_collapsed_by_default() -> None:
    controller = FakeChatController()
    view = build_chat_view(chat_controller=controller)
    input_field = _find_text_field(view)

    input_field.value = "假骑士怎么打？"
    input_field.on_submit(None)

    citation_tiles = [
        item
        for item in _walk_controls(view)
        if isinstance(item, ft.ExpansionTile) and "参考资料" in _collect_text_values(item)
    ]
    assert citation_tiles
    assert all(not tile.expanded for tile in citation_tiles)


def test_chat_view_user_messages_are_right_aligned() -> None:
    controller = FakeChatController()
    view = build_chat_view(chat_controller=controller)
    input_field = _find_text_field(view)
    input_field.value = "假骑士怎么打？"

    _find_button_with_text(view, "发送").on_click(None)

    user_rows = [
        item
        for item in _walk_controls(view)
        if isinstance(item, ft.Row) and item.alignment == ft.MainAxisAlignment.END
    ]
    assert any("假骑士怎么打？" in _collect_text_values(row) for row in user_rows)


def test_chat_view_enter_key_sends_question() -> None:
    controller = FakeChatController()
    view = build_chat_view(chat_controller=controller)
    input_field = _find_text_field(view)

    input_field.value = "地图怎么走？"
    input_field.on_submit(None)

    assert controller.questions == [("docs:rag-demo", "地图怎么走？")]


def test_chat_view_shows_friendly_502_error() -> None:
    view = build_chat_view(chat_controller=FailingChatController())
    input_field = _find_text_field(view)

    input_field.value = "会报错的问题"
    input_field.on_submit(None)

    assert any("问答模型服务返回 502" in text for text in _collect_text_values(view))


def _find_dropdowns(control) -> list[ft.Dropdown]:
    return [item for item in _walk_controls(control) if isinstance(item, ft.Dropdown)]


def _find_text_field(control) -> ft.TextField:
    for item in _walk_controls(control):
        if isinstance(item, ft.TextField):
            return item
    raise AssertionError("TextField not found")


def _find_button_with_text(control, text: str):
    for item in _walk_controls(control):
        if isinstance(item, (ft.TextButton, ft.ElevatedButton, ft.OutlinedButton)):
            label = getattr(item, "text", None)
            content = getattr(item, "content", None)
            if label == text or content == text or text in _collect_text_values(item):
                return item
    raise AssertionError(f"Button not found: {text}")


def _collect_text_values(control) -> list[str]:
    values: list[str] = []
    for item in _walk_controls(control):
        if isinstance(item, ft.Text) and item.value is not None:
            values.append(str(item.value))
        if isinstance(item, ft.Markdown) and item.value is not None:
            values.append(str(item.value))
    return values


def _walk_controls(control):
    yield control
    content = getattr(control, "content", None)
    if content is not None:
        yield from _walk_controls(content)
    title = getattr(control, "title", None)
    if isinstance(title, ft.Control):
        yield from _walk_controls(title)
    for child in getattr(control, "controls", []) or []:
        yield from _walk_controls(child)
    for action in getattr(control, "actions", []) or []:
        yield from _walk_controls(action)
