"""Integration tests for JsonFileRepository against the data-file contract."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from taskflow.errors import DataFileError
from taskflow.models import Task, TaskCollection, TaskStatus
from taskflow.storage import JsonFileRepository, display_path

IST = timezone(timedelta(hours=5, minutes=30))
NOW = datetime(2026, 12, 17, 10, 15, tzinfo=IST)


def _record(task_id: int, **overrides: object) -> dict[str, Any]:
    record: dict[str, Any] = {
        "id": task_id,
        "title": f"Task {task_id}",
        "description": None,
        "status": "pending",
        "created_at": "2026-12-17T10:15:00+05:30",
        "updated_at": "2026-12-17T10:15:00+05:30",
    }
    record.update(overrides)
    return record


def _document(**overrides: object) -> dict[str, Any]:
    doc: dict[str, Any] = {
        "schema_version": 1,
        "next_id": 3,
        "tasks": [_record(1), _record(2)],
    }
    doc.update(overrides)
    return doc


def _write(path: Path, content: str | dict[str, Any]) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = content if isinstance(content, str) else json.dumps(content)
    path.write_bytes(text.encode("utf-8"))
    return path.read_bytes()


def test_missing_file_gives_empty_collection(data_file: Path) -> None:
    collection = JsonFileRepository(data_file).load()
    assert collection.tasks == {}
    assert collection.next_id == 1


def test_save_creates_missing_parent_folder(data_file: Path) -> None:
    assert not data_file.parent.exists()
    JsonFileRepository(data_file).save(TaskCollection())
    assert data_file.exists()


def test_round_trip_keeps_every_field(data_file: Path) -> None:
    collection = TaskCollection()
    collection.add("Write report 😀 — ünïcode", "line one\nline two", NOW)
    collection.add("Second", None, NOW)
    later = NOW + timedelta(minutes=5, microseconds=123456)
    second = collection.get(2)
    collection.tasks[2] = Task(
        id=2,
        title=second.title,
        description=None,
        status=TaskStatus.IN_PROGRESS,
        created_at=second.created_at,
        updated_at=later,
    )
    repo = JsonFileRepository(data_file)
    repo.save(collection)
    loaded = repo.load()
    assert loaded == collection
    assert loaded.get(2).updated_at.utcoffset() == timedelta(hours=5, minutes=30)
    assert "😀" in data_file.read_text(encoding="utf-8")


def test_written_file_layout(data_file: Path) -> None:
    collection = TaskCollection(
        tasks={},
        next_id=1,
    )
    for title in ("a", "b", "c"):
        collection.add(title, None, NOW)
    reordered = TaskCollection(
        tasks={k: collection.tasks[k] for k in (3, 1, 2)}, next_id=4
    )
    JsonFileRepository(data_file).save(reordered)
    raw = json.loads(data_file.read_text(encoding="utf-8"))
    assert list(raw) == ["schema_version", "next_id", "tasks"]
    assert raw["schema_version"] == 1
    assert raw["next_id"] == 4
    assert [t["id"] for t in raw["tasks"]] == [1, 2, 3]


def test_out_of_order_records_load(data_file: Path) -> None:
    _write(
        data_file,
        _document(next_id=4, tasks=[_record(3), _record(1), _record(2)]),
    )
    loaded = JsonFileRepository(data_file).load()
    assert [t.id for t in loaded.sorted_tasks()] == [1, 2, 3]


def test_display_path_inside_home(fake_home: Path) -> None:
    shown = display_path(fake_home / ".taskflow" / "tasks.json")
    assert shown == "~/.taskflow/tasks.json"
    assert str(fake_home) not in shown


def test_display_path_outside_home(fake_home: Path, tmp_path: Path) -> None:
    shown = display_path(tmp_path / "elsewhere" / "data.json")
    assert shown == "data.json"
    assert str(fake_home) not in shown


CORRUPT_CASES: dict[str, str | dict[str, Any]] = {
    "invalid_json": "{not json",
    "not_an_object": "[]",
    "missing_key": {"schema_version": 1, "tasks": []},
    "wrong_type": _document(next_id="3"),
    "bool_id": _document(tasks=[_record(True)]),
    "unknown_status": _document(tasks=[_record(1, status="done")]),
    "duplicate_ids": _document(tasks=[_record(1), _record(1)]),
    "next_id_not_greater": _document(next_id=2),
    "invalid_timestamp": _document(tasks=[_record(1, created_at="yesterday")]),
    "naive_timestamp": _document(
        tasks=[
            _record(
                1,
                created_at="2026-12-17T10:15:00",
                updated_at="2026-12-17T10:15:00",
            )
        ]
    ),
    "invalid_title": _document(tasks=[_record(1, title="   ")]),
    "multiline_title": _document(tasks=[_record(1, title="a\nb")]),
    "untrimmed_title": _document(tasks=[_record(1, title=" padded ")]),
    "empty_description": _document(tasks=[_record(1, description="")]),
    "extra_key": _document(extra=True),
    "extra_task_key": _document(tasks=[_record(1, colour="red")]),
    "updated_before_created": _document(
        tasks=[
            _record(
                1,
                created_at="2026-12-17T10:15:00+05:30",
                updated_at="2026-12-17T10:14:59+05:30",
            )
        ]
    ),
    "old_schema_version": _document(schema_version=0),
    "not_utf8": "",
}


@pytest.mark.parametrize("case", sorted(CORRUPT_CASES))
def test_corrupt_file_raises_and_is_left_unchanged(case: str, tmp_path: Path) -> None:
    path = tmp_path / f"{case}.json"
    if case == "not_utf8":
        path.write_bytes(b"\xff\xfe\x00garbage")
        before = path.read_bytes()
    else:
        before = _write(path, CORRUPT_CASES[case])
    with pytest.raises(DataFileError) as exc:
        JsonFileRepository(path).load()
    assert exc.value.path == path
    message = str(exc.value)
    assert message.startswith(f"Could not read task data from {path}: ")
    assert message.endswith(". The file was not changed; fix or move it and try again.")
    assert path.read_bytes() == before


def test_newer_schema_version_asks_to_upgrade(tmp_path: Path) -> None:
    path = tmp_path / "tasks.json"
    before = _write(path, _document(schema_version=2))
    with pytest.raises(DataFileError) as exc:
        JsonFileRepository(path).load()
    assert str(exc.value) == (
        f"{path} uses data format version 2, but this TaskFlow supports up to 1. "
        "Please upgrade TaskFlow."
    )
    assert exc.value.path == path
    assert path.read_bytes() == before


def test_storage_logging_hides_home_and_task_text(
    fake_home: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = fake_home / ".taskflow" / "tasks.json"
    repo = JsonFileRepository(path)
    collection = TaskCollection()
    collection.add("Secret title", "Secret description", NOW)
    with caplog.at_level(logging.DEBUG, logger="taskflow"):
        repo.load()
        repo.save(collection)
        repo.load()
    messages = [r.getMessage() for r in caplog.records]
    assert messages, "storage should log at DEBUG level"
    assert all("~/.taskflow/tasks.json" in m for m in messages)
    for text in messages:
        assert str(fake_home) not in text
        assert fake_home.as_posix() not in text
        assert "Secret" not in text
