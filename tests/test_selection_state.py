from game_rag_app.ui.selection_state import SelectionState


def test_selection_state_notifies_subscribers_when_collection_changes() -> None:
    state = SelectionState()
    seen: list[str] = []

    state.subscribe(seen.append)
    state.select("docs:rag-demo")

    assert state.collection_id == "docs:rag-demo"
    assert seen == ["docs:rag-demo"]

