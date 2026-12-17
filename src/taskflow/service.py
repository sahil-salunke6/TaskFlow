"""Business operations on tasks, independent of storage and user interface."""

from collections.abc import Callable
from datetime import datetime
from enum import Enum
from typing import Final, Protocol

from taskflow.models import TaskCollection


class TaskRepository(Protocol):
    """Loads and saves the whole task collection."""

    def load(self) -> TaskCollection:
        """Load the collection; a missing store gives an empty collection.

        Returns:
            The stored tasks.
        """
        ...

    def save(self, collection: TaskCollection) -> None:
        """Replace the stored collection atomically.

        Args:
            collection: The collection to store.
        """
        ...


class _Unset(Enum):
    """Type of the ``UNSET`` sentinel."""

    UNSET = "UNSET"


UNSET: Final = _Unset.UNSET
"""Marks an argument that was not given, as distinct from ``None``."""

Clock = Callable[[], datetime]


class TaskService:
    """The operations TaskFlow offers on tasks."""

    def __init__(self, repository: TaskRepository, clock: Clock | None = None) -> None:
        """Create the service.

        Args:
            repository: Where the task collection is loaded from and saved to.
            clock: Returns the current timezone-aware time. Defaults to local time.
        """
        self._repository = repository
        self._clock = clock
