---

description: "Task list for TaskFlow Command-Line Task Management"
---

# Tasks: TaskFlow Command-Line Task Management

**Input**: Design documents from `specs/001-taskflow-cli-tasks/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/cli.md](./contracts/cli.md), [contracts/data-file.schema.json](./contracts/data-file.schema.json), [quickstart.md](./quickstart.md)

**Tests**: REQUIRED. Constitution Principle II (Test-First, NON-NEGOTIABLE) and spec SC-006 require them. In every phase the test tasks come first and MUST be seen to fail before the implementation tasks that follow them.

**Organization**: Tasks are grouped by user story so each story can be implemented, tested and demonstrated on its own.

**Workflow** (plan.md, Development Workflow; constitution Development Workflow & Quality Gates): Every task below is done on the feature branch `001-taskflow-cli-tasks`, never on `main` or `master`. The finished work reaches `main` only through a reviewed pull request with every CI gate passing. These are working rules, not tasks, so no task IDs are given to Git steps.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different file, no dependency on an incomplete task)
- **[Story]**: The user story the task belongs to (US1–US4)
- `models.py`, `service.py` and `cli.py` are single files shared across stories (plan.md, Structure Decision), so implementation tasks that touch the same file are never marked [P] together

## Path Conventions

Single project with the `src/` layout from plan.md: application code in `src/taskflow/`, tests in `tests/{unit,integration,acceptance,performance}/`. `tests/performance/` holds only the SC-002 timing check, which is excluded from the default run (research.md R10).

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Project scaffolding, toolchain and CI on Python 3.14 (constitution Technology & Quality Constraints)

- [ ] T001 Create `pyproject.toml` at the repository root as described in plan.md Technical Context and Constitution Check rows I and T1–T5:
  - `[project]`: name `taskflow`, version `0.1.0`, `requires-python = ">=3.14,<3.15"`, no runtime dependencies, `[project.scripts] taskflow = "taskflow.cli:main"`.
  - `[build-system]`: `uv_build`.
  - `[dependency-groups] dev`: pytest, pytest-cov, ruff, mypy.
  - `[tool.ruff]`: target `py314`; lint rules E, F, W, I, N, UP, B, SIM, D (`pydocstyle.convention = "google"`) and ANN; per-file-ignore D for `tests/**`.
  - `[tool.mypy]`: `strict = true`, `files = ["src", "tests"]`.
  - `[tool.pytest.ini_options]`: `testpaths = ["tests"]`; `markers = ["performance: SC-002 timing checks, run separately"]`; `addopts = '-m "not performance" --cov=taskflow --cov-report=term-missing'`.
  - `[tool.coverage]`: `run.branch = true`; `report.fail_under = 80` (whole-package gate).
  - A comment directly above `[tool.coverage.report]` recording the second gate, which must also pass (research.md R10): `uv run coverage report --include="*/taskflow/models.py,*/taskflow/service.py" --fail-under=80` (domain logic, constitution Testing constraint). Also record that the performance check runs with `uv run pytest -m performance --no-cov`.
- [ ] T002 Create `.python-version` (content `3.14`), `src/taskflow/__init__.py` (module docstring only), and the empty folders `tests/unit/`, `tests/integration/`, `tests/acceptance/`, `tests/performance/`, following the source tree in plan.md.
- [ ] T003 Run `uv lock` and `uv sync`. Commit `uv.lock`. Confirm `uv run python -VV` reports 3.14.x and that the installed tool versions are at least those verified in research.md R1. If any dependency fails on 3.14, stop and record it in plan.md, as the constitution's Dependency compatibility rule requires.
- [ ] T004 [P] Create `.github/workflows/ci.yml`. On push and pull request it runs, with `actions/setup-python` set to 3.14 and uv: `uv sync --locked`, `uv run ruff format --check .`, `uv run ruff check .`, `uv run mypy`, `uv run pytest` (whole-package coverage gate), then a separate step `uv run coverage report --include="*/taskflow/models.py,*/taskflow/service.py" --fail-under=80` (domain coverage gate, research.md R10). These are the constitution's merge gates. The performance check is not run in CI.
- [ ] T005 [P] Create `.gitignore` listing `.venv/`, `__pycache__/`, `.coverage`, `htmlcov/`, `dist/`, `.mypy_cache/`, `.ruff_cache/`, `.pytest_cache/`, `demo-tasks.json`, `backup.json` and `usability-tasks.json` (the throwaway files from quickstart.md).

**Checkpoint**: `uv run pytest` runs (no tests collected) and `uv run ruff check .` and `uv run mypy` pass on the empty package.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Error types, the domain model, the JSON repository, the service shell and the CLI skeleton that every user story builds on.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

### Tests for Foundation (write first, confirm they FAIL) ⚠️

- [ ] T006 [P] Create `tests/conftest.py` with these shared fixtures:
  - `FixedClock`: a callable that returns tz-aware datetimes, advancing by one second on each call.
  - `InMemoryRepository`: satisfies the `TaskRepository` port in data-model.md. `load()` returns a deep copy, and `save()` stores a deep copy and counts how many times it was called.
  - `data_file`: `tmp_path / "nested" / "tasks.json"`, a folder that does not exist yet.
  - `run_cli(*args)`: calls `taskflow.cli.main(["--data-file", str(data_file), *args])` and returns `(exit_code, stdout, stderr)` captured with `capsys`. Before each call it sets `NO_COLOR=1` and unsets `FORCE_COLOR` with `monkeypatch`, so argparse output is plain text (contracts/cli.md, Usage errors).
  - `fake_home`: uses `monkeypatch` to point `HOME` and `USERPROFILE` at `tmp_path / "home"`, so `Path.home()` resolves there. Returns that path. The privacy tests use it.
- [ ] T007 [P] Create `tests/unit/test_models.py` covering:
  - `validate_title`: trimming, empty or whitespace-only, 200 vs 201 characters, `\n` and `\r` rejected, emoji counted as one character each (data-model.md `Task.title`).
  - `validate_description`: trimming, `None` and whitespace-only become `None`, 2000 vs 2001 characters, line breaks kept (data-model.md `Task.description`).
  - `parse_task_id`: `"1"` accepted; `"abc"`, `"0"`, `"-3"`, `"1.5"` and `""` rejected, with the exact messages from data-model.md (`Task.id`).
  - `TaskStatus` stored values and display names (data-model.md `TaskStatus`).
  - `TaskCollection.add`, `get`, `remove` and `sorted_tasks`, including that `next_id` keeps increasing after the highest task is removed (data-model.md `TaskCollection.next_id`, `TaskCollection.tasks`).
- [ ] T008 [P] Create `tests/integration/test_storage.py` covering `JsonFileRepository` against contracts/data-file.schema.json:
  - Missing file gives an empty collection with `next_id == 1`.
  - `save` creates the missing parent folder.
  - A save–load round trip keeps every field, including tz-aware timestamps, multi-line descriptions and emoji (written with `ensure_ascii=False` as UTF-8).
  - The written file has the top-level keys `schema_version`, `next_id` and `tasks`, with `tasks` written in ascending ID order.
  - A valid file whose task records are out of order (for example IDs 3, 1, 2) loads without error, and `sorted_tasks()` returns them as 1, 2, 3 (data-model.md `TaskCollection.tasks`).
  - `display_path` (using `fake_home`): `fake_home / ".taskflow" / "tasks.json"` gives `~/.taskflow/tasks.json`, and a path outside the home folder gives its file name only. The result never contains `str(fake_home)` (research.md R6).
  - Each of these raises `DataFileError` naming the path and leaves the file bytes unchanged: invalid JSON; missing key; wrong type; unknown status; duplicate IDs; `next_id` ≤ the largest ID; invalid timestamp; invalid title; extra key.
  - `schema_version: 2` raises the "upgrade TaskFlow" `DataFileError` from contracts/cli.md.
- [ ] T009 [P] Create `tests/integration/test_storage_atomicity.py` covering research.md R3. Use `monkeypatch` to make `os.replace` raise `OSError`, and separately make serialization fail part-way. In both cases check that `DataFileError` ("Could not save tasks to …") is raised, the original file's bytes are unchanged, and no temporary file is left in the folder.
- [ ] T010 [P] Create `tests/acceptance/test_cli_general.py` with the skeleton tests:
  - **Usage errors keep argparse's format** (contracts/cli.md, Usage errors):
    - No command → exit 2, stdout empty; the first stderr line starts with `usage: taskflow`; the last stderr line starts with `taskflow: error:` and contains `required: COMMAND`.
    - Unknown command `frobnicate` → exit 2; the same usage line; the last line contains `invalid choice: 'frobnicate'`.
    - Neither stderr contains `Error: `.
  - `--help` → exit 0.
  - A successful run without `--verbose` writes nothing to stderr.
  - `HomeRedactingFormatter` (using `fake_home`): a log record whose message contains `str(fake_home)`, and a record logged with an exception whose message and traceback contain that path, both format to text containing `~` and not containing `str(fake_home)` or `fake_home.as_posix()` (research.md R6).
  - When `sys.stdout` is a non-UTF-8 text stream (simulate with `io.TextIOWrapper(io.BytesIO(), encoding="cp1252")`), `main` reconfigures it so that `→` and emoji can be written without `UnicodeEncodeError`.

### Implementation for Foundation

- [ ] T011 [P] Create `src/taskflow/errors.py` with the hierarchy from data-model.md (Error types) and research.md R7: `TaskFlowError`, `ValidationError`, `TaskNotFoundError`, `InvalidStatusTransitionError`, and `DataFileError` (which carries a `path: Path` attribute). Every class gets a docstring and type hints.
- [ ] T012 Create `src/taskflow/models.py`. It must have no I/O and no logging.
  - `TaskStatus` enum with stored values and display names (data-model.md `TaskStatus`).
  - Frozen `Task` dataclass with fields `id`, `title`, `description`, `status`, `created_at` and `updated_at` (data-model.md `Task.id`, `Task.title`, `Task.description`, `Task.status`, `Task.created_at`, `Task.updated_at`).
  - Validators `validate_title` (`Task.title`), `validate_description` (`Task.description`) and `parse_task_id` (`Task.id`), which raise `ValidationError` with the messages from data-model.md.
  - `TaskCollection` with `add(title, description, now)`, `get`, `remove` and `sorted_tasks` (data-model.md `TaskCollection.tasks`, `TaskCollection.next_id`). `sorted_tasks` always sorts by ID and does not rely on insertion order. `get` and `remove` raise `TaskNotFoundError("No task with ID <n>.")`, with the ID kept on the error. Model messages never name CLI commands or options (data-model.md, Layer boundary).
  - Makes the T007 tests pass. Status parsing and the transition table are added in T023.
- [ ] T013 Create `src/taskflow/service.py` containing:
  - The `TaskRepository` `Protocol` with `load()` and `save()` (data-model.md TaskRepository).
  - The `UNSET` sentinel.
  - The `TaskService.__init__(repository, clock=None)`. When `clock` is `None`, it uses `datetime.now().astimezone()`.
  - No operations yet. Each user story adds its own.
- [ ] T014 Create `src/taskflow/storage.py` with `JsonFileRepository(path)`, following research.md R3 and R4 and contracts/data-file.schema.json:
  - **Loading:** a missing file gives an empty collection. Task records are accepted in any order; order is never validated (data-model.md `TaskCollection.tasks`). Saving writes them in ascending ID order.
  - **Validation:** validate every field (data-model.md `Task.id`, `Task.title`, `Task.description`, `Task.status`, `Task.created_at`, `Task.updated_at`, `TaskCollection.next_id`) and that IDs are unique.
  - **Migrations:** a `MIGRATIONS: dict[int, Callable]` table that is empty for v1, and newer versions are rejected.
  - **Atomic save:** create the parent folder; `NamedTemporaryFile(dir=parent, delete=False)`; write UTF-8 JSON with `indent=2, ensure_ascii=False`; flush and `os.fsync`; `os.replace`; on any failure remove the temporary file.
  - **Errors:** every failure is wrapped as `DataFileError`, using the messages from contracts/cli.md.
  - **Logging:** at DEBUG level, log only the data file location and task counts or IDs (FR-031). Locations are always passed through `display_path(path)`, defined in this module. For a path inside `Path.home()` it returns `~/` plus the path relative to home, with forward slashes (for example `~/.taskflow/tasks.json`). For any other path it returns the file name only. The full home-folder path is never logged (constitution Principle V, research.md R6). `DataFileError` messages shown to the user still give the full path (contracts/cli.md).
  - Makes the T008 and T009 tests pass, including the `display_path` tests.
- [ ] T015 Create `src/taskflow/cli.py` and `src/taskflow/__main__.py`:
  - **Parser:** `build_parser()` creates `ArgumentParser(prog="taskflow")` with the global options `--data-file` (`metavar="PATH"`, default `Path.home() / ".taskflow" / "tasks.json"`) and `-v`/`--verbose`, plus required subcommands (`metavar="COMMAND"`), as in contracts/cli.md Invocation and Usage errors. argparse's own usage-error output is kept as it is.
  - **Logging setup:** `configure_logging(verbose)` gives the `taskflow` logger a `NullHandler` and `propagate=False`, and with `--verbose` adds a stderr `StreamHandler` at DEBUG level that uses `HomeRedactingFormatter`. This formatter replaces `str(Path.home())` and `Path.home().as_posix()` with `~` in the fully formatted record, traceback included (research.md R6).
  - **Output encoding:** on any stdout or stderr whose encoding is not UTF-8, call `reconfigure(encoding="utf-8", errors="replace")`.
  - **Entry point:** `main(argv: Sequence[str] | None = None) -> int` builds a `TaskService(JsonFileRepository(path))` and dispatches the subcommand. `ValidationError`, `TaskNotFoundError` and `InvalidStatusTransitionError` return 1; `DataFileError` returns 3. Each error prints `Error: <message>` to stderr. For `TaskNotFoundError`, the CLI adds ` Run 'taskflow list' to see task IDs.` (contracts/cli.md). Guidance that mentions CLI commands or options lives only in `cli.py`. Any unexpected `Exception` is logged with `logger.exception` and returns 1 with a generic message and no traceback (FR-028). argparse's `SystemExit` from parsing (exit 2 for usage errors, exit 0 for `--help`) is caught, and its code is returned unchanged, so `main` always returns an `int`.
  - **`__main__.py`:** calls `raise SystemExit(main())`.
  - Makes the T010 tests pass.

**Checkpoint**: The T006–T010 tests pass. `uv run taskflow --help` works. Ruff and mypy are clean.

---

## Phase 3: User Story 1 - Capture and review tasks (Priority: P1) 🎯 MVP

**Goal**: Create tasks with a title and optional description, list them, view one, and have them kept between runs (FR-001 to FR-005, FR-014 to FR-016, FR-019 to FR-025).

**Independent Test**: Create two tasks (one with a description, one without) in separate runs, then list and view each one. Both appear exactly as entered. A damaged data file gives exit 3 and is left unchanged.

### Tests for User Story 1 (write first, confirm they FAIL) ⚠️

- [ ] T016 [P] [US1] Create `tests/unit/test_service.py` with tests for `create_task`, `list_tasks` and `get_task`, using `InMemoryRepository` and `FixedClock`:
  - New tasks are Pending, with `created_at == updated_at` taken from the clock.
  - Title and description are trimmed, and a whitespace-only description is stored as `None`.
  - IDs go up 1, 2, 3.
  - An invalid title raises `ValidationError` and `save` is never called (FR-018).
  - `list_tasks` returns tasks in ID order.
  - `get_task` on an unknown ID raises `TaskNotFoundError`.
- [ ] T017 [P] [US1] Create `tests/acceptance/test_us1_capture_review.py`, which drives `run_cli` against contracts/cli.md (`add`, `list`, `view`) and covers:
  - spec User Story 1, scenarios 1–7;
  - persistence across separate `main()` calls;
  - the exact empty-list message;
  - `view` showing `Description: (none)`, multi-line descriptions indented, and the time format `YYYY-MM-DD HH:MM ±HH:MM`;
  - an emoji or non-English title surviving a round trip;
  - overlong or multi-line titles, and invalid or unknown IDs for `view`, exiting 1 with the contract message;
  - a corrupt data file making `list` and `add` exit 3 with the file's bytes unchanged.

### Implementation for User Story 1

- [ ] T018 [US1] In `src/taskflow/service.py`, implement `create_task(title, description=None)`, `list_tasks()` and `get_task(task_id)`. Validate input through the models validators (data-model.md `Task.title`, `Task.description`) before changing anything. Set `created_at` and `updated_at` from the clock (data-model.md `Task.created_at`, `Task.updated_at`). Assign IDs through `TaskCollection.add` (data-model.md `TaskCollection.next_id`). Log task IDs only at INFO or DEBUG level. Makes T016 pass.
- [ ] T019 [US1] In `src/taskflow/cli.py`, add the `add TITLE [-d DESCRIPTION]`, `list` and `view ID` subcommands. `view` parses the ID with `parse_task_id` (data-model.md `Task.id`). Add formatters for the `Created task …` message, the list table (`ID  STATUS  TITLE`, columns sized to their content, titles never cut short), the empty-list hint, and the `view` block with times shown as `%Y-%m-%d %H:%M` plus the `±HH:MM` offset. All output must match contracts/cli.md exactly. Makes T017 pass.

**Checkpoint**: The MVP works. `taskflow add`, `list` and `view` run from start to finish with persistence, and all US1 tests pass.

---

## Phase 4: User Story 2 - Track progress through status changes (Priority: P2)

**Goal**: Change a task's status according to the explicit transition table, rejecting a change to the same status and unknown statuses (FR-009 to FR-013).

**Independent Test**: Create a task and move it Pending → In Progress → Completed → Pending, checking with `view` and `list` after each step. Setting the status the task already has, or `done`, exits 1 and changes nothing.

### Tests for User Story 2 (write first, confirm they FAIL) ⚠️

- [ ] T020 [P] [US2] Add tests to `tests/unit/test_models.py`:
  - `TaskStatus.parse` accepts `pending`, `PENDING`, `In Progress`, `in-progress`, `in_progress`, `IN_PROGRESS` and `Completed`.
  - `TaskStatus.parse` rejects `done` and `""` with the "Valid statuses: Pending, In Progress, Completed" message.
  - A parametrized test covers all 9 cells of the transition table in data-model.md: 6 allowed and 3 same-status changes rejected with `InvalidStatusTransitionError`.
- [ ] T021 [P] [US2] Add `change_status` tests to `tests/unit/test_service.py`:
  - It returns the old status and the updated task.
  - `updated_at` moves forward and `created_at` stays the same (FR-009).
  - A same-status change raises and `save` is never called.
  - An unknown ID raises `TaskNotFoundError`.
- [ ] T022 [P] [US2] Create `tests/acceptance/test_us2_status.py`, which runs spec User Story 2 scenarios 1–5 through `run_cli` and checks:
  - the message `Task <id> (<title>): <Old> → <New>`;
  - status names are accepted in any letter case and with spaces, hyphens or underscores;
  - `list` shows the new status;
  - rejected changes leave the data file's bytes unchanged.

### Implementation for User Story 2

- [ ] T023 [US2] In `src/taskflow/models.py`, add `TaskStatus.parse(raw)` and an explicit `ALLOWED_TRANSITIONS: Mapping[TaskStatus, frozenset[TaskStatus]]`, plus `ensure_transition_allowed(task, new_status)`, which raises `InvalidStatusTransitionError` ("Task <id> is already <Status>."). All three follow data-model.md `TaskStatus` and `Task.status`. Makes T020 pass.
- [ ] T024 [US2] In `src/taskflow/service.py`, implement `change_status(task_id, new_status)`. It checks the transition before changing anything, sets `status` and `updated_at` (data-model.md `Task.status`, `Task.updated_at`), saves, and returns `(old_status, task)`. Makes T021 pass.
- [ ] T025 [US2] In `src/taskflow/cli.py`, add the `status ID STATUS` subcommand, which parses its arguments with `parse_task_id` and `TaskStatus.parse` and prints the message from contracts/cli.md. Makes T022 pass.

**Checkpoint**: User Stories 1 and 2 both work, and each can be tested on its own.

---

## Phase 5: User Story 3 - Correct task details (Priority: P3)

**Goal**: Change the title and/or description of an existing task, or clear the description, leaving other fields as they are (FR-006, FR-007, FR-009, FR-017).

**Independent Test**: Create a task. Change only its title, then only its description, then clear the description, checking with `view` after each step that only that field changed. ID, status and creation time stay the same.

### Tests for User Story 3 (write first, confirm they FAIL) ⚠️

- [ ] T026 [P] [US3] Add `update_task` tests to `tests/unit/test_service.py`:
  - title only;
  - description only;
  - `description=None` clears it;
  - both fields at once;
  - neither field → `ValidationError` with the domain message "Nothing to update: give a new title or description." The test also checks that the message contains no `--` and none of the option names `--title`, `--description` or `--clear-description` (data-model.md, Layer boundary);
  - an invalid new title → `ValidationError`;
  - an unknown ID → `TaskNotFoundError`;
  - for every rejection, `save` is never called;
  - `created_at` and `status` never change, and `updated_at` moves forward on success.
- [ ] T027 [P] [US3] Create `tests/acceptance/test_us3_edit.py`, which runs spec User Story 3 scenarios 1–5 through `run_cli` and checks:
  - each `Updated task <id> (<title>): <changes>` message from contracts/cli.md, including `title changed and description cleared`;
  - `--description ""` clears the description;
  - `--description` together with `--clear-description` exits 2;
  - `update 1` with no options exits 1 with the CLI message `Error: Nothing to update. Give --title, --description or --clear-description.`, and the data file is unchanged.

### Implementation for User Story 3

- [ ] T028 [US3] In `src/taskflow/service.py`, implement `update_task(task_id, *, title=UNSET, description=UNSET) -> tuple[Task, Task]`. It rejects a call where both fields are `UNSET`, validates the fields it is given (data-model.md `Task.title`, `Task.description`), updates them with `dataclasses.replace` along with `updated_at` (data-model.md `Task.updated_at`), saves, and returns `(before, after)`. Makes T026 pass.
- [ ] T029 [US3] In `src/taskflow/cli.py`, add the `update ID [--title TITLE] [--description TEXT | --clear-description]` subcommand, with the two description options in a mutually exclusive group. If none of `--title`, `--description` or `--clear-description` is given, the CLI prints the option-naming message from contracts/cli.md and returns 1 without calling the service; that message is defined only in `cli.py`. Otherwise map the options to `UNSET` or `None`, and build the change summary from `(before, after)` as in contracts/cli.md. Makes T027 pass.

**Checkpoint**: User Stories 1–3 all work, and each can be tested on its own.

---

## Phase 6: User Story 4 - Remove tasks (Priority: P4)

**Goal**: Permanently delete a task by ID, without a confirmation prompt and without ever reusing its ID (FR-002, FR-008).

**Independent Test**: Create three tasks and delete the middle one. `list` shows the other two, and `view` on the deleted ID exits 1 with "No task with ID …". After deleting the highest-numbered task, a new task still gets a new ID.

### Tests for User Story 4 (write first, confirm they FAIL) ⚠️

- [ ] T030 [P] [US4] Add `delete_task` tests to `tests/unit/test_service.py`:
  - it returns the removed task;
  - `next_id` is unchanged (data-model.md `TaskCollection.next_id`);
  - after deleting the highest ID, the next `create_task` gets a new ID;
  - an unknown ID raises `TaskNotFoundError` and `save` is never called.
- [ ] T031 [P] [US4] Create `tests/acceptance/test_us4_delete.py`, which runs spec User Story 4 scenarios 1–3 through `run_cli` and checks:
  - the message `Deleted task <id>: <title>`;
  - the "ID not reused" check across separate runs;
  - an unknown or invalid ID exits 1 and leaves the data file's bytes unchanged.

### Implementation for User Story 4

- [ ] T032 [US4] In `src/taskflow/service.py`, implement `delete_task(task_id) -> Task` using `TaskCollection.remove` (data-model.md `TaskCollection.tasks`, `TaskCollection.next_id`). It saves and returns the removed task. Makes T030 pass.
- [ ] T033 [US4] In `src/taskflow/cli.py`, add the `delete ID` subcommand, which prints the message from contracts/cli.md. Makes T031 pass.

**Checkpoint**: Every user story works and can be tested on its own.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Help, diagnostics, performance, documentation and the final quality gates.

- [ ] T034 [P] Add tests to `tests/acceptance/test_cli_general.py`:
  - **Help:** `help` prints the same text as `--help` and lists all seven commands; `help status` prints the same text as `status --help`; `help nosuch` exits 2.
  - **Verbose logging:** `-v list` writes DEBUG lines to stderr and never includes a task title.
  - **Home folder never shown in logs** (constitution Principle V, FR-031), using `fake_home`:
    - With no `--data-file`, so the default `~/.taskflow/tasks.json` inside the fake home is used, run `-v add "Secret title"` and then `-v list`. stderr contains `~/.taskflow/tasks.json` and contains neither `str(fake_home)`, `fake_home.as_posix()` nor `Secret title`.
    - Repeat with the service monkeypatched to raise `RuntimeError` under `-v`. The logged traceback also contains no home-folder path.
  - **Unexpected errors:** with the service monkeypatched to raise `RuntimeError`, the run exits 1, prints a generic `Error:` line, and shows no `Traceback` without `-v`.
  - **Performance (separate file):** create `tests/performance/test_performance.py`, with every test marked `@pytest.mark.performance` so the default run and CI skip it (research.md R10). For each of `list`, `view`, `add`, `update`, `status` and `delete`, seed a fresh data file with 1,000 valid tasks before every run. Time 3 runs of `python -m taskflow --data-file <file> <command>` as a subprocess, and assert the median wall-clock time is under 1.0 s (SC-002). Run it with `uv run pytest -m performance --no-cov`.
  - **Subprocess smoke test:** run `python -m taskflow` with `PYTHONIOENCODING` unset, adding an emoji title and listing it. Decode the output as UTF-8 and check the exit codes are 0.
- [ ] T035 In `src/taskflow/cli.py`, implement the `help [COMMAND]` subcommand, which reuses the help argparse already generates for the main parser or the named subparser (research.md R2, contracts/cli.md `help`). Makes the T034 tests in `tests/acceptance/test_cli_general.py` pass. The performance test needs no new code; it must pass when run with `uv run pytest -m performance --no-cov`.
- [ ] T036 [P] Write `README.md` at the repository root covering:
  - what TaskFlow is;
  - install and run steps (`uv sync`, `uv run taskflow …`);
  - the command summary, linking to `specs/001-taskflow-cli-tasks/contracts/cli.md`;
  - the default data file location `~/.taskflow/tasks.json` and `--data-file`;
  - exit codes;
  - how to run the quality gates, including the domain coverage gate and the separate performance check (link to quickstart.md);
  - the contribution rule: work on a feature branch and merge through a reviewed pull request (plan.md, Development Workflow).
- [ ] T037 Audit `src/taskflow/*.py` against constitution Principle I. Every public function, method and class must have type hints and a Google-style docstring with Args, Returns and Raises. There must be no bare `except:` and no `print` outside `cli.py` (Principle V). Fix whatever `uv run ruff check .`, `uv run ruff format .` and `uv run mypy` report until there are zero errors.
- [ ] T038 Run `uv run pytest` and confirm all tests pass and the whole-package coverage gate (at least 80%) passes. Then run the domain gate, `uv run coverage report --include="*/taskflow/models.py,*/taskflow/service.py" --fail-under=80`, and confirm it exits 0 (constitution Testing constraint, research.md R10). If either gate fails, add tests for the uncovered branches; never lower a threshold. Finally run `uv run pytest -m performance --no-cov` and confirm the SC-002 check passes.
- [ ] T039 Walk through every section of `specs/001-taskflow-cli-tasks/quickstart.md` by hand, in bash or Git Bash and again in PowerShell, using `--data-file ./demo-tasks.json`. Confirm every expected output and exit code, that the whole demo in section 2 takes less than 3 minutes (SC-007), and that the home-folder privacy check in section 5 prints nothing. Carry out the manual first-time-user check in section 7 (SC-001: the basic workflow completed in under 5 minutes using only the built-in help) and record the time and any confusing help text. Fix confusing help or messages in `cli.py`. Fix any differences in the code, or in the contract if the contract is wrong.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies.
- **Foundational (Phase 2)**: Depends on Setup and BLOCKS all user stories.
- **User Stories (Phases 3–6)**: Depend on Foundational only. They are independent of each other functionally. However, they all edit `service.py`, `cli.py` and `tests/unit/test_service.py`, so they are best done one after another in priority order, P1 → P2 → P3 → P4.
- **Polish (Phase 7)**: Depends on all user stories. T035 needs every subcommand to exist so that `help` can list them.

### User Story Dependencies

- **US1 (P1)**: Only depends on Phase 2.
- **US2 (P2)**: Only depends on Phase 2. Its acceptance tests create tasks through `add`, so in practice they run after US1. A test could instead seed tasks through `JsonFileRepository`.
- **US3 (P3)**: Only depends on Phase 2. Its acceptance tests use `add` and `view`, so they also run after US1 in practice.
- **US4 (P4)**: Only depends on Phase 2. Its acceptance tests use `add`, `list` and `view`, so they also run after US1 in practice.

### Within Each Phase

- Tests are written first and must be seen to FAIL (red), then implemented (green), then refactored.
- Order of work: `errors.py` → `models.py` → `storage.py` / `service.py` → `cli.py`.
- Commit after each green test-and-implementation pair, using Conventional Commits (`test:`, `feat:`, `chore:`, `docs:`).

### Task-Level Dependencies

| Task | Depends on |
|------|-----------|
| T003 | T001, T002 |
| T004, T005 | T001 |
| T006–T010 | T003 |
| T011 | T003 |
| T012 | T007, T011 |
| T013 | T012 |
| T014 | T008, T009, T012 |
| T015 | T010, T013, T014 |
| T018 | T016, T015 |
| T019 | T017, T018 |
| T023 | T020 |
| T024 | T021, T023 |
| T025 | T022, T024 |
| T028 | T026 |
| T029 | T027, T028 |
| T032 | T030 |
| T033 | T031, T032 |
| T035 | T034, T019, T025, T029, T033 |
| T037–T039 | T035, T036 |

### Parallel Opportunities

- **Phase 1**: T004 and T005 can run alongside each other after T001.
- **Phase 2**: The test files T006–T010 are all different files and can be written in parallel. T011 can be written in parallel with them.
- **Each story**: Its test tasks (T016/T017, T020/T021/T022, T026/T027, T030/T031) are in different files and can be written in parallel.
- **Phase 7**: T034 and T036 can run in parallel.
- Implementation tasks within a story are sequential because they share files.

---

## Parallel Example: Phase 2 (Foundational tests)

```bash
Task: "Create tests/conftest.py fixtures (FixedClock, InMemoryRepository, data_file, run_cli)"
Task: "Create tests/unit/test_models.py validator and TaskCollection tests"
Task: "Create tests/integration/test_storage.py round-trip and corrupt-file tests"
Task: "Create tests/integration/test_storage_atomicity.py failed-replace tests"
Task: "Create tests/acceptance/test_cli_general.py skeleton tests"
Task: "Create src/taskflow/errors.py exception hierarchy"
```

## Parallel Example: User Story 1

```bash
Task: "Create tests/unit/test_service.py create/list/get tests"
Task: "Create tests/acceptance/test_us1_capture_review.py scenarios 1-7"
```

## Parallel Example: User Story 2

```bash
Task: "Add TaskStatus.parse and transition-table tests to tests/unit/test_models.py"
Task: "Add change_status tests to tests/unit/test_service.py"
Task: "Create tests/acceptance/test_us2_status.py scenarios 1-5"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Phase 1: Setup (T001–T005)
2. Phase 2: Foundational (T006–T015)
3. Phase 3: User Story 1 (T016–T019)
4. **STOP and VALIDATE**: run `uv run pytest` and quickstart.md section 2 up to `view`.
5. Demo the MVP: `add`, `list` and `view` with persistence.

### Incremental Delivery

1. Setup + Foundational gives a working CLI skeleton and storage.
2. Add US1 and demo it (MVP).
3. Add US2 (status changes) and demo it.
4. Add US3 (editing) and demo it.
5. Add US4 (deletion) and demo it.
6. Polish: help, version, README and the final gates, then run the full quickstart validation.

Each increment keeps every earlier test green. The full suite must pass at every checkpoint (constitution Principle II).

---

## Notes

- Tests MUST fail before their implementation is written. Record the red run, for example in the commit message or PR description.
- Data-model.md is the canonical source for field rules. Tasks cite `Entity.field` instead of restating the rules.
- No new runtime dependencies (constitution Principle III). If one seems necessary, stop and update plan.md first.
- `--version` is deliberately not offered, because it is not in the agreed spec. `--help` and `help [COMMAND]` are the only help options.
- Do all work on the `001-taskflow-cli-tasks` branch, and merge through a reviewed pull request with the SC-002 and quickstart results in the description (plan.md, Development Workflow).
