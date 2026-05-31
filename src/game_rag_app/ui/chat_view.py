import flet as ft

from game_rag_app.storage.repositories import ChatMessage, KnowledgeBase
from game_rag_app.ui.chat_controller import ChatController
from game_rag_app.ui.selection_state import SelectionState


def _border(color: ft.Colors = ft.Colors.GREY_300, width: int = 1) -> ft.Border:
    side = ft.BorderSide(width, color)
    return ft.Border(left=side, top=side, right=side, bottom=side)


def build_chat_view(
    page: ft.Page | None = None,
    chat_controller: ChatController | None = None,
    selection_state: SelectionState | None = None,
) -> ft.Control:
    title = ft.Text("当前会话：请选择或加载一个游戏/知识库", size=20, weight=ft.FontWeight.BOLD)
    subtitle = ft.Text("右侧只检索当前 collection，游戏和自定义知识库互相隔离。", size=12, color=ft.Colors.GREY_700)
    status = ft.Text("", size=12, color=ft.Colors.BLUE_700)
    messages_list = ft.Column(spacing=10)
    input_field = ft.TextField(hint_text="只向当前知识库提问", expand=True, on_submit=lambda _e: send_question())
    active_bases: dict[str, KnowledgeBase] = {}
    active_collection_id: str | None = None

    def set_status(message: str, color: ft.Colors = ft.Colors.BLUE_700) -> None:
        status.value = message
        status.color = color
        if page:
            page.update()

    def render_messages(messages: list[ChatMessage], knowledge_base: KnowledgeBase | None = None) -> None:
        messages_list.controls.clear()
        if knowledge_base:
            messages_list.controls.append(_assistant_bubble(_intro_message(knowledge_base)))
        if not messages:
            messages_list.controls.append(_assistant_bubble("请选择左侧知识库开始问答。"))
            messages_list.controls.append(_assistant_bubble("引用会显示页面标题/URL/命中文本片段，或文档名/页码/段落号。"))
            return
        for message in messages:
            if message.role == "user":
                messages_list.controls.append(_user_bubble(message.content))
            else:
                messages_list.controls.append(_assistant_bubble(message.content))
                if message.citations:
                    messages_list.controls.append(_citation_block(message.citations))

    def refresh_knowledge_bases(_event=None) -> None:
        nonlocal active_collection_id
        active_bases.clear()
        if not chat_controller:
            render_messages([])
            return
        knowledge_bases = chat_controller.list_knowledge_bases()
        for item in knowledge_bases:
            active_bases[item.collection_id] = item
        if knowledge_bases and active_collection_id not in active_bases:
            active_collection_id = knowledge_bases[0].collection_id
        if not knowledge_bases:
            active_collection_id = None
            title.value = "当前会话：暂无可用知识库"
            render_messages([])
        else:
            load_selected_history()
        if page:
            page.update()

    def load_selected_history(_event=None) -> None:
        collection_id = active_collection_id
        if not chat_controller or not collection_id:
            render_messages([])
            return
        knowledge_base = active_bases.get(collection_id)
        if knowledge_base:
            title.value = f"当前会话：{knowledge_base.name}"
        render_messages(chat_controller.list_messages(collection_id), knowledge_base)
        if page:
            page.update()

    def select_collection(collection_id: str) -> None:
        nonlocal active_collection_id
        active_collection_id = collection_id
        if collection_id not in active_bases:
            refresh_knowledge_bases()
            active_collection_id = collection_id
        load_selected_history()

    def send_question(_event=None) -> None:
        collection_id = active_collection_id
        question = (input_field.value or "").strip()
        if not chat_controller or not collection_id:
            set_status("请先选择一个已加载的知识库。", ft.Colors.RED_700)
            return
        if not question:
            set_status("请输入问题。", ft.Colors.RED_700)
            return
        input_field.value = ""
        messages_list.controls.append(_user_bubble(question))
        set_status("正在回答，请稍候...")
        if page and hasattr(page, "run_thread"):
            page.run_thread(answer_in_background, collection_id, question)
            return
        answer_in_background(collection_id, question)

    def answer_in_background(collection_id: str, question: str) -> None:
        try:
            result = chat_controller.ask(collection_id, question)
        except Exception as exc:
            set_status(_friendly_chat_error(exc), ft.Colors.RED_700)
            return
        messages_list.controls.append(_assistant_bubble(result.answer))
        if result.citations:
            messages_list.controls.append(_citation_block(result.citations))
        set_status("回答完成。")

    refresh_knowledge_bases()
    if selection_state:
        selection_state.subscribe(select_collection)

    return ft.Container(
        width=900,
        bgcolor=ft.Colors.WHITE,
        border=_border(ft.Colors.GREY_300),
        border_radius=8,
        padding=16,
        content=ft.Column(
            expand=True,
            spacing=12,
            controls=[
                ft.Column(spacing=4, controls=[title, subtitle]),
                ft.Row(controls=[ft.OutlinedButton("刷新知识库列表", icon=ft.Icons.REFRESH, on_click=refresh_knowledge_bases)]),
                ft.Container(
                    expand=True,
                    border=_border(ft.Colors.GREY_200),
                    border_radius=8,
                    padding=12,
                    content=ft.Column(spacing=10, controls=[messages_list], scroll=ft.ScrollMode.AUTO),
                ),
                status,
                ft.Row(
                    controls=[
                        input_field,
                        ft.ElevatedButton("发送", icon=ft.Icons.SEND, on_click=send_question),
                    ],
                ),
            ],
        ),
    )


def _assistant_bubble(text: str) -> ft.Control:
    return ft.Container(
        bgcolor=ft.Colors.GREY_50,
        border=_border(ft.Colors.GREY_200),
        border_radius=8,
        padding=10,
        content=ft.Markdown(text, selectable=True),
    )


def _user_bubble(text: str) -> ft.Control:
    return ft.Row(
        alignment=ft.MainAxisAlignment.END,
        controls=[
            ft.Container(
                bgcolor=ft.Colors.BLUE_50,
                border=_border(ft.Colors.BLUE_100),
                border_radius=8,
                padding=10,
                content=ft.Text(text),
            )
        ],
    )


def _citation_block(citations: list[dict[str, str]]) -> ft.Control:
    return ft.ExpansionTile(
        title=ft.Text("参考资料"),
        leading=ft.Icons.EXPAND_MORE,
        expanded=False,
        maintain_state=True,
        controls=[
            ft.Container(
                bgcolor=ft.Colors.AMBER_50,
                border=_border(ft.Colors.AMBER_200),
                border_radius=8,
                padding=8,
                content=ft.Column(controls=[ft.Text(_citation_label(citation), size=12, color=ft.Colors.BROWN_700) for citation in citations]),
            )
        ],
    )


def _citation_label(citation: dict[str, str]) -> str:
    source = citation.get("title") or citation.get("file_name") or citation.get("url") or "未知来源"
    locator = citation.get("paragraph") or citation.get("url") or ""
    return f"来源：{source}{f' #{locator}' if locator else ''}"


def _intro_message(knowledge_base: KnowledgeBase) -> str:
    if knowledge_base.source_type == "wiki" and knowledge_base.home_url:
        return f"站点介绍\nWiki 首页：{knowledge_base.home_url}\n这段介绍只作为界面默认消息展示，不进入后续 RAG 上下文。"
    return "站点介绍\n自定义文档知识库：仅检索该知识库内的文件内容。"


def _friendly_chat_error(error: Exception) -> str:
    message = str(error)
    if "502" in message:
        return "问答模型服务返回 502，可能是本地或远程 LLM 服务临时不可用。请稍后重试，或检查问答模型服务状态。"
    return message
