import flet as ft

from game_rag_app.ui.chat_view import build_chat_view
from game_rag_app.ui.chat_controller import ChatController
from game_rag_app.ui.document_controller import DocumentKnowledgeBaseController
from game_rag_app.ui.mediawiki_controller import MediaWikiController
from game_rag_app.ui.selection_state import SelectionState
from game_rag_app.ui.sidebar import build_sidebar


def build_main_view(
    page: ft.Page | None = None,
    document_controller: DocumentKnowledgeBaseController | None = None,
    mediawiki_controller: MediaWikiController | None = None,
    chat_controller: ChatController | None = None,
    selection_state: SelectionState | None = None,
) -> ft.Control:
    selection_state = selection_state or SelectionState()
    return ft.Row(
        expand=True,
        spacing=16,
        controls=[
            build_sidebar(page, document_controller, mediawiki_controller, selection_state),
            build_chat_view(page, chat_controller, selection_state),
        ],
    )
