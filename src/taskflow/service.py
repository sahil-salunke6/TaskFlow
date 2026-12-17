"""Business operations on tasks, independent of storage and user interface."""

import logging
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from enum import Enum
from typing import Final, Protocol

from taskflow.errors import ValidationError
from taskflow.models import (
    Task,
    TaskCollection,
    TaskStatus,
    ensure_transition_allowed,
    validate_description,
    validate_title,
)

logger = logging.getLogger(__name__)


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


class Unset(Enum):
    """Type of the ``UNSET`` sentinel."""

    UNSET = "UNSET"


UNSET: Final = Unset.UNSET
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

    def _now(self) -> datetime:
        if self._clock is None:
            return datetime.now().astimezone()
        return self._clock()

    def create_task(self, title: str, description: str | None = None) -> Task:
        """Create a Pending task.

        Args:
            title: The title as entered; it is trimmed.
            description: The optional description as entered; it is trimmed, and
                blank text is stored as ``None``.

        Returns:
            The new task.

        Raises:
            ValidationError: If the title or description breaks a rule. Nothing
                is saved.
        """
        clean_title = validate_title(title)
        clean_description = validate_description(description)
        collection = self._repository.load()
        task = collection.add(clean_title, clean_description, self._now())
        self._repository.save(collection)
        logger.info("Created task %d", task.id)
        return task

    def list_tasks(self) -> list[Task]:
        """Return every task in ascending ID order without changing anything.

        Returns:
            The tasks sorted by ID.
        """
        return self._repository.load().sorted_tasks()

    def get_task(self, task_id: int) -> Task:
        """Return one task without changing anything.

        Args:
            task_id: The ID of the task.

        Returns:
            The task.

        Raises:
            TaskNotFoundError: If no task has that ID.
        """
        return self._repository.load().get(task_id)

    def update_task(
        self,
        task_id: int,
        *,
        title: str | Unset = UNSET,
        description: str | None | Unset = UNSET,
    ) -> tuple[Task, Task]:
        """Change a task's title and/or description.

        Args:
            task_id: The ID of the task.
            title: The new title, or ``UNSET`` to keep it.
            description: The new description, ``None`` to clear it, or ``UNSET``
                to keep it. Blank text also clears it.

        Returns:
            The task before and after the change.

        Raises:
            ValidationError: If neither field is given, or a given field breaks a
                rule. Nothing is saved.
            TaskNotFoundError: If no task has that ID.
        """
        if isinstance(title, Unset) and isinstance(description, Unset):
            raise ValidationError("Nothing to update: give a new title or description.")
        new_title = title if isinstance(title, Unset) else validate_title(title)
        new_description = (
            description
            if isinstance(description, Unset)
            else validate_description(description)
        )
        collection = self._repository.load()
        before = collection.get(task_id)
        after = replace(
            before,
            title=before.title if isinstance(new_title, Unset) else new_title,
            description=(
                before.description
                if isinstance(new_description, Unset)
                else new_description
            ),
            updated_at=self._now(),
        )
        collection.tasks[task_id] = after
        self._repository.save(collection)
        logger.info("Updated task %d", task_id)
        return before, after

    def delete_task(self, task_id: int) -> Task:
        """Permanently delete a task. Its ID is never reused.

        Args:
            task_id: The ID of the task.

        Returns:
            The removed task.

        Raises:
            TaskNotFoundError: If no task has that ID. Nothing is saved.
        """
        collection = self._repository.load()
        task = collection.remove(task_id)
        self._repository.save(collection)
        logger.info("Deleted task %d", task_id)
        return task

    def change_status(
        self, task_id: int, new_status: TaskStatus
    ) -> tuple[TaskStatus, Task]:
        """Move a task to a new status.

        Args:
            task_id: The ID of the task.
            new_status: The requested status.

        Returns:
            The previous status and the updated task.

        Raises:
            TaskNotFoundError: If no task has that ID.
            InvalidStatusTransitionError: If the change is not allowed. Nothing
                is saved.
        """
        collection = self._repository.load()
        task = collection.get(task_id)
        ensure_transition_allowed(task, new_status)
        updated = replace(task, status=new_status, updated_at=self._now())
        collection.tasks[task_id] = updated
        self._repository.save(collection)
        logger.info("Changed status of task %d", task_id)
        return task.status, updated
