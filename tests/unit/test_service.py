"""Unit tests for TaskService, using an in-memory repository and a fixed clock."""

from __future__ import annotations

from datetime import datetime

import pytest
from conftest import START, FixedClock, InMemoryRepository

from taskflow.errors import (
    InvalidStatusTransitionError,
    TaskNotFoundError,
    ValidationError,
)
from taskflow.models import TaskStatus
from taskflow.service import TaskService


@pytest.fixture
def service(repo: InMemoryRepository, clock: FixedClock) -> TaskService:
    return TaskService(repo, clock)


# --- create_task / list_tasks / get_task (US1) ------------------------------


def test_create_task_is_pending_with_clock_times(
    service: TaskService, repo: InMemoryRepository
) -> None:
    task = service.create_task("Write report", "Q4 numbers")
    assert task.id == 1
    assert task.status is TaskStatus.PENDING
    assert task.created_at == task.updated_at == START
    assert repo.save_count == 1
    assert repo.stored.get(1) == task


def test_create_task_trims_and_blank_description_becomes_none(
    service: TaskService,
) -> None:
    task = service.create_task("  Write report  ", "   ")
    assert task.title == "Write report"
    assert task.description is None
    other = service.create_task("Other", "  some text \n")
    assert other.description == "some text"


def test_create_task_ids_increase(service: TaskService) -> None:
    ids = [service.create_task(f"Task {n}").id for n in range(3)]
    assert ids == [1, 2, 3]


@pytest.mark.parametrize(("title", "description"), [("   ", None), ("ok", "d" * 2001)])
def test_create_task_invalid_input_never_saves(
    service: TaskService,
    repo: InMemoryRepository,
    title: str,
    description: str | None,
) -> None:
    with pytest.raises(ValidationError):
        service.create_task(title, description)
    assert repo.save_count == 0


def test_list_and_get_do_not_save(
    service: TaskService, repo: InMemoryRepository
) -> None:
    for title in ("One", "Two", "Three"):
        service.create_task(title)
    saves = repo.save_count
    assert [t.id for t in service.list_tasks()] == [1, 2, 3]
    assert service.get_task(2).title == "Two"
    assert repo.save_count == saves


def test_get_task_unknown_raises(service: TaskService) -> None:
    with pytest.raises(TaskNotFoundError):
        service.get_task(99)


def test_default_clock_is_tz_aware_local_now(repo: InMemoryRepository) -> None:
    service = TaskService(repo)
    before = datetime.now().astimezone()
    task = service.create_task("Now")
    after = datetime.now().astimezone()
    assert task.created_at.tzinfo is not None
    assert before <= task.created_at <= after


# --- change_status (US2) ------------------------------------------------------


def test_change_status_returns_old_status_and_updated_task(
    service: TaskService, repo: InMemoryRepository
) -> None:
    created = service.create_task("Work")
    old, task = service.change_status(created.id, TaskStatus.IN_PROGRESS)
    assert old is TaskStatus.PENDING
    assert task.status is TaskStatus.IN_PROGRESS
    assert task.created_at == created.created_at
    assert task.updated_at > created.updated_at
    assert repo.stored.get(created.id) == task


def test_change_status_same_status_never_saves(
    service: TaskService, repo: InMemoryRepository
) -> None:
    service.create_task("Work")
    saves = repo.save_count
    with pytest.raises(InvalidStatusTransitionError):
        service.change_status(1, TaskStatus.PENDING)
    assert repo.save_count == saves


def test_change_status_unknown_id(
    service: TaskService, repo: InMemoryRepository
) -> None:
    with pytest.raises(TaskNotFoundError):
        service.change_status(99, TaskStatus.COMPLETED)
    assert repo.save_count == 0
