"""Acceptance tests for CLI behaviour shared by every command."""

from __future__ import annotations

import io
import logging
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from taskflow import cli
from taskflow.errors import (
    DataFileError,
    InvalidStatusTransitionError,
    TaskNotFoundError,
    ValidationError,
)
from taskflow.storage import JsonFileRepository

RunCli = Callable[..., tuple[int, str, str]]

GENERIC = (
    "Error: Something went wrong inside TaskFlow. "
    "Run the command again with --verbose for details.\n"
)


# --- Usage errors ------------------------------------------------------------


def test_no_command_is_usage_error(run_cli: RunCli) -> None:
    code, out, err = run_cli()
    lines = err.strip().splitlines()
    assert code == 2
    assert out == ""
    assert lines[0].startswith("usage: taskflow")
    assert lines[-1].startswith("taskflow: error:")
    assert "required: COMMAND" in lines[-1]
    assert "Error: " not in err


def test_unknown_command_is_usage_error(run_cli: RunCli) -> None:
    code, out, err = run_cli("frobnicate")
    lines = err.strip().splitlines()
    assert code == 2
    assert out == ""
    assert lines[0].startswith("usage: taskflow")
    assert lines[-1].startswith("taskflow: error:")
    assert "invalid choice: 'frobnicate'" in lines[-1]
    assert "Error: " not in err


def test_help_option_exits_zero_quietly(run_cli: RunCli) -> None:
    code, out, err = run_cli("--help")
    assert code == 0
    assert out.startswith("usage: taskflow")
    assert err == ""


def test_default_data_file_is_in_home(fake_home: Path) -> None:
    parser = cli.build_parser()
    assert parser.get_default("data_file") == fake_home / ".taskflow" / "tasks.json"


# --- Error-to-exit-code mapping ---------------------------------------------


def _raiser(exc: BaseException) -> Callable[[], None]:
    def action() -> None:
        raise exc

    return action


@pytest.mark.parametrize(
    ("exc", "code", "stderr"),
    [
        (ValidationError("Title is required."), 1, "Error: Title is required.\n"),
        (
            TaskNotFoundError(99),
            1,
            "Error: No task with ID 99. Run 'taskflow list' to see task IDs.\n",
        ),
        (
            InvalidStatusTransitionError("Task 1 is already In Progress."),
            1,
            "Error: Task 1 is already In Progress.\n",
        ),
        (
            DataFileError("Could not read task data from x: bad.", Path("x")),
            3,
            "Error: Could not read task data from x: bad.\n",
        ),
    ],
)
def test_run_command_maps_errors(
    exc: BaseException,
    code: int,
    stderr: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli.configure_logging(verbose=False)
    assert cli.run_command(_raiser(exc)) == code
    out, err = capsys.readouterr()
    assert out == ""
    assert err == stderr


def test_run_command_success(capsys: pytest.CaptureFixture[str]) -> None:
    cli.configure_logging(verbose=False)
    assert cli.run_command(lambda: None) == 0
    assert capsys.readouterr().err == ""


def test_unexpected_error_without_verbose(
    fake_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cli.configure_logging(verbose=False)
    assert cli.run_command(_raiser(RuntimeError(f"boom in {fake_home}"))) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert err == GENERIC
    assert "Traceback" not in err
    assert "boom" not in err


def test_unexpected_error_with_verbose_is_redacted(
    fake_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cli.configure_logging(verbose=True)
    assert cli.run_command(_raiser(RuntimeError(f"boom in {fake_home}"))) == 1
    err = capsys.readouterr().err
    assert GENERIC.strip() in err
    assert "Traceback" in err
    assert "RuntimeError" in err
    assert "boom in ~" in err
    assert str(fake_home) not in err
    assert fake_home.as_posix() not in err


# --- Verbose logging ----------------------------------------------------------


def test_logging_is_silent_by_default(capsys: pytest.CaptureFixture[str]) -> None:
    cli.configure_logging(verbose=False)
    logging.getLogger("taskflow.storage").debug("hello debug")
    assert capsys.readouterr().err == ""


def test_verbose_logging_goes_to_stderr_once(
    capsys: pytest.CaptureFixture[str],
) -> None:
    cli.configure_logging(verbose=True)
    cli.configure_logging(verbose=True)
    logging.getLogger("taskflow.storage").debug("hello debug")
    err = capsys.readouterr().err
    assert err.count("hello debug") == 1


def test_verbose_storage_log_redacts_home(
    fake_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cli.configure_logging(verbose=True)
    JsonFileRepository(fake_home / ".taskflow" / "tasks.json").load()
    err = capsys.readouterr().err
    assert "~/.taskflow/tasks.json" in err
    assert str(fake_home) not in err
    assert fake_home.as_posix() not in err


def test_home_redacting_formatter(fake_home: Path) -> None:
    formatter = cli.HomeRedactingFormatter("%(message)s")
    plain = logging.LogRecord(
        "taskflow", logging.DEBUG, __file__, 1, f"at {fake_home}", None, None
    )
    try:
        raise RuntimeError(f"failed at {fake_home.as_posix()}/x")
    except RuntimeError:
        exc_info = sys.exc_info()
    with_exc = logging.LogRecord(
        "taskflow", logging.ERROR, __file__, 1, f"oops {fake_home}", None, exc_info
    )
    for record in (plain, with_exc):
        text = formatter.format(record)
        assert "~" in text
        assert str(fake_home) not in text
        assert fake_home.as_posix() not in text


# --- Output encoding ----------------------------------------------------------


@pytest.mark.parametrize("stream_name", ["stdout", "stderr"])
def test_main_reconfigures_non_utf8_streams(
    stream_name: str, monkeypatch: pytest.MonkeyPatch, plain_env: None
) -> None:
    stream = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    monkeypatch.setattr(sys, stream_name, stream)
    cli.main(["--help"])
    assert stream.encoding.lower().replace("-", "") == "utf8"
    stream.write("→ 😀")
    stream.flush()


# --- Subprocess smoke test ----------------------------------------------------


def test_python_m_taskflow_help() -> None:
    env = {k: v for k, v in os.environ.items() if k != "PYTHONIOENCODING"}
    env["NO_COLOR"] = "1"
    result = subprocess.run(
        [sys.executable, "-m", "taskflow", "--help"],
        capture_output=True,
        env=env,
        check=False,
    )
    assert result.returncode == 0
    assert result.stdout.decode("utf-8").startswith("usage: taskflow")


# --- help command -------------------------------------------------------------


def test_help_command_matches_help_option(run_cli: RunCli) -> None:
    code, out, err = run_cli("help")
    assert (code, err) == (0, "")
    _, expected, _ = run_cli("--help")
    assert out == expected
    for command in ("add", "list", "view", "update", "status", "delete", "help"):
        assert command in out


def test_help_for_one_command(run_cli: RunCli) -> None:
    code, out, err = run_cli("help", "status")
    assert (code, err) == (0, "")
    _, expected, _ = run_cli("status", "--help")
    assert out == expected
    assert out.startswith("usage: taskflow status")


def test_help_unknown_command_is_usage_error(run_cli: RunCli) -> None:
    code, out, err = run_cli("help", "nosuch")
    lines = err.strip().splitlines()
    assert code == 2
    assert out == ""
    assert lines[0].startswith("usage: taskflow help")
    assert lines[-1].startswith("taskflow help: error:")
    assert "invalid choice: 'nosuch'" in lines[-1]
    assert lines[-1].count("'help'") == 1
