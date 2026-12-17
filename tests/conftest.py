"""Shared fixtures for the TaskFlow test suite."""

from __future__ import annotations

import copy
import logging
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from taskflow.models import TaskCollection

START = datetime(2026, 12, 17, 10, 15, tzinfo=timezone(timedelta(hours=5, minutes=30)))


class FixedClock:
    """A clock returning tz-aware datetimes that advance one second per call."""

    def __init__(self, start: datetime = START) -> None:
        self._next = start
        self.calls = 0

    def __call__(self) -> datetime:
        now = self._next
        self._next += timedelta(seconds=1)
        self.calls += 1
        return now


class InMemoryRepository:
    """A TaskRepository that keeps deep copies in memory and counts saves."""

    def __init__(self, collection: TaskCollection | None = None) -> None:
        self._stored = copy.deepcopy(collection) if collection else TaskCollection()
        self.save_count = 0

    def load(self) -> TaskCollection:
        return copy.deepcopy(self._stored)

    def save(self, collection: TaskCollection) -> None:
        self._stored = copy.deepcopy(collection)
        self.save_count += 1

    @property
    def stored(self) -> TaskCollection:
        return copy.deepcopy(self._stored)


RunCli = Callable[..., tuple[int, str, str]]


@pytest.fixture(autouse=True)
def _reset_taskflow_logger() -> Iterator[None]:
    """Undo any logging configuration a test applied to the taskflow logger."""
    yield
    logger = logging.getLogger("taskflow")
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
    logger.propagate = True
    logger.setLevel(logging.NOTSET)


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock()


@pytest.fixture
def repo() -> InMemoryRepository:
    return InMemoryRepository()


@pytest.fixture
def data_file(tmp_path: Path) -> Path:
    return tmp_path / "nested" / "tasks.json"


@pytest.fixture
def fake_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    return home


@pytest.fixture
def plain_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.delenv("FORCE_COLOR", raising=False)


@pytest.fixture
def run_main(
    capsys: pytest.CaptureFixture[str], plain_env: None
) -> Callable[..., tuple[int, str, str]]:
    """Run ``taskflow.cli.main`` with the given argv, without --data-file."""
    from taskflow.cli import main

    def _run(*args: str) -> tuple[int, str, str]:
        capsys.readouterr()
        code = main(list(args))
        out, err = capsys.readouterr()
        return code, out, err

    return _run


@pytest.fixture
def run_cli(data_file: Path, run_main: RunCli) -> RunCli:
    """Run ``taskflow.cli.main`` against the test data file."""

    def _run(*args: str) -> tuple[int, str, str]:
        return run_main("--data-file", str(data_file), *args)

    return _run
