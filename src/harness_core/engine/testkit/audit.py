class FakeAudit:
    """Records events; set fail=True to simulate a down sink."""

    def __init__(self) -> None:
        self.events: list[dict] = []
        self.fail = False

    def emit(self, event: dict) -> None:
        if self.fail:
            raise ConnectionError("audit sink down")
        self.events.append(event)
