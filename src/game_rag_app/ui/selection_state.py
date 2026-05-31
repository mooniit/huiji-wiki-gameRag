from collections.abc import Callable


SelectionCallback = Callable[[str], None]


class SelectionState:
    def __init__(self) -> None:
        self.collection_id: str | None = None
        self._subscribers: list[SelectionCallback] = []

    def subscribe(self, callback: SelectionCallback) -> None:
        self._subscribers.append(callback)
        if self.collection_id:
            callback(self.collection_id)

    def select(self, collection_id: str) -> None:
        if self.collection_id == collection_id:
            return
        self.collection_id = collection_id
        for callback in list(self._subscribers):
            callback(collection_id)

