"""Unit tests for the pure domain model (models.py)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from taskflow.errors import (
    InvalidStatusTransitionError,
    TaskNotFoundError,
    ValidationError,
)
from taskflow.models import (
    ALLOWED_TRANSITIONS,
    Task,
    TaskCollection,
    TaskStatus,
    ensure_transition_allowed,
    parse_task_id,
    validate_description,
    validate_title,
)

NOW = datetime(2026, 12, 17, 10, 15, tzinfo=timezone(timedelta(hours=5, minutes=30)))


# --- validate_title ---------------------------------------------------------


def test_title_is_trimmed() -> None:
    assert validate_title("  Write report \t") == "Write report"


@pytest.mark.parametrize("raw", ["", "   ", "\t "])
def test_title_empty_or_whitespace_is_rejected(raw: str) -> None:
    with pytest.raises(ValidationError) as exc:
        validate_title(raw)
    assert str(exc.value) == "Title is required."


def test_title_of_200_characters_is_accepted() -> None:
    assert validate_title("a" * 200) == "a" * 200


def test_title_of_201_characters_is_rejected() -> None:
    with pytest.raises(ValidationError) as exc:
        validate_title("a" * 201)
    assert str(exc.value) == "Title must be at most 200 characters (got 201)."


@pytest.mark.parametrize("raw", ["one\ntwo", "one\rtwo", "one\r\ntwo"])
def test_title_with_line_break_is_rejected(raw: str) -> None:
    with pytest.raises(ValidationError) as exc:
        validate_title(raw)
    assert str(exc.value) == "Title must be a single line."


def test_title_length_counts_emoji_as_one_character_each() -> None:
    assert validate_title("😀" * 200) == "😀" * 200
    with pytest.raises(ValidationError) as exc:
        validate_title("😀" * 201)
    assert "(got 201)" in str(exc.value)


# --- validate_description ---------------------------------------------------


def test_description_is_trimmed() -> None:
    assert validate_description("  Q4 numbers \n") == "Q4 numbers"


@pytest.mark.parametrize("raw", [None, "", "   ", "\n\t"])
def test_description_none_or_blank_becomes_none(raw: str | None) -> None:
    assert validate_description(raw) is None


def test_description_of_2000_characters_is_accepted() -> None:
    assert validate_description("d" * 2000) == "d" * 2000


def test_description_of_2001_characters_is_rejected() -> None:
    with pytest.raises(ValidationError) as exc:
        validate_description("d" * 2001)
    assert str(exc.value) == "Description must be at most 2000 characters (got 2001)."


def test_description_keeps_line_breaks() -> None:
    assert validate_description("line one\nline two") == "line one\nline two"


# --- parse_task_id ----------------------------------------------------------


@pytest.mark.parametrize(("raw", "expected"), [("1", 1), ("10", 10), ("907", 907)])
def test_parse_task_id_accepts_positive_whole_numbers(raw: str, expected: int) -> None:
    assert parse_task_id(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "abc",
        "0",
        "00",
        "01",
        "-3",
        "+1",
        "1.5",
        "1_000",
        " 1",
        "1 ",
        "1\n",
        "\t1",
        "١",
        "１",
        "²",
    ],
)
def test_parse_task_id_rejects_invalid_input(raw: str) -> None:
    with pytest.raises(ValidationError) as exc:
        parse_task_id(raw)
    assert str(exc.value) == (f"Task ID must be a positive whole number (got {raw!r}).")


def test_parse_task_id_quotes_20_characters_in_full() -> None:
    with pytest.raises(ValidationError) as exc:
        parse_task_id("a" * 20)
    assert str(exc.value) == (
        f"Task ID must be a positive whole number (got {'a' * 20!r})."
    )


def test_parse_task_id_shortens_21_characters() -> None:
    with pytest.raises(ValidationError) as exc:
        parse_task_id("a" * 21)
    assert str(exc.value) == (
        "Task ID must be a positive whole number "
        "(got 'aaaaaaaaaaaaaaaaaaaa…', 21 characters)."
    )


def test_parse_task_id_too_long_for_int_is_a_validation_error() -> None:
    with pytest.raises(ValidationError) as exc:
        parse_task_id("9" * 5000)
    message = str(exc.value)
    assert message == (
        "Task ID must be a positive whole number "
        "(got '99999999999999999999…', 5000 characters)."
    )
    assert len(message) < 100


# --- TaskStatus -------------------------------------------------------------


def test_task_status_values_and_display_names() -> None:
    assert [s.value for s in TaskStatus] == ["pending", "in_progress", "completed"]
    assert [s.display_name for s in TaskStatus] == [
        "Pending",
        "In Progress",
        "Completed",
    ]


# --- TaskCollection ---------------------------------------------------------


def test_collection_add_assigns_increasing_ids_and_pending_status() -> None:
    collection = TaskCollection()
    first = collection.add("One", None, NOW)
    second = collection.add("Two", "desc", NOW)
    assert (first.id, second.id) == (1, 2)
    assert collection.next_id == 3
    assert first.status is TaskStatus.PENDING
    assert first.created_at == first.updated_at == NOW
    assert second.description == "desc"


def test_collection_get_returns_task() -> None:
    collection = TaskCollection()
    task = collection.add("One", None, NOW)
    assert collection.get(1) == task


def test_collection_get_unknown_raises_not_found() -> None:
    collection = TaskCollection()
    with pytest.raises(TaskNotFoundError) as exc:
        collection.get(99)
    assert exc.value.task_id == 99
    assert str(exc.value) == "No task with ID 99."


def test_collection_remove_unknown_raises_not_found() -> None:
    with pytest.raises(TaskNotFoundError):
        TaskCollection().remove(5)


def test_collection_remove_keeps_next_id_increasing() -> None:
    collection = TaskCollection()
    collection.add("One", None, NOW)
    collection.add("Two", None, NOW)
    removed = collection.remove(2)
    assert removed.id == 2
    assert collection.next_id == 3
    assert collection.add("Three", None, NOW).id == 3
    with pytest.raises(TaskNotFoundError):
        collection.get(2)


def test_sorted_tasks_orders_by_id_regardless_of_insertion() -> None:
    source = TaskCollection()
    for title in ("One", "Two", "Three"):
        source.add(title, None, NOW)
    shuffled = TaskCollection(
        tasks={3: source.get(3), 1: source.get(1), 2: source.get(2)}, next_id=4
    )
    assert [t.id for t in shuffled.sorted_tasks()] == [1, 2, 3]


# --- TaskStatus.parse and transitions (US2) ---------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("pending", TaskStatus.PENDING),
        ("PENDING", TaskStatus.PENDING),
        ("In Progress", TaskStatus.IN_PROGRESS),
        ("in-progress", TaskStatus.IN_PROGRESS),
        ("in_progress", TaskStatus.IN_PROGRESS),
        ("IN_PROGRESS", TaskStatus.IN_PROGRESS),
        ("Completed", TaskStatus.COMPLETED),
        ("  completed ", TaskStatus.COMPLETED),
    ],
)
def test_status_parse_accepts_variants(raw: str, expected: TaskStatus) -> None:
    assert TaskStatus.parse(raw) is expected


@pytest.mark.parametrize("raw", ["done", ""])
def test_status_parse_rejects_unknown(raw: str) -> None:
    with pytest.raises(ValidationError) as exc:
        TaskStatus.parse(raw)
    assert str(exc.value) == (
        f"Unknown status {raw!r}. Valid statuses: Pending, In Progress, Completed."
    )


def test_status_parse_shortens_long_input() -> None:
    with pytest.raises(ValidationError) as exc:
        TaskStatus.parse("a" * 25)
    assert str(exc.value) == (
        "Unknown status 'aaaaaaaaaaaaaaaaaaaa…', 25 characters. "
        "Valid statuses: Pending, In Progress, Completed."
    )


def _task_with(status: TaskStatus) -> Task:
    return Task(
        id=3,
        title="T",
        description=None,
        status=status,
        created_at=NOW,
        updated_at=NOW,
    )


@pytest.mark.parametrize("current", list(TaskStatus))
@pytest.mark.parametrize("new", list(TaskStatus))
def test_transition_table(current: TaskStatus, new: TaskStatus) -> None:
    task = _task_with(current)
    if current is new:
        with pytest.raises(InvalidStatusTransitionError) as exc:
            ensure_transition_allowed(task, new)
        assert str(exc.value) == f"Task 3 is already {new.display_name}."
    else:
        ensure_transition_allowed(task, new)
        assert new in ALLOWED_TRANSITIONS[current]
