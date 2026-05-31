from game_rag_app.ui.main_view import build_main_view


def test_main_view_uses_compact_sidebar_and_fixed_chat_width() -> None:
    view = build_main_view()

    sidebar = view.controls[0]
    chat = view.controls[1]

    assert sidebar.width == 304
    assert chat.width == 900

