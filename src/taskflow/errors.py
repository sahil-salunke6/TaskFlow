"""Exception types raised by TaskFlow (research.md R7).

Every error carries a message written for the user. The CLI maps each type to an
exit code: 1 for rejected operations and 3 for data file problems.
"""

from pathlib import Path


class TaskFlowError(Exception):
    """Base class for every error TaskFlow raises on purpose."""


class ValidationError(TaskFlowError):
    """User input broke a rule, such as an empty title or a malformed ID."""


class TaskNotFoundError(TaskFlowError):
    """No task exists with the requested ID.

    Attributes:
        task_id: The ID that was looked up.
    """

    def __init__(self, task_id: int) -> None:
        """Create the error for an unknown task ID.

        Args:
            task_id: The ID that was looked up and not found.
        """
        super().__init__(f"No task with ID {task_id}.")
        self.task_id = task_id


class InvalidStatusTransitionError(TaskFlowError):
    """A status change is not allowed by the transition table."""


class DataFileError(TaskFlowError):
    """The data file cannot be read, is invalid, cannot be written, or is too new.

    Attributes:
        path: The data file the error refers to.
    """

    def __init__(self, message: str, path: Path) -> None:
        """Create the error.

        Args:
            message: The full message shown to the user.
            path: The data file the error refers to.
        """
        super().__init__(message)
        self.path = path
