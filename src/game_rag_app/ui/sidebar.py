from pathlib import Path

import flet as ft

from game_rag_app.storage.repositories import KnowledgeBase
from game_rag_app.ui.document_controller import DocumentKnowledgeBaseController
from game_rag_app.ui.mediawiki_controller import MediaWikiController
from game_rag_app.ui.selection_state import SelectionState


MEDIAWIKI_UNLOADED_GROUPS = ("网游与手游", "单机与桌游")


def _get_or_create_file_picker(page) -> ft.FilePicker:
    for service in page.services:
        if isinstance(service, ft.FilePicker):
            return service
    picker = ft.FilePicker()
    page.services.append(picker)
    page.update()
    return picker


def _file_paths_from_picker_result(files) -> list[Path]:
    return [Path(file.path) for file in files if getattr(file, "path", None)]


def _border(color: ft.Colors = ft.Colors.GREY_300, width: int = 1) -> ft.Border:
    side = ft.BorderSide(width, color)
    return ft.Border(left=side, top=side, right=side, bottom=side)


def build_sidebar(
    page: ft.Page | None = None,
    document_controller: DocumentKnowledgeBaseController | None = None,
    mediawiki_controller: MediaWikiController | None = None,
    selection_state: SelectionState | None = None,
) -> ft.Control:
    tabs = ft.Tabs(
        content=ft.Column(
            expand=True,
            controls=[
                ft.TabBar(
                    tabs=[
                        ft.Tab(label="MediaWiki", icon=ft.Icons.PUBLIC),
                        ft.Tab(label="文档", icon=ft.Icons.DESCRIPTION),
                        ft.Tab(label="爬虫", icon=ft.Icons.TRAVEL_EXPLORE),
                    ],
                    scrollable=False,
                    tab_alignment=ft.TabAlignment.FILL,
                    indicator_color=ft.Colors.BLUE,
                    indicator_thickness=3,
                    label_color=ft.Colors.BLUE,
                    unselected_label_color=ft.Colors.GREY_600,
                ),
                ft.TabBarView(
                    expand=True,
                    controls=[
                        _mediawiki_tab(page, mediawiki_controller, selection_state),
                        _documents_tab(page, document_controller, selection_state),
                        _crawler_tab(),
                    ],
                ),
            ],
        ),
        length=3,
        selected_index=0,
        expand=True,
    )
    return ft.Container(
        width=304,
        bgcolor=ft.Colors.WHITE,
        border=_border(ft.Colors.GREY_300),
        border_radius=8,
        padding=0,
        content=tabs,
    )


def _mediawiki_tab(
    page: ft.Page | None = None,
    mediawiki_controller: MediaWikiController | None = None,
    selection_state: SelectionState | None = None,
) -> ft.Control:
    search_field = ft.TextField(label="搜索站内游戏", prefix_icon=ft.Icons.SEARCH)
    status = ft.Text("", size=12, color=ft.Colors.BLUE_700)
    loading_indicator = ft.ProgressBar(visible=False)
    loaded_list = ft.Column(spacing=8)
    unloaded_list = ft.Column(spacing=8)

    def set_status(message: str, color: ft.Colors = ft.Colors.BLUE_700) -> None:
        status.value = message
        status.color = color
        if page:
            page.update()

    def refresh_games(_event=None) -> None:
        loaded_list.controls.clear()
        unloaded_list.controls.clear()
        if not mediawiki_controller:
            loaded_list.controls.extend(
                [
                    _game_tile("明日方舟", "已索引 1,246 条文本块", loaded=True),
                    _game_tile("原神", "上次刷新：今天", loaded=True),
                ]
            )
            unloaded_list.controls.extend(
                [
                    _game_tile("泰拉瑞亚", "点击后确认是否加载", loaded=False),
                    _game_tile("星露谷物语", "借用首页图标，半透明显示", loaded=False),
                ]
            )
            return

        try:
            state = mediawiki_controller.discover_games()
        except Exception as exc:
            set_status(str(exc), ft.Colors.RED_700)
            return

        query = (search_field.value or "").strip().lower()
        loaded_games = [game for game in state.loaded_games if not query or query in game.name.lower()]
        unloaded_games = [game for game in state.unloaded_games if not query or query in game.name.lower()]
        if not loaded_games:
            loaded_list.controls.append(ft.Text("暂无已加载游戏。", size=12, color=ft.Colors.GREY_700))
        for game in loaded_games:
            loaded_list.controls.append(
                _game_tile(
                    game.name,
                    "已加载，点击右侧会话区提问",
                    loaded=True,
                    icon_url=game.icon_url,
                    on_click=lambda _e, item=game: select_game(item),
                    on_delete=lambda _e, item=game: confirm_delete(item),
                )
            )
        if not unloaded_games:
            unloaded_list.controls.append(ft.Text("暂无未加载游戏。", size=12, color=ft.Colors.GREY_700))
        for group_name in MEDIAWIKI_UNLOADED_GROUPS:
            grouped_games = [game for game in unloaded_games if (game.category or "") == group_name]
            if not grouped_games:
                continue
            unloaded_list.controls.append(
                ft.ExpansionTile(
                    title=ft.Text(group_name),
                    leading=ft.Icons.EXPAND_MORE,
                    expanded=True,
                    maintain_state=True,
                    controls=[
                        _game_tile(
                            game.name,
                            "点击后确认是否加载",
                            loaded=False,
                            icon_url=game.icon_url,
                            on_click=lambda _e, item=game: confirm_load(item),
                        )
                        for game in grouped_games
                    ],
                )
            )
        if page:
            page.update()

    def confirm_load(game) -> None:
        def close_dialog(_event=None) -> None:
            if page:
                dialog.open = False
                page.update()

        def load_game(_event=None) -> None:
            close_dialog()
            loading_indicator.visible = True
            set_status(f"正在加载“{game.name}”知识库，请勿关闭界面。正在发现页面、清洗分块并写入本地向量库...")
            if page and hasattr(page, "run_thread"):
                page.run_thread(load_game_in_background)
                return
            load_game_in_background()

        def load_game_in_background() -> None:
            try:
                result = mediawiki_controller.load_game(game)
            except Exception as exc:
                loading_indicator.visible = False
                set_status(str(exc), ft.Colors.RED_700)
                return
            loading_indicator.visible = False
            refresh_games()
            select_game(game)
            set_status(_load_result_message(game.name, result))

        if not page:
            load_game()
            return
        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text("确认加载"),
            content=ft.Text(f"是否要加载“{game.name}”的内容？"),
            actions=[
                ft.TextButton("取消", on_click=close_dialog),
                ft.ElevatedButton("加载", icon=ft.Icons.DOWNLOAD, on_click=load_game),
            ],
        )
        page.overlay.append(dialog)
        dialog.open = True
        page.update()

    def delete_loaded_game(game) -> None:
        try:
            mediawiki_controller.delete_game(game)
        except Exception as exc:
            set_status(str(exc), ft.Colors.RED_700)
            return
        refresh_games()
        set_status(f"已删除：{game.name}")

    def select_game(game) -> None:
        if selection_state:
            selection_state.select(f"wiki:{game.slug}")

    def confirm_delete(game) -> None:
        def close_dialog(_event=None) -> None:
            if page:
                dialog.open = False
                page.update()

        def delete_game(_event=None) -> None:
            close_dialog()
            delete_loaded_game(game)

        if not page:
            delete_loaded_game(game)
            return
        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(f"确认删除“{game.name}”知识库"),
            content=ft.Text("这会删除本地向量数据，并将该游戏退回未加载列表。"),
            actions=[
                ft.TextButton("取消", on_click=close_dialog),
                ft.ElevatedButton(
                    "删除",
                    icon=ft.Icons.DELETE_OUTLINE,
                    color=ft.Colors.WHITE,
                    bgcolor=ft.Colors.RED_600,
                    on_click=delete_game,
                ),
            ],
        )
        page.overlay.append(dialog)
        dialog.open = True
        page.update()

    refresh_games()
    return _tab_body(
        [
            search_field,
            ft.Row(
                controls=[
                    ft.ElevatedButton("加载选中游戏", icon=ft.Icons.DOWNLOAD),
                    ft.OutlinedButton("刷新知识库", icon=ft.Icons.REFRESH, on_click=refresh_games),
                ],
                wrap=True,
            ),
            status,
            loading_indicator,
            _section_title("已加载游戏"),
            loaded_list,
            _section_title("未加载游戏"),
            unloaded_list,
        ]
    )


def _documents_tab(
    page: ft.Page | None,
    document_controller: DocumentKnowledgeBaseController | None,
    selection_state: SelectionState | None = None,
) -> ft.Control:
    name_field = ft.TextField(label="新建知识库", hint_text="例如：空洞骑士-全攻略")
    status = ft.Text("", size=12, color=ft.Colors.BLUE_700)
    kb_list = ft.Column(spacing=10)

    def set_status(message: str, color: ft.Colors = ft.Colors.BLUE_700) -> None:
        status.value = message
        status.color = color
        if page:
            page.update()

    def refresh_kbs() -> None:
        kb_list.controls.clear()
        if document_controller:
            knowledge_bases = document_controller.list_knowledge_bases()
            if not knowledge_bases:
                kb_list.controls.append(ft.Text("暂无自定义知识库。", size=12, color=ft.Colors.GREY_700))
            for knowledge_base in knowledge_bases:
                kb_list.controls.append(
                    _knowledge_base_card_from_model(
                        page,
                        document_controller,
                        knowledge_base,
                        set_status,
                        refresh_kbs,
                        selection_state,
                    )
                )
        else:
            kb_list.controls.extend(
                [
                    _knowledge_base_card("空洞骑士-全攻略", "12 个文件 / 已去重 / 3,842 条文本块"),
                    _knowledge_base_card("Boss 专题资料", "5 个文件 / 支持 .txt 与 .pdf"),
                ]
            )

    def create_kb(_event) -> None:
        if not document_controller:
            set_status("文档控制器尚未初始化。", ft.Colors.RED_700)
            return
        try:
            created = document_controller.create_knowledge_base(name_field.value or "")
        except Exception as exc:
            set_status(str(exc), ft.Colors.RED_700)
            return
        name_field.value = ""
        refresh_kbs()
        set_status(f"已创建知识库：{created.name}")

    def create_demo_kb(_event) -> None:
        if not document_controller:
            set_status("文档控制器尚未初始化。", ft.Colors.RED_700)
            return
        try:
            knowledge_base, result = document_controller.create_demo_knowledge_base()
        except Exception as exc:
            set_status(str(exc), ft.Colors.RED_700)
            return
        refresh_kbs()
        set_status(
            f"已创建测试知识库：{knowledge_base.name}，新增 {result.added_files} 个文件、{result.added_chunks} 个文本块。"
        )
        if selection_state:
            selection_state.select(knowledge_base.collection_id)

    refresh_kbs()
    return _tab_body(
        [
            name_field,
            ft.Container(
                bgcolor=ft.Colors.AMBER_50,
                border=_border(ft.Colors.AMBER_200),
                border_radius=8,
                padding=10,
                content=ft.Text(
                    "建议按游戏、版本、玩法类型建立知识库，分类越清楚，RAG 命中越稳定。",
                    size=12,
                    color=ft.Colors.BROWN_700,
                ),
            ),
            ft.ElevatedButton("新建知识库", icon=ft.Icons.CREATE_NEW_FOLDER, on_click=create_kb),
            ft.OutlinedButton("创建测试用例", icon=ft.Icons.BUG_REPORT, on_click=create_demo_kb),
            status,
            _section_title("已有知识库"),
            kb_list,
        ]
    )


def _knowledge_base_card_from_model(
    page: ft.Page | None,
    controller: DocumentKnowledgeBaseController,
    knowledge_base: KnowledgeBase,
    set_status,
    refresh_kbs,
    selection_state: SelectionState | None = None,
) -> ft.Control:
    documents = controller.list_documents(knowledge_base.collection_id)
    selected: dict[int, ft.Checkbox] = {}

    async def upload_files(_event) -> None:
        if not page:
            set_status("当前环境无法打开文件选择器。", ft.Colors.RED_700)
            return
        try:
            picker = _get_or_create_file_picker(page)
            files = await picker.pick_files(
                dialog_title=f"上传到 {knowledge_base.name}",
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["txt", "pdf"],
                allow_multiple=True,
            )
            if not files:
                return
            result = controller.upload_files(knowledge_base.collection_id, _file_paths_from_picker_result(files))
            refresh_kbs()
            set_status(
                f"新增 {result.added_files} 个文件，跳过重复文件 {result.duplicate_files} 个，"
                f"跳过重复内容 {result.duplicate_contents} 个。"
            )
        except Exception as exc:
            set_status(str(exc), ft.Colors.RED_700)

    def delete_selected(_event) -> None:
        selected_ids = [document_id for document_id, checkbox in selected.items() if checkbox.value]
        if not selected_ids:
            set_status("请先展开文件列表并选择要删除的文件。", ft.Colors.RED_700)
            return
        try:
            controller.delete_documents(knowledge_base.collection_id, selected_ids)
            refresh_kbs()
            set_status(f"已删除 {len(selected_ids)} 个文件。")
        except Exception as exc:
            set_status(str(exc), ft.Colors.RED_700)

    file_rows: list[ft.Control] = []
    if documents:
        for document in documents:
            checkbox = ft.Checkbox()
            selected[document.id] = checkbox
            file_rows.append(
                ft.Row(
                    controls=[
                        checkbox,
                        ft.Text(document.file_name, expand=True),
                        ft.Text(document.file_hash[:8], size=11, color=ft.Colors.GREY_600),
                    ]
                )
            )
    else:
        file_rows.append(ft.Text("暂无文件。", size=12, color=ft.Colors.GREY_700))

    subtitle = f"{len(documents)} 个文件 / 支持 .txt 与 .pdf"
    return ft.Container(
        border=_border(ft.Colors.GREY_300),
        border_radius=8,
        padding=10,
        on_click=lambda _e: selection_state.select(knowledge_base.collection_id) if selection_state else None,
        content=ft.Column(
            spacing=8,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                    controls=[
                        ft.Column(
                            spacing=2,
                            expand=True,
                            controls=[
                                ft.Text(knowledge_base.name, weight=ft.FontWeight.BOLD),
                                ft.Text(subtitle, size=12, color=ft.Colors.GREY_700),
                            ],
                        ),
                        ft.TextButton("删除库", icon=ft.Icons.DELETE_OUTLINE),
                    ],
                ),
                ft.Row(
                    controls=[
                        ft.OutlinedButton("批量上传文件", icon=ft.Icons.UPLOAD_FILE, on_click=upload_files),
                        ft.OutlinedButton("删除选中文件", icon=ft.Icons.DELETE, on_click=delete_selected),
                    ],
                    wrap=True,
                ),
                ft.ExpansionTile(
                    title="展开文件列表",
                    leading=ft.Icons.EXPAND_MORE,
                    controls=file_rows,
                    expanded=False,
                    maintain_state=True,
                ),
            ],
        ),
    )


def _crawler_tab() -> ft.Control:
    return _tab_body(
        [
            ft.TextField(label="游戏名", prefix_icon=ft.Icons.SPORTS_ESPORTS),
            ft.TextField(label="网页 URL", prefix_icon=ft.Icons.LINK),
            ft.Container(
                bgcolor=ft.Colors.GREY_100,
                border=_border(ft.Colors.GREY_300),
                border_radius=8,
                padding=10,
                content=ft.Text("爬虫入口第一版仅占位，不实现抓取。", size=12),
            ),
            ft.OutlinedButton("保存占位配置", icon=ft.Icons.SAVE),
        ]
    )


def _tab_body(controls: list[ft.Control]) -> ft.Control:
    return ft.Container(
        padding=12,
        content=ft.Column(
            controls=controls,
            spacing=10,
            scroll=ft.ScrollMode.AUTO,
        ),
    )


def _load_result_message(game_name: str, result) -> str:
    indexed_pages = getattr(result, "indexed_pages", None)
    added_chunks = getattr(result, "added_chunks", None)
    if indexed_pages is None or added_chunks is None:
        return f"已加载：{game_name}"
    return f"已加载：{game_name}，索引 {indexed_pages} 个页面、{added_chunks} 个文本块"


def _section_title(text: str) -> ft.Control:
    return ft.Container(
        padding=ft.Padding(left=0, top=8, right=0, bottom=0),
        content=ft.Text(text, weight=ft.FontWeight.BOLD),
    )


def _game_tile(
    title: str,
    subtitle: str,
    loaded: bool,
    icon_url: str | None = None,
    on_click=None,
    on_delete=None,
) -> ft.Control:
    icon_content: ft.Control
    if icon_url:
        icon_content = ft.Image(src=icon_url, width=26, height=26, fit=ft.BoxFit.CONTAIN)
    else:
        icon_content = ft.Icon(ft.Icons.SPORTS_ESPORTS, color=ft.Colors.BLUE_700 if loaded else ft.Colors.GREY_600, size=17)
    icon = ft.Container(
        width=30,
        height=30,
        bgcolor=ft.Colors.BLUE_100 if loaded else ft.Colors.GREY_200,
        border_radius=8,
        opacity=1.0 if loaded else 0.55,
        content=icon_content,
        alignment=ft.Alignment.CENTER,
    )
    trailing: ft.Control
    if loaded:
        trailing = ft.IconButton(
            icon=ft.Icons.DELETE_OUTLINE,
            icon_color=ft.Colors.RED_400,
            icon_size=18,
            width=30,
            height=30,
            padding=0,
            tooltip=f"删除{title}知识库",
            on_click=on_delete,
        )
    else:
        trailing = ft.IconButton(
            icon=ft.Icons.ARROW_DOWNWARD,
            icon_color=ft.Colors.BLUE,
            icon_size=18,
            width=30,
            height=30,
            padding=0,
            tooltip=f"加载{title}",
            on_click=on_click,
        )
    return ft.Container(
        width=250,
        alignment=ft.Alignment.CENTER,
        margin=ft.Margin(left=0, top=3, right=0, bottom=3),
        opacity=1.0 if loaded else 0.62,
        border=_border(ft.Colors.GREY_300),
        border_radius=8,
        padding=6,
        on_click=on_click,
        content=ft.Row(
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
            controls=[
                icon,
                ft.Column(
                    expand=True,
                    spacing=1,
                    alignment=ft.MainAxisAlignment.CENTER,
                    controls=[
                        ft.Text(title, weight=ft.FontWeight.BOLD, size=13),
                        ft.Text(subtitle, size=10, color=ft.Colors.GREY_700),
                    ],
                ),
                trailing,
            ],
        ),
    )


def _knowledge_base_card(title: str, subtitle: str) -> ft.Control:
    return ft.Container(
        border=_border(ft.Colors.GREY_300),
        border_radius=8,
        padding=10,
        content=ft.Column(
            spacing=8,
            controls=[
                ft.Row(
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    vertical_alignment=ft.CrossAxisAlignment.START,
                    controls=[
                        ft.Column(
                            spacing=2,
                            expand=True,
                            controls=[
                                ft.Text(title, weight=ft.FontWeight.BOLD),
                                ft.Text(subtitle, size=12, color=ft.Colors.GREY_700),
                            ],
                        ),
                        ft.TextButton("删除库", icon=ft.Icons.DELETE_OUTLINE),
                    ],
                ),
                ft.Row(
                    controls=[
                        ft.OutlinedButton("批量上传文件", icon=ft.Icons.UPLOAD_FILE),
                        ft.OutlinedButton("删除选中文件", icon=ft.Icons.DELETE),
                    ],
                    wrap=True,
                ),
                ft.TextButton("展开文件列表 ↓", icon=ft.Icons.EXPAND_MORE),
            ],
        ),
    )
