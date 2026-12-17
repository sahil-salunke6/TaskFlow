"""Acceptance tests for User Story 4: remove tasks."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

RunCli = Callable[..., tuple[int, str, str]]


@pytest.fixture
def three(run_cli: RunCli) -> RunCli:
    for title in ("First", "Old idea", "Third"):
        assert run_cli("add", title)[0] == 0
    return run_cli


def test_delete_removes_task(three: RunCli) -> None:
    code, out, err = three("delete", "2")
    assert (code, out, err) == (0, "Deleted task 2: Old idea\n", "")
    _, listing, _ = three("list")
    assert "First" in listing
    assert "Third" in listing
    assert "Old idea" not in listing
    code, out, err = three("view", "2")
    assert (code, out) == (1, "")
    assert err == "Error: No task with ID 2. Run 'taskflow list' to see task IDs.\n"


def test_deleted_ids_are_never_reused(three: RunCli) -> None:
    three("delete", "2")
    three("delete", "3")
    code, out, _ = three("add", "Fourth")
    assert (code, out) == (0, "Created task 4: Fourth\n")


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ("99", "Error: No task with ID 99. Run 'taskflow list' to see task IDs.\n"),
        ("abc", "Error: Task ID must be a positive whole number (got 'abc').\n"),
        ("01", "Error: Task ID must be a positive whole number (got '01').\n"),
    ],
)
def test_delete_rejected_changes_nothing(
    three: RunCli, data_file: Path, raw: str, message: str
) -> None:
    before = data_file.read_bytes()
    code, out, err = three("delete", raw)
    assert (code, out, err) == (1, "", message)
    assert data_file.read_bytes() == before
