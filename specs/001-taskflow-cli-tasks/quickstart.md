# Quickstart & Validation Guide: TaskFlow

**Feature**: [spec.md](./spec.md) | **CLI contract**: [contracts/cli.md](./contracts/cli.md) | **Data file**: [contracts/data-file.schema.json](./contracts/data-file.schema.json)

This guide shows how to check, from start to finish, that the feature works once it is implemented. Expected outputs are summarised here. The exact wording is in the CLI contract.

## Prerequisites

- Python **3.14.x** (`python --version` → `Python 3.14.*`)
- [uv](https://docs.astral.sh/uv/) **0.13.x** or newer

## Setup

```bash
uv sync                          # creates .venv on 3.14 from uv.lock, installs taskflow + dev tools
uv run taskflow --help           # lists all commands, exit 0
```

## 1. Quality gates (constitution merge gates)

```bash
uv run ruff format --check .
uv run ruff check .
uv run mypy
uv run pytest                    # all tests except the performance check; fails if package coverage < 80%
uv run coverage report --include="*/taskflow/models.py,*/taskflow/service.py" --fail-under=80   # domain coverage gate
uv run pytest -m performance --no-cov   # SC-002 timing tests (section 6)
```

Expected: every command exits 0. The first pytest summary shows package coverage of at least 80%, with the performance tests reported as deselected, because they are run by the last command instead. The domain coverage report for `models.py` and `service.py` is at least 80% (SC-006, constitution Testing constraint, research R10). CI runs these same commands in two required jobs: `test` runs the first five, and `performance` runs the last one (plan.md, CI jobs).

## 2. Demo walkthrough (SC-007)

Use a throwaway data file so your real `~/.taskflow/tasks.json` is not touched:

The commands below use bash syntax. In PowerShell, first define `function tf { uv run taskflow --data-file ./demo-tasks.json @args }`, then type `tf` wherever you see `$TF`.

```bash
export TF="uv run taskflow --data-file ./demo-tasks.json"

$TF list                                       # "No tasks yet. …"                  exit 0
$TF add "Write report" -d "Q4 numbers"         # "Created task 1: Write report"     exit 0
$TF add "Old idea"                             # "Created task 2: Old idea"
$TF add "Review budget"                        # "Created task 3: Review budget"
$TF list                                       # 3 rows, IDs 1-3, all Pending
$TF view 1                                     # all fields; Created == Updated
$TF update 1 --title "Write final report"      # title changed; view 1 → Updated time later
$TF status 1 in-progress                       # Pending → In Progress
$TF status 1 completed                         # In Progress → Completed
$TF status 1 pending                           # Completed → Pending (reopen allowed)
$TF delete 2                                   # "Deleted task 2: Old idea"
$TF add "New task"                             # "Created task 4: …" (ID 2 not reused)
$TF --help                                     # lists all commands
$TF help status                                # same as: $TF status --help
```

## 3. Rejection checks (SC-004)

Each of these exits **1** with an `Error:` message on stderr. Afterwards `demo-tasks.json` is byte-for-byte unchanged (check with `sha256sum` or `Get-FileHash` before and after):

```bash
$TF add "   "                         # Title is required.
$TF add "$(python -c 'print("x"*201)')"   # at most 200 characters (got 201)
$TF add "Ok" -d "$(python -c 'print("x"*2001)')"   # at most 2000 characters (got 2001)
$TF view abc                          # Task ID must be a positive whole number
$TF view 01                           # Task ID must be a positive whole number (no leading zeros)
$TF view 99                           # No task with ID 99
$TF update 99 --title "x"             # No task with ID 99
$TF update 1                          # Nothing to update
$TF status abc completed              # Task ID must be a positive whole number
$TF status 1 pending                  # Task 1 is already Pending
$TF status 1 done                     # Unknown status 'done'. Valid statuses: …
```

These exit **2** with usage help, and also leave the file unchanged: `$TF frobnicate`, `$TF add` (missing TITLE), `$TF status 1` (missing STATUS).

## 4. Data file safety (FR-020 to FR-023, SC-003, SC-005)

```bash
$TF list                                   # note the tasks
cp demo-tasks.json backup.json
echo "{ not json" > demo-tasks.json
$TF list                                   # exit 3, "Could not read task data from …"
$TF add "x"                                # exit 3; the file still contains "{ not json"
cp backup.json demo-tasks.json             # restore; list works again
```

- **First run**: pointing `--data-file` at a path in a folder that does not exist yet and running `add` creates the folder and the file.
- **Interrupted save**: covered by the automated test `tests/integration/test_storage_atomicity.py`, which makes the final replace step fail and checks that the old file is intact and no temporary file is left behind.
- **Persistence between runs**: every command above is a separate process, so seeing the tasks in later `list` output already shows they persist.

## 5. Verbose diagnostics (FR-031)

```bash
$TF list                 # stderr is empty
$TF -v list              # stderr shows DEBUG lines, e.g. "loaded 3 tasks from demo-tasks.json"
uv run taskflow -v list  # default file: the location is logged as "~/.taskflow/tasks.json"
```

Check for privacy (constitution Principle V, research R6): in the `-v` output, no task title appears, and the full path of your home folder does not appear anywhere. For example, `uv run taskflow -v list 2>&1 | grep -F "$HOME"` prints nothing; in PowerShell, `uv run taskflow -v list 2>&1 | Select-String -SimpleMatch $HOME` prints nothing. A location inside the home folder is shown starting with `~`, and any other location as its file name only.

## 6. Performance check (SC-002), run separately

This check measures time, so it is kept out of the default `uv run pytest` run and runs on its own. In CI it is the required `performance` job, which runs on every push and pull request (plan.md, CI jobs). Locally:

```bash
uv run pytest -m performance --no-cov
```

Expected: passes. It seeds 1,000 tasks and runs each of `list`, `view`, `add`, `update`, `status` and `delete` three times as `python -m taskflow` subprocesses. The median time for each command must be under **1.0 s** (SC-002). SC-002 is defined as a measurement on the developer's machine, so run it there before opening the pull request and record the result in the PR description (plan.md, Development Workflow). CI enforces the same threshold on every change.

## 7. First-time user check (SC-001), manual

Ask someone who has not used TaskFlow (or act as one: don't use this guide or the contract) to do the following, starting from `uv run taskflow --help` and using only the built-in help (`--help`, `help <command>`) and the messages TaskFlow prints. Time them from the first command:

1. Create a task with a description.
2. List the tasks.
3. View the new task.
4. Change its title.
5. Mark it In Progress, then Completed.
6. Delete it.

Use a throwaway file (`--data-file ./usability-tasks.json`).

**Pass**: all six steps are completed within **5 minutes**, without outside help. Record the time and any confusing help text or messages. Any confusion found is a usability issue to fix in the help text or messages before release.

## Clean up

```bash
rm -f demo-tasks.json backup.json usability-tasks.json
```
