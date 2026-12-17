# TaskFlow

TaskFlow is a single-user command-line task manager. You create tasks with a title and an optional description, list and view them, move them between **Pending**, **In Progress** and **Completed**, edit them and delete them. Each run performs one command and exits with a meaningful exit code. Tasks are kept between runs in a JSON file, and every save is atomic.

TaskFlow uses only the Python standard library at runtime.

## Install and run

You need Python **3.14.x** and [uv](https://docs.astral.sh/uv/) 0.13 or newer.

```bash
uv sync                      # create .venv from uv.lock and install TaskFlow plus dev tools
uv run taskflow --help       # list every command
uv run taskflow add "Write report" -d "Q4 numbers"
uv run taskflow list
```

`python -m taskflow …` works too, once the environment is active.

## Commands

| Command | What it does |
|---------|--------------|
| `add TITLE [-d DESCRIPTION]` | Create a task with status Pending |
| `list` | List all tasks in ID order |
| `view ID` | Show every field of one task |
| `update ID [--title TITLE] [--description TEXT \| --clear-description]` | Change the title and/or description |
| `status ID STATUS` | Change the status (`pending`, `in-progress`, `completed`; case is ignored) |
| `delete ID` | Permanently delete a task; its ID is never reused |
| `help [COMMAND]` | Same as `--help`, or `COMMAND --help` |

Global options: `--data-file PATH`, `-v`/`--verbose` (diagnostic logs on stderr, with the home folder shown as `~` and no task text), and `-h`/`--help`.

The full contract, with every message, is in [specs/001-taskflow-cli-tasks/contracts/cli.md](specs/001-taskflow-cli-tasks/contracts/cli.md).

## Where tasks are stored

By default tasks are stored in `~/.taskflow/tasks.json`. The folder and file are created on the first save. Use `--data-file PATH` to use another file for a single run. The format is versioned and described in [contracts/data-file.schema.json](specs/001-taskflow-cli-tasks/contracts/data-file.schema.json). TaskFlow never overwrites a file it cannot read.

## Exit codes

| Code | Meaning |
|------|---------|
| 0 | Success |
| 1 | Operation rejected (invalid input, unknown task ID, invalid status change) or an unexpected internal error |
| 2 | Usage error (unknown command, missing or extra arguments) |
| 3 | Data file error (unreadable, invalid, unwritable, or written by a newer TaskFlow) |

A non-zero exit code means no data has changed.

## Quality gates

```bash
uv run ruff format --check .
uv run ruff check .
uv run mypy
uv run pytest                    # all tests except timing checks; package coverage must be at least 80%
uv run coverage report --include="*/taskflow/models.py,*/taskflow/service.py" --fail-under=80   # domain coverage gate
uv run pytest -m performance --no-cov   # SC-002 timing checks (1,000 tasks, under 1 s per command)
```

CI (`.github/workflows/ci.yml`) runs these gates on every push and pull request in two required jobs: `test` runs the first five commands and `performance` runs the timing checks. See [quickstart.md](specs/001-taskflow-cli-tasks/quickstart.md) for the full validation walkthrough and [plan.md](specs/001-taskflow-cli-tasks/plan.md) (CI jobs) for why they are separate.

## Contributing

Work on a feature branch, never directly on `main`. Write tests first and watch them fail before writing the code. Use Conventional Commits (`test:`, `feat:`, `chore:`, `docs:`). Changes reach `main` only through a reviewed pull request with both CI jobs green (see [plan.md](specs/001-taskflow-cli-tasks/plan.md), Development Workflow).
