from tqdm import tqdm


class TerminalProgressBar:
    def __init__(self, total: int, label: str):
        self.total = max(total, 0)
        self.current = 0
        self.bar = tqdm(
            total=self.total,
            desc=label,
            unit="req",
            dynamic_ncols=True,
            leave=True,
        )

    def update(self, completed: int, total: int) -> None:
        if total != self.total:
            self.total = max(total, 0)
            self.bar.total = self.total
        delta = completed - self.current
        if delta > 0:
            self.bar.update(delta)
            self.current = completed

    def close(self) -> None:
        self.bar.close()
