import flet as ft

from game_rag_app.sources.mediawiki import GameEntry
from game_rag_app.sources.documents import IndexingResult
from game_rag_app.storage.repositories import KnowledgeBase
from game_rag_app.ui.mediawiki_controller import MediaWikiGameState
from game_rag_app.ui.selection_state import SelectionState
from game_rag_app.ui.sidebar import build_sidebar


class FakeMediaWikiController:
    def __init__(self) -> None:
        self.loaded = [
            GameEntry(
                "明日方舟",
                "https://arknights.huijiwiki.com/",
                "arknights",
                "https://av.huijiwiki.com/site_avatar_arknights_l.png",
                "网游与手游",
            )
        ]
        self.unloaded = [
            GameEntry(
                "地下城与勇士维基",
                "https://dnfcn.huijiwiki.com/",
                "dnfcn",
                "https://av.huijiwiki.com/site_avatar_dnfcn_l.png",
                "网游与手游",
            ),
            GameEntry(
                "泰拉瑞亚灾厄Mod",
                "https://calamity.huijiwiki.com/",
                "calamity",
                "https://av.huijiwiki.com/site_avatar_calamity_l.png",
                "单机与桌游",
            )
        ]
        self.loaded_games: list[GameEntry] = []
        self.discover_calls = 0

    def discover_games(self) -> MediaWikiGameState:
        self.discover_calls += 1
        return MediaWikiGameState(loaded_games=self.loaded, unloaded_games=self.unloaded)

    def load_game(self, game: GameEntry) -> str:
        self.loaded_games.append(game)
        self.loaded.append(game)
        self.unloaded = [item for item in self.unloaded if item.slug != game.slug]
        return type("IndexingResult", (), {"indexed_pages": 3, "added_chunks": 9})()

    def delete_game(self, game: GameEntry) -> None:
        self.loaded = [item for item in self.loaded if item.slug != game.slug]
        self.unloaded.append(game)


class FakeDocumentController:
    def __init__(self) -> None:
        self.demo_calls = 0

    def list_knowledge_bases(self):
        return []

    def list_documents(self, _collection_id: str):
        return []

    def create_demo_knowledge_base(self):
        self.demo_calls += 1
        return KnowledgeBase("docs:rag-demo", "docs", "RAG 测试用例", None, None), IndexingResult(
            added_files=2,
            added_chunks=4,
        )


class DocumentListController(FakeDocumentController):
    def list_knowledge_bases(self):
        return [KnowledgeBase("docs:rag-demo", "docs", "RAG 测试用例", None, None)]


class FakePage:
    def __init__(self) -> None:
        self.overlay = []
        self.update_calls = 0
        self.root = None
        self.text_snapshots: list[list[str]] = []

    def update(self) -> None:
        self.update_calls += 1
        if self.root is not None:
            self.text_snapshots.append(_collect_text_values(self.root))


class DeferredThreadPage(FakePage):
    def __init__(self) -> None:
        super().__init__()
        self.thread_calls = []

    def run_thread(self, handler, *args, **kwargs) -> None:
        self.thread_calls.append((handler, args, kwargs))


def test_mediawiki_sidebar_renders_discovered_games() -> None:
    controller = FakeMediaWikiController()

    sidebar = build_sidebar(mediawiki_controller=controller)

    texts = _collect_text_values(sidebar)
    assert "明日方舟" in texts
    assert "地下城与勇士维基" in texts
    assert "泰拉瑞亚灾厄Mod" in texts
    assert "网游与手游" in texts
    assert "单机与桌游" in texts
    assert "已加载，点击右侧会话区提问" in texts
    assert "点击后确认是否加载" in texts
    images = [item.src for item in _walk_controls(sidebar) if isinstance(item, ft.Image)]
    assert "https://av.huijiwiki.com/site_avatar_arknights_l.png" in images
    assert "https://av.huijiwiki.com/site_avatar_dnfcn_l.png" in images
    assert "https://av.huijiwiki.com/site_avatar_calamity_l.png" in images
    tile = _find_container_with_text(sidebar, "地下城与勇士维基")
    assert tile.width == 250
    assert tile.alignment == ft.Alignment.CENTER
    assert sidebar.width == 304


def test_mediawiki_sidebar_clicking_unloaded_game_loads_and_refreshes() -> None:
    controller = FakeMediaWikiController()
    sidebar = build_sidebar(mediawiki_controller=controller)
    tile = _find_container_with_text(sidebar, "地下城与勇士维基")

    tile.on_click(None)

    assert [game.slug for game in controller.loaded_games] == ["dnfcn"]
    assert controller.discover_calls == 2


def test_mediawiki_sidebar_selects_loaded_game_collection() -> None:
    controller = FakeMediaWikiController()
    selection_state = SelectionState()
    sidebar = build_sidebar(mediawiki_controller=controller, selection_state=selection_state)
    tile = _find_container_with_text(sidebar, "明日方舟")

    tile.on_click(None)

    assert selection_state.collection_id == "wiki:arknights"


def test_mediawiki_sidebar_selects_game_after_loading() -> None:
    controller = FakeMediaWikiController()
    selection_state = SelectionState()
    sidebar = build_sidebar(mediawiki_controller=controller, selection_state=selection_state)
    arrow_button = _find_icon_button_with_tooltip(sidebar, "加载地下城与勇士维基")

    arrow_button.on_click(None)

    assert selection_state.collection_id == "wiki:dnfcn"


def test_mediawiki_sidebar_download_arrow_loads_game() -> None:
    controller = FakeMediaWikiController()
    sidebar = build_sidebar(mediawiki_controller=controller)
    arrow_button = _find_icon_button_with_tooltip(sidebar, "加载地下城与勇士维基")

    arrow_button.on_click(None)

    assert [game.slug for game in controller.loaded_games] == ["dnfcn"]
    assert controller.discover_calls == 2


def test_mediawiki_sidebar_download_arrow_opens_dialog_with_page() -> None:
    page = FakePage()
    controller = FakeMediaWikiController()
    sidebar = build_sidebar(page=page, mediawiki_controller=controller)
    page.root = sidebar
    arrow_button = _find_icon_button_with_tooltip(sidebar, "加载地下城与勇士维基")

    arrow_button.on_click(None)

    assert len(page.overlay) == 1
    dialog = page.overlay[0]
    assert isinstance(dialog, ft.AlertDialog)
    assert dialog.open
    assert any("地下城与勇士维基" in text for text in _collect_text_values(dialog))
    load_button = _find_button_with_text(dialog, "加载")

    load_button.on_click(None)

    assert [game.slug for game in controller.loaded_games] == ["dnfcn"]
    assert not dialog.open


def test_mediawiki_sidebar_shows_loading_text_during_load_with_page() -> None:
    page = FakePage()
    controller = FakeMediaWikiController()
    sidebar = build_sidebar(page=page, mediawiki_controller=controller)
    page.root = sidebar
    arrow_button = _find_icon_button_with_tooltip(sidebar, "加载地下城与勇士维基")
    arrow_button.on_click(None)
    load_button = _find_button_with_text(page.overlay[0], "加载")

    load_button.on_click(None)

    assert any(
        "正在加载“地下城与勇士维基”知识库，请勿关闭界面" in text
        for snapshot in page.text_snapshots
        for text in snapshot
    )


def test_mediawiki_sidebar_shows_indexing_result_after_load() -> None:
    page = FakePage()
    controller = FakeMediaWikiController()
    sidebar = build_sidebar(page=page, mediawiki_controller=controller)
    page.root = sidebar
    arrow_button = _find_icon_button_with_tooltip(sidebar, "加载地下城与勇士维基")
    arrow_button.on_click(None)
    load_button = _find_button_with_text(page.overlay[0], "加载")

    load_button.on_click(None)

    assert any(
        "已加载：地下城与勇士维基，索引 3 个页面、9 个文本块" in text
        for snapshot in page.text_snapshots
        for text in snapshot
    )


def test_mediawiki_sidebar_defers_long_load_to_page_thread() -> None:
    page = DeferredThreadPage()
    controller = FakeMediaWikiController()
    sidebar = build_sidebar(page=page, mediawiki_controller=controller)
    page.root = sidebar
    arrow_button = _find_icon_button_with_tooltip(sidebar, "加载地下城与勇士维基")
    arrow_button.on_click(None)
    load_button = _find_button_with_text(page.overlay[0], "加载")

    load_button.on_click(None)

    assert [game.slug for game in controller.loaded_games] == []
    assert len(page.thread_calls) == 1
    assert _find_progress_bar(sidebar).visible
    assert any(
        "正在加载“地下城与勇士维基”知识库，请勿关闭界面" in text
        for snapshot in page.text_snapshots
        for text in snapshot
    )

    handler, args, kwargs = page.thread_calls[0]
    handler(*args, **kwargs)

    assert [game.slug for game in controller.loaded_games] == ["dnfcn"]
    assert not _find_progress_bar(sidebar).visible


def test_mediawiki_sidebar_loaded_game_delete_button_removes_knowledge_base() -> None:
    page = FakePage()
    controller = FakeMediaWikiController()
    sidebar = build_sidebar(page=page, mediawiki_controller=controller)
    delete_button = _find_icon_button_with_tooltip(sidebar, "删除明日方舟知识库")

    delete_button.on_click(None)
    assert "明日方舟" not in [game.name for game in controller.unloaded]
    assert len(page.overlay) == 1
    dialog = page.overlay[0]
    assert isinstance(dialog, ft.AlertDialog)
    assert dialog.open
    assert any("确认删除“明日方舟”知识库" in text for text in _collect_text_values(dialog))

    confirm_button = _find_button_with_text(dialog, "删除")
    confirm_button.on_click(None)
    texts = _collect_text_values(sidebar)
    assert "明日方舟" in [game.name for game in controller.unloaded]
    assert not dialog.open
    assert any("已删除：明日方舟" in text for text in texts)


def test_documents_tab_has_demo_knowledge_base_button() -> None:
    page = FakePage()
    document_controller = FakeDocumentController()
    sidebar = build_sidebar(page=page, document_controller=document_controller)
    page.root = sidebar
    demo_button = _find_button_with_text(sidebar, "创建测试用例")

    demo_button.on_click(None)

    assert document_controller.demo_calls == 1
    assert any(
        "已创建测试知识库：RAG 测试用例" in text
        for snapshot in page.text_snapshots
        for text in snapshot
    )


def test_documents_tab_selects_knowledge_base_card() -> None:
    selection_state = SelectionState()
    sidebar = build_sidebar(document_controller=DocumentListController(), selection_state=selection_state)
    card = _find_container_with_text(sidebar, "RAG 测试用例")

    card.on_click(None)

    assert selection_state.collection_id == "docs:rag-demo"


def test_documents_tab_selects_demo_knowledge_base_after_creation() -> None:
    page = FakePage()
    selection_state = SelectionState()
    document_controller = FakeDocumentController()
    sidebar = build_sidebar(page=page, document_controller=document_controller, selection_state=selection_state)
    demo_button = _find_button_with_text(sidebar, "创建测试用例")

    demo_button.on_click(None)

    assert selection_state.collection_id == "docs:rag-demo"


def _collect_text_values(control) -> list[str]:
    values: list[str] = []
    for item in _walk_controls(control):
        if isinstance(item, ft.Text) and item.value is not None:
            values.append(str(item.value))
    return values


def _find_container_with_text(control, text: str) -> ft.Container:
    for item in _walk_controls(control):
        if isinstance(item, ft.Container) and item.on_click and text in _collect_text_values(item):
            return item
    raise AssertionError(f"Clickable container containing text not found: {text}")


def _find_icon_button_with_tooltip(control, tooltip: str) -> ft.IconButton:
    for item in _walk_controls(control):
        if isinstance(item, ft.IconButton) and item.tooltip == tooltip:
            return item
    raise AssertionError(f"IconButton not found: {tooltip}")


def _find_button_with_text(control, text: str):
    for item in _walk_controls(control):
        if isinstance(item, (ft.TextButton, ft.ElevatedButton, ft.OutlinedButton)):
            label = getattr(item, "text", None)
            content = getattr(item, "content", None)
            if label == text or content == text or text in _collect_text_values(item):
                return item
    raise AssertionError(f"Button not found: {text}")


def _find_progress_bar(control) -> ft.ProgressBar:
    for item in _walk_controls(control):
        if isinstance(item, ft.ProgressBar):
            return item
    raise AssertionError("ProgressBar not found")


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
    tabs = getattr(control, "tabs", []) or []
    for tab in tabs:
        yield from _walk_controls(tab)
