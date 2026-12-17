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
from taskflow.models import Task, TaskStatus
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


# --- update_task (US3) --------------------------------------------------------


@pytest.fixture
def existing(service: TaskService) -> Task:
    task = service.create_task("Original", "Old description")
    _, task = service.change_status(task.id, TaskStatus.IN_PROGRESS)
    return task


def _assert_kept(before: Task, after: Task) -> None:
    assert after.id == before.id
    assert after.status is before.status
    assert after.created_at == before.created_at
    assert after.updated_at > before.updated_at


def test_update_title_only(service: TaskService, existing: Task) -> None:
    before, after = service.update_task(existing.id, title="  New title ")
    assert before == existing
    assert after.title == "New title"
    assert after.description == "Old description"
    _assert_kept(existing, after)


def test_update_description_only(service: TaskService, existing: Task) -> None:
    _, after = service.update_task(existing.id, description="New description")
    assert after.title == "Original"
    assert after.description == "New description"
    _assert_kept(existing, after)


def test_update_description_none_clears(
    service: TaskService, existing: Task, repo: InMemoryRepository
) -> None:
    _, after = service.update_task(existing.id, description=None)
    assert after.description is None
    assert repo.stored.get(existing.id).description is None
    _assert_kept(existing, after)


def test_update_both_fields(service: TaskService, existing: Task) -> None:
    _, after = service.update_task(existing.id, title="Both", description="Fields")
    assert (after.title, after.description) == ("Both", "Fields")
    _assert_kept(existing, after)


def test_update_nothing_is_rejected_with_domain_message(
    service: TaskService, existing: Task, repo: InMemoryRepository
) -> None:
    saves = repo.save_count
    with pytest.raises(ValidationError) as exc:
        service.update_task(existing.id)
    message = str(exc.value)
    assert message == "Nothing to update: give a new title or description."
    assert "--" not in message
    for option in ("--title", "--description", "--clear-description"):
        assert option not in message
    assert repo.save_count == saves


def test_update_invalid_title_never_saves(
    service: TaskService, existing: Task, repo: InMemoryRepository
) -> None:
    saves = repo.save_count
    with pytest.raises(ValidationError):
        service.update_task(existing.id, title="   ")
    assert repo.save_count == saves
    assert repo.stored.get(existing.id) == existing


def test_update_unknown_id_never_saves(
    service: TaskService, repo: InMemoryRepository
) -> None:
    with pytest.raises(TaskNotFoundError):
        service.update_task(99, title="X")
    assert repo.save_count == 0


# --- delete_task (US4) --------------------------------------------------------


def test_delete_returns_removed_task_and_keeps_next_id(
    service: TaskService, repo: InMemoryRepository
) -> None:
    for title in ("One", "Two", "Three"):
        service.create_task(title)
    removed = service.delete_task(2)
    assert removed.title == "Two"
    stored = repo.stored
    assert sorted(stored.tasks) == [1, 3]
    assert stored.next_id == 4


def test_delete_highest_id_is_not_reused(service: TaskService) -> None:
    service.create_task("One")
    service.create_task("Two")
    service.delete_task(2)
    assert service.create_task("Three").id == 3


def test_delete_unknown_id_never_saves(
    service: TaskService, repo: InMemoryRepository
) -> None:
    service.create_task("One")
    saves = repo.save_count
    with pytest.raises(TaskNotFoundError):
        service.delete_task(99)
    assert repo.save_count == saves
