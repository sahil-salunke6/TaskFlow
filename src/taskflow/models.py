"""Pure domain model for TaskFlow: statuses, tasks, the collection and validators.

This module has no I/O and does no logging. Its messages describe the domain only
and never name command-line commands or options (data-model.md, Layer boundary).
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from types import MappingProxyType

from taskflow.errors import (
    InvalidStatusTransitionError,
    TaskNotFoundError,
    ValidationError,
)

TITLE_MAX_LENGTH = 200
DESCRIPTION_MAX_LENGTH = 2000
QUOTE_MAX_LENGTH = 20

_TASK_ID_PATTERN = re.compile(r"[1-9][0-9]*", re.ASCII)


class TaskStatus(Enum):
    """The three states a task can be in, keyed by their stored value."""

    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"

    @property
    def display_name(self) -> str:
        """Return the name shown to users, for example ``In Progress``.

        Returns:
            The human-readable status name.
        """
        return _DISPLAY_NAMES[self]

    @classmethod
    def parse(cls, raw: str) -> TaskStatus:
        """Parse a status typed by the user.

        Letter case is ignored, and spaces, hyphens and underscores are treated
        the same, so ``In Progress``, ``in-progress`` and ``IN_PROGRESS`` match.

        Args:
            raw: The status as typed.

        Returns:
            The matching status.

        Raises:
            ValidationError: If the input names no status.
        """
        key = re.sub(r"[\s\-]", "_", raw.strip().lower())
        try:
            return cls(key)
        except ValueError:
            names = ", ".join(status.display_name for status in cls)
            raise ValidationError(
                f"Unknown status {quote_input(raw)}. Valid statuses: {names}."
            ) from None


_DISPLAY_NAMES = {
    TaskStatus.PENDING: "Pending",
    TaskStatus.IN_PROGRESS: "In Progress",
    TaskStatus.COMPLETED: "Completed",
}

ALLOWED_TRANSITIONS: Mapping[TaskStatus, frozenset[TaskStatus]] = MappingProxyType(
    {
        TaskStatus.PENDING: frozenset({TaskStatus.IN_PROGRESS, TaskStatus.COMPLETED}),
        TaskStatus.IN_PROGRESS: frozenset({TaskStatus.PENDING, TaskStatus.COMPLETED}),
        TaskStatus.COMPLETED: frozenset({TaskStatus.PENDING, TaskStatus.IN_PROGRESS}),
    }
)
"""Every allowed status change, written out explicitly (data-model.md)."""


@dataclass(frozen=True)
class Task:
    """A single task.

    Attributes:
        id: Unique, never-reused identifier assigned by the collection.
        title: Trimmed single-line title of 1-200 characters.
        description: Trimmed description of up to 2000 characters, or ``None``.
        status: The current status.
        created_at: Timezone-aware creation time; never changes.
        updated_at: Timezone-aware time of the last change; never before
            ``created_at``.
    """

    id: int
    title: str
    description: str | None
    status: TaskStatus
    created_at: datetime
    updated_at: datetime


def ensure_transition_allowed(task: Task, new_status: TaskStatus) -> None:
    """Check that a task may move to a new status.

    Args:
        task: The task to change.
        new_status: The requested status.

    Raises:
        InvalidStatusTransitionError: If the transition table does not allow the
            change. The only such changes are to the status the task already has.
    """
    if new_status not in ALLOWED_TRANSITIONS[task.status]:
        raise InvalidStatusTransitionError(
            f"Task {task.id} is already {new_status.display_name}."
        )


def quote_input(raw: str) -> str:
    """Quote user input for an error message, shortening long input.

    Args:
        raw: The text the user typed.

    Returns:
        ``repr(raw)`` for input of up to 20 characters; otherwise the first 20
        characters plus ``…`` shown with ``repr()``, then the total length.
    """
    if len(raw) <= QUOTE_MAX_LENGTH:
        return repr(raw)
    return f"{raw[:QUOTE_MAX_LENGTH] + '…'!r}, {len(raw)} characters"


def validate_title(raw: str) -> str:
    """Trim and check a task title.

    Args:
        raw: The title as entered.

    Returns:
        The trimmed title.

    Raises:
        ValidationError: If the title is empty, too long, or has a line break.
    """
    title = raw.strip()
    if not title:
        raise ValidationError("Title is required.")
    if "\n" in title or "\r" in title:
        raise ValidationError("Title must be a single line.")
    if len(title) > TITLE_MAX_LENGTH:
        raise ValidationError(
            f"Title must be at most {TITLE_MAX_LENGTH} characters (got {len(title)})."
        )
    return title


def validate_description(raw: str | None) -> str | None:
    """Trim and check a task description.

    Args:
        raw: The description as entered, or ``None``.

    Returns:
        The trimmed description, or ``None`` if it is absent or blank.

    Raises:
        ValidationError: If the description is longer than 2000 characters.
    """
    if raw is None:
        return None
    description = raw.strip()
    if not description:
        return None
    if len(description) > DESCRIPTION_MAX_LENGTH:
        raise ValidationError(
            f"Description must be at most {DESCRIPTION_MAX_LENGTH} characters "
            f"(got {len(description)})."
        )
    return description


def parse_task_id(raw: str) -> int:
    """Parse a task ID typed by the user.

    Only the ASCII pattern ``[1-9][0-9]*`` is accepted, and it is checked before
    any conversion.

    Args:
        raw: The ID as typed.

    Returns:
        The task ID as an integer.

    Raises:
        ValidationError: If the input is not a positive whole number.
    """
    if _TASK_ID_PATTERN.fullmatch(raw):
        try:
            return int(raw)
        except ValueError:
            pass  # Too many digits for int(); reported below like any bad ID.
    raise ValidationError(
        f"Task ID must be a positive whole number (got {quote_input(raw)})."
    )


@dataclass
class TaskCollection:
    """All tasks plus the ID the next new task will get.

    Attributes:
        tasks: Tasks keyed by ID. Their order has no meaning.
        next_id: Greater than every ID ever handed out; only ever goes up.
    """

    tasks: dict[int, Task] = field(default_factory=dict)
    next_id: int = 1

    def add(self, title: str, description: str | None, now: datetime) -> Task:
        """Create a Pending task with the next ID.

        The caller is responsible for validating ``title`` and ``description``.

        Args:
            title: The validated title.
            description: The validated description, or ``None``.
            now: The creation time, used for both timestamps.

        Returns:
            The new task.
        """
        task = Task(
            id=self.next_id,
            title=title,
            description=description,
            status=TaskStatus.PENDING,
            created_at=now,
            updated_at=now,
        )
        self.tasks[task.id] = task
        self.next_id += 1
        return task

    def get(self, task_id: int) -> Task:
        """Return the task with the given ID.

        Args:
            task_id: The ID to look up.

        Returns:
            The task.

        Raises:
            TaskNotFoundError: If no task has that ID.
        """
        try:
            return self.tasks[task_id]
        except KeyError:
            raise TaskNotFoundError(task_id) from None

    def remove(self, task_id: int) -> Task:
        """Remove a task, leaving ``next_id`` unchanged so its ID is never reused.

        Args:
            task_id: The ID of the task to remove.

        Returns:
            The removed task.

        Raises:
            TaskNotFoundError: If no task has that ID.
        """
        task = self.get(task_id)
        del self.tasks[task_id]
        return task

    def sorted_tasks(self) -> list[Task]:
        """Return every task in ascending ID order.

        Returns:
            The tasks sorted by ID.
        """
        return [self.tasks[task_id] for task_id in sorted(self.tasks)]
