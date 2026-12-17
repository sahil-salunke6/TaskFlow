"""Acceptance tests for User Story 3: correct task details."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

RunCli = Callable[..., tuple[int, str, str]]


def _fields(run_cli: RunCli, task_id: str = "1") -> dict[str, str]:
    _, out, _ = run_cli("view", task_id)
    fields: dict[str, str] = {}
    for line in out.splitlines()[1:]:
        key, _, value = line.strip().partition(":")
        fields[key] = value.strip()
    return fields


@pytest.fixture
def task(run_cli: RunCli) -> RunCli:
    assert run_cli("add", "Write report", "-d", "Q4 numbers")[0] == 0
    assert run_cli("status", "1", "in-progress")[0] == 0
    return run_cli


def test_update_title_only(task: RunCli) -> None:
    before = _fields(task)
    code, out, err = task("update", "1", "--title", "Write final report")
    assert (code, err) == (0, "")
    assert out == "Updated task 1 (Write final report): title changed\n"
    after = _fields(task)
    assert after["Title"] == "Write final report"
    for key in ("Description", "Status", "Created"):
        assert after[key] == before[key]


def test_update_description_only(task: RunCli) -> None:
    before = _fields(task)
    code, out, _ = task("update", "1", "--description", "Include Q4 numbers")
    assert code == 0
    assert out == "Updated task 1 (Write report): description changed\n"
    after = _fields(task)
    assert after["Description"] == "Include Q4 numbers"
    assert after["Title"] == before["Title"]
    assert after["Status"] == before["Status"]


@pytest.mark.parametrize("args", [("--clear-description",), ("--description", "")])
def test_clear_description(task: RunCli, args: tuple[str, ...]) -> None:
    code, out, _ = task("update", "1", *args)
    assert code == 0
    assert out == "Updated task 1 (Write report): description cleared\n"
    assert _fields(task)["Description"] == "(none)"


def test_title_changed_and_description_cleared(task: RunCli) -> None:
    code, out, _ = task("update", "1", "--title", "New", "--clear-description")
    assert code == 0
    assert out == "Updated task 1 (New): title changed and description cleared\n"


def test_title_and_description_changed(task: RunCli) -> None:
    code, out, _ = task("update", "1", "--title", "New", "--description", "Text")
    assert code == 0
    assert out == "Updated task 1 (New): title changed and description changed\n"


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


def test_description_and_clear_together_is_usage_error(
    task: RunCli, data_file: Path
) -> None:
    def check(err: str) -> bool:
        last = err.strip().splitlines()[-1]
        return last.startswith("taskflow update: error:") and (
            "not allowed with argument" in last
        )

    _assert_rejected(
        task,
        data_file,
        ("update", "1", "--description", "x", "--clear-description"),
        2,
        check,
    )


def test_update_with_no_options(task: RunCli, data_file: Path) -> None:
    _assert_rejected(
        task,
        data_file,
        ("update", "1"),
        1,
        lambda err: (
            err
            == (
                "Error: Nothing to update. "
                "Give --title, --description or --clear-description.\n"
            )
        ),
    )


@pytest.mark.parametrize("title", ["", "   "])
def test_update_blank_title(task: RunCli, data_file: Path, title: str) -> None:
    _assert_rejected(
        task,
        data_file,
        ("update", "1", "--title", title),
        1,
        lambda err: err == "Error: Title is required.\n",
    )


@pytest.mark.parametrize("raw", ["abc", "01", "+1"])
def test_update_invalid_id(task: RunCli, data_file: Path, raw: str) -> None:
    _assert_rejected(
        task,
        data_file,
        ("update", raw, "--title", "X"),
        1,
        lambda err: (
            err == f"Error: Task ID must be a positive whole number (got {raw!r}).\n"
        ),
    )


def test_update_unknown_id(task: RunCli, data_file: Path) -> None:
    _assert_rejected(
        task,
        data_file,
        ("update", "99", "--title", "X"),
        1,
        lambda err: (
            err == "Error: No task with ID 99. Run 'taskflow list' to see task IDs.\n"
        ),
    )
