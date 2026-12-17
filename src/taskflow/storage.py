"""JSON file storage for the task collection (research.md R3, R4).

The file format is defined in contracts/data-file.schema.json. Every save is
atomic: the data is written to a temporary file in the same folder, flushed to
disk, and swapped into place with ``os.replace``.
"""

import json
import logging
import os
import tempfile
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any, TypeGuard

from taskflow.errors import DataFileError, ValidationError
from taskflow.models import (
    Task,
    TaskCollection,
    TaskStatus,
    validate_description,
    validate_title,
)

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 1
"""The newest data format version this TaskFlow reads and writes."""

MIGRATIONS: dict[int, Callable[[dict[str, Any]], dict[str, Any]]] = {}
"""Upgrades a document from the version given by the key to the next version."""

_TOP_LEVEL_KEYS = ("schema_version", "next_id", "tasks")
_TASK_KEYS = ("id", "title", "description", "status", "created_at", "updated_at")


class _BadDataError(Exception):
    """Internal: the file content breaks the data-file contract."""


def display_path(path: Path) -> str:
    """Return a location that is safe to log: never the full home-folder path.

    Args:
        path: The file location.

    Returns:
        ``~/`` plus the path relative to the home folder, with forward slashes,
        for a path inside it; otherwise the file name only.
    """
    try:
        relative = path.absolute().relative_to(Path.home().absolute())
    except ValueError:
        return path.name
    return f"~/{relative.as_posix()}"


class JsonFileRepository:
    """Stores the task collection in a versioned UTF-8 JSON file."""

    def __init__(self, path: Path) -> None:
        """Create a repository for one data file.

        Args:
            path: The data file. It and its folder are created on first save.
        """
        self._path = path

    @property
    def path(self) -> Path:
        """The data file this repository reads and writes."""
        return self._path

    def load(self) -> TaskCollection:
        """Read and validate the data file.

        Returns:
            The stored collection, or an empty one if the file does not exist.

        Raises:
            DataFileError: If the file cannot be read, is invalid, or was written
                by a newer TaskFlow. The file is never changed.
        """
        shown = display_path(self._path)
        try:
            raw_bytes = self._path.read_bytes()
        except FileNotFoundError:
            logger.debug("No data file at %s; starting with no tasks", shown)
            return TaskCollection()
        except OSError as exc:
            raise self._read_error(exc.strerror or str(exc)) from exc
        try:
            document = json.loads(raw_bytes.decode("utf-8"))
            collection = self._parse(document)
        except UnicodeDecodeError as exc:
            raise self._read_error("the file is not UTF-8 text") from exc
        except json.JSONDecodeError as exc:
            raise self._read_error(f"invalid JSON ({exc})") from exc
        except _BadDataError as exc:
            raise self._read_error(str(exc)) from exc
        logger.debug("Loaded %d tasks from %s", len(collection.tasks), shown)
        return collection

    def save(self, collection: TaskCollection) -> None:
        """Write the collection atomically, creating the folder if needed.

        Args:
            collection: The collection to store.

        Raises:
            DataFileError: If the file cannot be written. The previous file is
                left unchanged and no temporary file is left behind.
        """
        temp_name: str | None = None
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                dir=self._path.parent,
                prefix=f".{self._path.name}.",
                suffix=".tmp",
                delete=False,
            ) as handle:
                temp_name = handle.name
                json.dump(
                    _to_document(collection), handle, indent=2, ensure_ascii=False
                )
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, self._path)
        except (OSError, ValueError, TypeError) as exc:
            _remove_quietly(temp_name)
            reason = (exc.strerror if isinstance(exc, OSError) else None) or str(exc)
            raise DataFileError(
                f"Could not save tasks to {self._path}: {reason}. "
                "Your previous tasks are unchanged.",
                self._path,
            ) from exc
        except BaseException:
            _remove_quietly(temp_name)
            raise
        logger.debug(
            "Saved %d tasks to %s", len(collection.tasks), display_path(self._path)
        )

    def _read_error(self, reason: str) -> DataFileError:
        return DataFileError(
            f"Could not read task data from {self._path}: {reason}. "
            "The file was not changed; fix or move it and try again.",
            self._path,
        )

    def _parse(self, document: object) -> TaskCollection:
        if not isinstance(document, dict):
            raise _BadDataError("the top level must be a JSON object")
        version = document.get("schema_version")
        if not _is_int(version):
            raise _BadDataError("'schema_version' must be a whole number")
        if version > SCHEMA_VERSION:
            raise DataFileError(
                f"{self._path} uses data format version {version}, but this TaskFlow "
                f"supports up to {SCHEMA_VERSION}. Please upgrade TaskFlow.",
                self._path,
            )
        while version < SCHEMA_VERSION:
            migrate = MIGRATIONS.get(version)
            if migrate is None:
                raise _BadDataError(f"unsupported data format version {version}")
            document = migrate(document)
            version += 1
        return _parse_collection(document)


def _is_int(value: object) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def _check_keys(obj: dict[str, Any], expected: tuple[str, ...], where: str) -> None:
    missing = [key for key in expected if key not in obj]
    if missing:
        raise _BadDataError(f"{where} is missing {', '.join(map(repr, missing))}")
    extra = sorted(key for key in obj if key not in expected)
    if extra:
        raise _BadDataError(f"{where} has unknown {', '.join(map(repr, extra))}")


def _parse_collection(document: dict[str, Any]) -> TaskCollection:
    _check_keys(document, _TOP_LEVEL_KEYS, "the file")
    next_id = document["next_id"]
    if not _is_int(next_id) or next_id < 1:
        raise _BadDataError("'next_id' must be a whole number of at least 1")
    records = document["tasks"]
    if not isinstance(records, list):
        raise _BadDataError("'tasks' must be a list")
    tasks: dict[int, Task] = {}
    for index, record in enumerate(records):
        task = _parse_task(record, index)
        if task.id in tasks:
            raise _BadDataError(f"task ID {task.id} appears more than once")
        if task.id >= next_id:
            raise _BadDataError(
                f"'next_id' ({next_id}) must be greater than every task ID "
                f"(found {task.id})"
            )
        tasks[task.id] = task
    return TaskCollection(tasks=tasks, next_id=next_id)


def _parse_task(record: object, index: int) -> Task:
    where = f"task record {index + 1}"
    if not isinstance(record, dict):
        raise _BadDataError(f"{where} must be a JSON object")
    _check_keys(record, _TASK_KEYS, where)
    task_id = record["id"]
    if not _is_int(task_id) or task_id < 1:
        raise _BadDataError(
            f"{where} has an 'id' that is not a whole number of at least 1"
        )
    where = f"task {task_id}"

    title = record["title"]
    if not isinstance(title, str):
        raise _BadDataError(f"{where} has a 'title' that is not text")
    try:
        if validate_title(title) != title:
            raise _BadDataError(f"{where} has a title with surrounding spaces")
    except ValidationError as exc:
        raise _BadDataError(f"{where} has an invalid title: {exc}") from exc

    description = record["description"]
    if description is not None:
        if not isinstance(description, str):
            raise _BadDataError(f"{where} has a 'description' that is not text or null")
        try:
            if validate_description(description) != description:
                raise _BadDataError(
                    f"{where} has a description that is empty or has surrounding spaces"
                )
        except ValidationError as exc:
            raise _BadDataError(f"{where} has an invalid description: {exc}") from exc

    status_value = record["status"]
    try:
        status = TaskStatus(status_value)
    except ValueError:
        raise _BadDataError(f"{where} has an unknown status {status_value!r}") from None

    created_at = _parse_time(record["created_at"], where, "created_at")
    updated_at = _parse_time(record["updated_at"], where, "updated_at")
    if updated_at < created_at:
        raise _BadDataError(f"{where} has 'updated_at' earlier than 'created_at'")
    return Task(
        id=task_id,
        title=title,
        description=description,
        status=status,
        created_at=created_at,
        updated_at=updated_at,
    )


def _parse_time(value: object, where: str, key: str) -> datetime:
    if not isinstance(value, str):
        raise _BadDataError(f"{where} has a {key!r} that is not text")
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        raise _BadDataError(f"{where} has an invalid {key!r} timestamp") from None
    if moment.utcoffset() is None:
        raise _BadDataError(f"{where} has a {key!r} without a time zone offset")
    return moment


def _to_document(collection: TaskCollection) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "next_id": collection.next_id,
        "tasks": [
            {
                "id": task.id,
                "title": task.title,
                "description": task.description,
                "status": task.status.value,
                "created_at": task.created_at.isoformat(),
                "updated_at": task.updated_at.isoformat(),
            }
            for task in collection.sorted_tasks()
        ],
    }


def _remove_quietly(name: str | None) -> None:
    if name is None:
        return
    try:
        os.unlink(name)
    except FileNotFoundError:
        pass
    except OSError:
        logger.debug("Could not remove a temporary file next to the data file")
