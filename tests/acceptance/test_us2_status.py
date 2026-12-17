"""Acceptance tests for User Story 2: track progress through status changes."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

RunCli = Callable[..., tuple[int, str, str]]


@pytest.fixture
def one_task(run_cli: RunCli) -> RunCli:
    assert run_cli("add", "Write report")[0] == 0
    return run_cli


def _updated_line(run_cli: RunCli) -> str:
    _, out, _ = run_cli("view", "1")
    return next(line for line in out.splitlines() if "Updated:" in line)


def test_pending_to_in_progress(one_task: RunCli) -> None:
    code, out, err = one_task("status", "1", "in-progress")
    assert (code, err) == (0, "")
    assert out == "Task 1 (Write report): Pending → In Progress\n"
    _, view, _ = one_task("view", "1")
    assert "  Status:      In Progress\n" in view
    _, listing, _ = one_task("list")
    assert "1   In Progress  Write report" in listing


def test_in_progress_to_completed(one_task: RunCli) -> None:
    one_task("status", "1", "In Progress")
    code, out, _ = one_task("status", "1", "COMPLETED")
    assert code == 0
    assert out == "Task 1 (Write report): In Progress → Completed\n"


@pytest.mark.parametrize(
    ("raw", "name"), [("pending", "Pending"), ("in_progress", "In Progress")]
)
def test_completed_can_be_reopened(one_task: RunCli, raw: str, name: str) -> None:
    one_task("status", "1", "completed")
    code, out, _ = one_task("status", "1", raw)
    assert code == 0
    assert out == f"Task 1 (Write report): Completed → {name}\n"


def test_status_change_moves_updated_time_forward(
    one_task: RunCli, data_file: Path
) -> None:
    before = data_file.read_text(encoding="utf-8")
    one_task("status", "1", "completed")
    after = data_file.read_text(encoding="utf-8")
    assert before != after
    assert '"status": "completed"' in after


def _assert_rejected(
    run_cli: RunCli,
    data_file: Path,
    args: tuple[str, ...],
    code: int,
    err_check: Callable[[str], bool],
) -> None:
    before = data_file.read_bytes()
    actual, out, err = run_cli(*args)
    assert actual == code
    assert out == ""
    assert err_check(err), err
    assert data_file.read_bytes() == before


def test_same_status_is_rejected(one_task: RunCli, data_file: Path) -> None:
    one_task("status", "1", "in-progress")
    _assert_rejected(
        one_task,
        data_file,
        ("status", "1", "In Progress"),
        1,
        lambda err: err == "Error: Task 1 is already In Progress.\n",
    )


def test_unknown_status_is_rejected(one_task: RunCli, data_file: Path) -> None:
    _assert_rejected(
        one_task,
        data_file,
        ("status", "1", "done"),
        1,
        lambda err: (
            err
            == (
                "Error: Unknown status 'done'. "
                "Valid statuses: Pending, In Progress, Completed.\n"
            )
        ),
    )


@pytest.mark.parametrize(
    "args",
    [
        ("status", "abc", "completed"),
        ("status", "01", "completed"),
        ("status", " 1", "completed"),
        ("status", "abc", "done"),
    ],
)
def test_invalid_id_is_rejected_before_status(
    one_task: RunCli, data_file: Path, args: tuple[str, str, str]
) -> None:
    raw = args[1]
    _assert_rejected(
        one_task,
        data_file,
        args,
        1,
        lambda err: (
            err == f"Error: Task ID must be a positive whole number (got {raw!r}).\n"
        ),
    )


def test_unknown_id_is_rejected(one_task: RunCli, data_file: Path) -> None:
    _assert_rejected(
        one_task,
        data_file,
        ("status", "99", "completed"),
        1,
        lambda err: (
            err == "Error: No task with ID 99. Run 'taskflow list' to see task IDs.\n"
        ),
    )


def test_missing_status_is_usage_error(one_task: RunCli, data_file: Path) -> None:
    def check(err: str) -> bool:
        lines = err.strip().splitlines()
        return lines[0].startswith("usage: taskflow status") and (
            "the following arguments are required: STATUS" in lines[-1]
        )

    _assert_rejected(one_task, data_file, ("status", "1"), 2, check)
