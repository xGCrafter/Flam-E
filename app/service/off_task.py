"""Rule-based off-task tracking during a focus session.

The flag is derived from the same category and timing helpers the trainer uses.
It is deliberately database-only: WindowSummary, CSV export and training never see it.
"""

from __future__ import annotations

from focus import categories, features
from focus.summary import WindowSummary
from app.service.task_set import TaskSet

OFF_TASK_CATEGORIES = frozenset({
    categories.SOCIAL, categories.VIDEO, categories.GAMES, categories.SHOPPING, categories.NEWS,
})
OFF_TASK_SECONDS = 120.0


class OffTaskTracker:
    """Tracks one contiguous off-task episode and resets when context changes or pauses."""

    def __init__(self, task_set: TaskSet) -> None:
        self.task_set = task_set
        self._start: float | None = None
        self._end: float | None = None

    def reset(self) -> None:
        self._start = None
        self._end = None

    def observe(self, row: WindowSummary) -> tuple[float, float] | None:
        category = features.window_category(row)
        is_off_task = (
            self.task_set.current_available()
            and category in OFF_TASK_CATEGORIES
            and not self.task_set.current_matches()
        )
        if not is_off_task:
            self.reset()
            return None
        if self._start is None:
            self._start = row.start
        self._end = row.end
        if self._end - self._start >= OFF_TASK_SECONDS:
            return self._start, self._end
        return None
