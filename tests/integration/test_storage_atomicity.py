"""Atomic-save tests for JsonFileRepository (research.md R3)."""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import TextIO

import pytest

from taskflow.errors import DataFileError
from taskflow.models import TaskCollection
from taskflow.storage import JsonFileRepository

NOW = datetime(2026, 12, 17, 10, 15, tzinfo=timezone(timedelta(hours=5, minutes=30)))


@pytest.fixture
def saved(tmp_path: Path) -> tuple[JsonFileRepository, Path, bytes, TaskCollection]:
    path = tmp_path / "tasks.json"
    repo = JsonFileRepository(path)
    collection = TaskCollection()
    collection.add("Original", None, NOW)
    repo.save(collection)
    collection.add("New", None, NOW)
    return repo, path, path.read_bytes(), collection


def _assert_untouched(path: Path, before: bytes) -> None:
    assert path.read_bytes() == before
    assert sorted(p.name for p in path.parent.iterdir()) == [path.name]


def test_failed_replace_keeps_original_and_removes_temp(
    saved: tuple[JsonFileRepository, Path, bytes, TaskCollection],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo, path, before, collection = saved

    def broken_replace(src: object, dst: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", broken_replace)
    with pytest.raises(DataFileError) as exc:
        repo.save(collection)
    assert str(exc.value).startswith(f"Could not save tasks to {path}: ")
    assert str(exc.value).endswith(". Your previous tasks are unchanged.")
    assert exc.value.path == path
    _assert_untouched(path, before)


def test_failed_serialization_keeps_original_and_removes_temp(
    saved: tuple[JsonFileRepository, Path, bytes, TaskCollection],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo, path, before, collection = saved

    def broken_dump(obj: object, fp: TextIO, **kwargs: object) -> None:
        fp.write('{"schema_version": 1, "next_')
        raise ValueError("serialization failed")

    monkeypatch.setattr(json, "dump", broken_dump)
    with pytest.raises(DataFileError) as exc:
        repo.save(collection)
    assert str(exc.value).startswith(f"Could not save tasks to {path}: ")
    _assert_untouched(path, before)
