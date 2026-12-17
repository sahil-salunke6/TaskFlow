"""SC-002 timing checks: every command finishes in under 1 s with 1,000 tasks.

Run separately with ``uv run pytest -m performance --no-cov`` (research.md R10).
"""

from __future__ import annotations

import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.performance

TASK_COUNT = 1000
RUNS = 3
LIMIT_SECONDS = 1.0


def seed_data_file(path: Path) -> None:
    """Write 1,000 valid tasks straight from the data-file contract."""
    stamp = "2026-12-17T10:15:00.000000+05:30"
    statuses = ["pending", "in_progress", "completed"]
    document = {
        "schema_version": 1,
        "next_id": TASK_COUNT + 1,
        "tasks": [
            {
                "id": n,
                "title": f"Task number {n}",
                "description": f"Description for task {n}\nwith a second line",
                "status": statuses[n % 3] if n != 500 else "pending",
                "created_at": stamp,
                "updated_at": stamp,
            }
            for n in range(1, TASK_COUNT + 1)
        ],
    }
    path.write_text(json.dumps(document, indent=2), encoding="utf-8")


@pytest.mark.parametrize(
    ("command", "args"),
    [
        ("list", []),
        ("view", ["500"]),
        ("add", ["Perf task"]),
        ("status", ["500", "in-progress"]),
        ("update", ["500", "--title", "Renamed"]),
        ("delete", ["500"]),
    ],
)
def test_command_is_fast_with_1000_tasks(
    command: str, args: list[str], tmp_path: Path
) -> None:
    env = {**os.environ, "NO_COLOR": "1"}
    durations = []
    for run in range(RUNS):
        data_file = tmp_path / f"tasks-{run}.json"
        seed_data_file(data_file)
        argv = [sys.executable, "-m", "taskflow", "--data-file", str(data_file)]
        start = time.perf_counter()
        result = subprocess.run(
            [*argv, command, *args], capture_output=True, env=env, check=False
        )
        durations.append(time.perf_counter() - start)
        assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert statistics.median(durations) < LIMIT_SECONDS, durations
