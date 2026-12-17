"""Acceptance tests for User Story 1: capture and review tasks."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from taskflow.service import TaskService

RunCli = Callable[..., tuple[int, str, str]]

TIME = r"\d{4}-\d{2}-\d{2} \d{2}:\d{2} [+-]\d{2}:\d{2}"
GENERIC = (
    "Error: Something went wrong inside TaskFlow. "
    "Run the command again with --verbose for details.\n"
)


def test_add_creates_pending_task(run_cli: RunCli) -> None:
    code, out, err = run_cli("add", "Write report")
    assert (code, out, err) == (0, "Created task 1: Write report\n", "")
    code, out, _ = run_cli("view", "1")
    assert code == 0
    assert "  Status:      Pending\n" in out


def test_add_with_description_is_trimmed_and_kept(run_cli: RunCli) -> None:
    code, out, _ = run_cli("add", "  Write report  ", "-d", "  Q4 numbers ")
    assert (code, out) == (0, "Created task 1: Write report\n")
    _, out, _ = run_cli("view", "1")
    assert "  Title:       Write report\n" in out
    assert "  Description: Q4 numbers\n" in out


def test_list_shows_every_task_in_id_order(run_cli: RunCli) -> None:
    run_cli("add", "Write report")
    run_cli("add", "Review budget")
    run_cli("add", "A much longer task title than the others")
    code, out, err = run_cli("list")
    assert code == 0
    assert err == ""
    assert out == (
        "ID  STATUS   TITLE\n"
        "1   Pending  Write report\n"
        "2   Pending  Review budget\n"
        "3   Pending  A much longer task title than the others\n"
    )


def test_list_with_no_tasks(run_cli: RunCli) -> None:
    code, out, err = run_cli("list")
    assert code == 0
    assert out == 'No tasks yet. Create one with: taskflow add "My first task"\n'
    assert err == ""


def test_view_shows_every_field(run_cli: RunCli) -> None:
    run_cli("add", "One")
    run_cli("add", "Two")
    run_cli("add", "Write report", "-d", "Q4 numbers")
    code, out, err = run_cli("view", "3")
    assert code == 0
    assert err == ""
    assert re.fullmatch(
        "Task 3\n"
        "  Title:       Write report\n"
        "  Status:      Pending\n"
        "  Description: Q4 numbers\n"
        f"  Created:     {TIME}\n"
        f"  Updated:     {TIME}\n",
        out,
    )


def test_view_without_description(run_cli: RunCli) -> None:
    run_cli("add", "Bare")
    _, out, _ = run_cli("view", "1")
    assert "  Description: (none)\n" in out


def test_view_indents_multiline_description(run_cli: RunCli) -> None:
    run_cli("add", "Multi", "-d", "line one\nline two\nline three")
    _, out, _ = run_cli("view", "1")
    assert (
        "  Description: line one\n               line two\n               line three\n"
    ) in out


def test_tasks_persist_across_runs(run_cli: RunCli, data_file: Path) -> None:
    run_cli("add", "First", "-d", "with description")
    run_cli("add", "Second")
    assert data_file.exists()
    _, first_list, _ = run_cli("list")
    _, again, _ = run_cli("list")
    assert first_list == again
    assert "First" in again
    assert "Second" in again


@pytest.mark.parametrize("title", ["", "   "])
def test_add_blank_title_is_rejected(
    run_cli: RunCli, data_file: Path, title: str
) -> None:
    code, out, err = run_cli("add", title)
    assert (code, out, err) == (1, "", "Error: Title is required.\n")
    assert not data_file.exists()


def test_unicode_and_quotes_round_trip(run_cli: RunCli) -> None:
    titles = ["Prüfung 😀 計画", """He said "hi" and it's 'done'"""]
    for n, title in enumerate(titles, start=1):
        code, out, _ = run_cli("add", title)
        assert (code, out) == (0, f"Created task {n}: {title}\n")
        _, out, _ = run_cli("view", str(n))
        assert f"  Title:       {title}\n" in out


def test_overlong_title_is_rejected(run_cli: RunCli) -> None:
    code, _, err = run_cli("add", "a" * 213)
    assert code == 1
    assert err == "Error: Title must be at most 200 characters (got 213).\n"


def test_multiline_title_is_rejected(run_cli: RunCli) -> None:
    code, _, err = run_cli("add", "one\ntwo")
    assert code == 1
    assert err == "Error: Title must be a single line.\n"


@pytest.mark.parametrize("raw", ["abc", "01", "+1"])
def test_view_invalid_id(run_cli: RunCli, raw: str) -> None:
    code, out, err = run_cli("view", raw)
    assert (code, out) == (1, "")
    assert err == f"Error: Task ID must be a positive whole number (got {raw!r}).\n"


def test_view_unknown_id(run_cli: RunCli) -> None:
    code, out, err = run_cli("view", "99")
    assert (code, out) == (1, "")
    assert err == "Error: No task with ID 99. Run 'taskflow list' to see task IDs.\n"


def test_overlong_description_changes_nothing(run_cli: RunCli, data_file: Path) -> None:
    run_cli("add", "Existing")
    before = data_file.read_bytes()
    code, out, err = run_cli("add", "Ok", "-d", "d" * 2001)
    assert (code, out) == (1, "")
    assert err == "Error: Description must be at most 2000 characters (got 2001).\n"
    assert data_file.read_bytes() == before
    _, listing, _ = run_cli("list")
    assert "Existing" in listing
    assert "Ok" not in listing


def test_add_without_title_is_usage_error(run_cli: RunCli, data_file: Path) -> None:
    run_cli("add", "Existing")
    before = data_file.read_bytes()
    code, out, err = run_cli("add")
    lines = err.strip().splitlines()
    assert code == 2
    assert out == ""
    assert lines[0].startswith("usage: taskflow add")
    assert "the following arguments are required: TITLE" in lines[-1]
    assert data_file.read_bytes() == before


@pytest.mark.parametrize("command", [("list",), ("add", "New")])
def test_corrupt_data_file_exits_3(
    run_cli: RunCli, data_file: Path, command: tuple[str, ...]
) -> None:
    data_file.parent.mkdir(parents=True)
    data_file.write_text("{broken", encoding="utf-8")
    before = data_file.read_bytes()
    code, out, err = run_cli(*command)
    assert code == 3
    assert out == ""
    assert err.startswith(f"Error: Could not read task data from {data_file}: ")
    assert data_file.read_bytes() == before


def test_verbose_logs_never_show_home_or_titles(
    fake_home: Path, run_main: RunCli
) -> None:
    code, _, add_err = run_main("-v", "add", "Secret title")
    assert code == 0
    code, out, list_err = run_main("-v", "list")
    assert code == 0
    assert "Secret title" in out
    for err in (add_err, list_err):
        assert "~/.taskflow/tasks.json" in err
        assert "DEBUG" in err
        assert str(fake_home) not in err
        assert fake_home.as_posix() not in err
        assert "Secret title" not in err
    assert (fake_home / ".taskflow" / "tasks.json").exists()


def test_unexpected_error_end_to_end(
    fake_home: Path, run_cli: RunCli, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(self: TaskService) -> None:
        raise RuntimeError(f"boom in {fake_home}")

    monkeypatch.setattr(TaskService, "list_tasks", boom)
    code, out, err = run_cli("list")
    assert (code, out, err) == (1, "", GENERIC)
    code, out, err = run_cli("-v", "list")
    assert code == 1
    assert GENERIC.strip() in err
    assert "Traceback" in err
    assert str(fake_home) not in err
    assert fake_home.as_posix() not in err


def test_python_m_taskflow_round_trip(tmp_path: Path) -> None:
    env = {k: v for k, v in os.environ.items() if k != "PYTHONIOENCODING"}
    env["NO_COLOR"] = "1"
    data = str(tmp_path / "tasks.json")
    title = "Café ☕ 😀"
    results = [
        subprocess.run(
            [sys.executable, "-m", "taskflow", "--data-file", data, *args],
            capture_output=True,
            env=env,
            check=False,
        )
        for args in (["add", title], ["list"])
    ]
    assert [r.returncode for r in results] == [0, 0]
    assert title in results[1].stdout.decode("utf-8")
