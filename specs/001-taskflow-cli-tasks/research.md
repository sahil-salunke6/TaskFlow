# Phase 0 Research: TaskFlow Command-Line Task Management

**Feature**: [spec.md](./spec.md) | **Plan**: [plan.md](./plan.md) | **Date**: 2026-12-17

The Technical Context had no open clarification items after `/speckit-clarify`. The research below records each technology choice and checks it against the constitution's rule that dependencies must be verified on Python 3.14.x.

## R1. Dependency compatibility on Python 3.14.x (verified)

**Decision**: There are no runtime dependencies; the standard library only. The development tools are pinned through `uv.lock`:

| Tool | Version verified | Role |
|------|------------------|------|
| CPython | 3.14.6 (64-bit, Windows) | Target interpreter |
| pytest | 9.2.0 | Test runner |
| pytest-cov / coverage | 7.1.0 / 7.18.0 | Coverage measurement and the 80% gate |
| ruff | 0.17.7 | Formatter and linter |
| mypy | 2.5.0 | Static type checker (`--strict`) |
| uv / uv_build | 0.13.17 | Environment, lock file, build backend |

**How it was verified (2026-12-17)**: A throwaway virtual environment on Python 3.14.6. All tools were installed, a sample package and test were created, and then `pytest --cov`, `ruff check`, `ruff format --check`, `mypy --strict` and `uv build` (sdist and wheel) were run. Every step passed with no errors.

**Rationale**: The constitution requires every dependency to be verified on 3.14.x before adoption. Keeping the runtime on the standard library alone means there is nothing to verify for users. Only development tools need checking.

**Alternatives considered**: pyright (a capable type checker, but it needs a Node runtime, so mypy keeps the toolchain all-Python); setuptools or hatchling as build backend (both fine, but `uv_build` comes with the uv tooling already used for locking, so it adds nothing extra).

## R2. Command-line parsing

**Decision**: `argparse` from the standard library, with one subparser per command (`add`, `list`, `view`, `update`, `status`, `delete`, `help`) and global options `--data-file` and `--verbose`. The `help` subparser does not have its own text: it prints the help argparse already generates for the main parser or for the named subparser. The parser is created with `prog="taskflow"`, so usage lines read `taskflow` however the program is started, including `python -m taskflow`. Usage errors keep argparse's own output format (contracts/cli.md, Usage errors). This was checked on Python 3.14.6: a `usage:` line, then `taskflow: error: <message>` on stderr, exit code 2. Python 3.14's argparse adds colour only when stderr is a terminal and `NO_COLOR` is not set, so captured output in tests is plain text.

**Rationale**: The spec asks for the standard library where practical, and FR-030 asks for one operation per run, with `help` listed as one of the commands. argparse generates `--help` text (FR-029), which the `help` command reuses, returns exit code 2 for usage errors, and supports mutually exclusive options (`--description` and `--clear-description`).

**Alternatives considered**: Click and Typer (nicer ergonomics, but they add a third-party runtime dependency, which Principle III discourages without a need); hand-written `sys.argv` parsing (more code to write and test).

## R3. Atomic JSON persistence

**Decision**: Every save writes the whole collection to a temporary file in the same folder as the data file (`tempfile.NamedTemporaryFile(delete=False, dir=…)`), flushes and `os.fsync`s it, then swaps it into place with `os.replace`. If anything fails, the temporary file is removed and the original file is left untouched.

**Rationale**: `os.replace` is an atomic rename on POSIX and on Windows (NTFS) when both paths are on the same volume. Putting the temporary file in the same folder guarantees that. This meets FR-021 and SC-005, and the constitution's atomicity rule.

**Alternatives considered**: Writing directly with `open(path, "w")`, which can leave a truncated file if interrupted. Keeping a `.bak` copy: extra files and recovery logic with no spec requirement. `sqlite3`: excluded, since the spec requires a JSON file.

## R4. Storage format versioning and corrupt-file handling

**Decision**: A top-level object `{"schema_version": 1, "next_id": N, "tasks": [...]}`. The loader validates the version, field types, status values, ID uniqueness, and that `next_id` is greater than every task ID. Any failure, including invalid JSON, raises `DataFileError` naming the file, and nothing is written. A `schema_version` newer than the app supports is rejected with a message to upgrade TaskFlow. Migrations live in a `{from_version: function}` table in the storage module. It is empty for v1, but it gives later format changes a place to go (constitution Principle IV).

**Rationale**: This covers FR-022 and FR-023. Storing `next_id` separately is what makes FR-002 (IDs never reused) work even after the highest-numbered task is deleted.

**Alternatives considered**: Computing the next ID as `max(id) + 1`, which reuses the ID of a deleted top task and breaks FR-002. JSON Schema validation libraries: a third-party dependency for a handful of checks.

## R5. Time handling

**Decision**: Timestamps are timezone-aware local times (`datetime.now().astimezone()`), stored as ISO 8601 strings with offset (`datetime.isoformat()`) and shown as `YYYY-MM-DD HH:MM` plus the zone offset. The service takes an injectable clock (a `Callable[[], datetime]`) so tests are deterministic.

**Rationale**: This matches the spec's time-zone assumption, reads back with `datetime.fromisoformat`, and lets tests check that `updated_at` changes while `created_at` does not (FR-009).

## R6. Logging and output streams

**Decision**: Modules use `logging.getLogger(__name__)` under the `taskflow` hierarchy. The `taskflow` logger always gets a `NullHandler` and `propagate=False`, so nothing is printed by default. This also stops Python's built-in "last resort" handler from printing warnings. `--verbose` adds a `StreamHandler(sys.stderr)` at DEBUG level. Log records carry task IDs only, never titles or descriptions (FR-031).

**Home folder never appears in logs** (constitution Principle V: no personal data in logs; FR-031). The full home-folder path usually contains the user's account name. Two rules prevent it from appearing:

1. Code that logs a file location logs it through `display_path(path)` in `storage.py`. For a path inside `Path.home()` it returns `~/` plus the path relative to home, written with forward slashes (for example `~/.taskflow/tasks.json`). For any other path it returns the file name only (for example `tasks.json`).
2. The `--verbose` stderr handler uses a `HomeRedactingFormatter` in `cli.py`, which replaces every occurrence of the home folder (both `str(Path.home())` and `Path.home().as_posix()`) with `~` in the fully formatted record. This is a safety net for text that rule 1 cannot control, such as exception messages and the file paths inside tracebacks logged by `logger.exception`.

User-facing error messages (contracts/cli.md, Data file errors) still show the full path of the data file, because the user needs it to find and fix the file. Those are the program's output to the user, not diagnostic logs.

User-facing results are not diagnostics. Success messages go to stdout and error messages go to stderr, written by the CLI layer with `print(..., file=…)`. That is the program's actual output, so the constitution's "no bare `print`" rule, which is about diagnostic output, is still met. This exception is confined to `cli.py`.

**Alternatives considered**: Routing user messages through logging too, which mixes output with diagnostics and makes tests and scripting harder.

## R7. Error taxonomy and exit codes

**Decision**: A project-specific exception hierarchy rooted at `TaskFlowError`. The CLI is the only place that catches errors, and it maps them to exit codes:

| Exit code | Meaning | Exceptions |
|-----------|---------|------------|
| 0 | Success | none |
| 1 | Rejected operation (bad input, unknown task, invalid status change) | `ValidationError`, `TaskNotFoundError`, `InvalidStatusTransitionError` |
| 2 | Command-line usage error (unknown command, missing argument) | raised by argparse |
| 3 | Data file problem (unreadable, invalid, unwritable, newer format) | `DataFileError` |

Unexpected exceptions are logged with a traceback (visible only with `--verbose`), and the user sees the generic message from contracts/cli.md with exit code 1. They never see a stack trace (FR-028).

**Rationale**: This meets FR-026, FR-027 and FR-028 and constitution Principle V. A separate exit code for storage problems lets scripts tell "fix your input" apart from "fix your data file".

## R8. Layering

**Decision**: Four modules with one-way dependencies, `cli → service → models` and `cli → storage → models`, with `errors` shared by all. The service depends on a small `TaskRepository` `Protocol` (`load() -> TaskCollection`, `save(TaskCollection) -> None`), which is implemented by `JsonFileRepository`. Unit tests use an in-memory fake.

**Rationale**: The spec and Principle III ask for task models, business logic, storage and CLI to be kept separate, and for domain logic to be testable without I/O. A single `Protocol` with one real implementation is the smallest seam that delivers this. It is not a speculative abstraction.

**Alternatives considered**: The service reading and writing JSON directly, which mixes layers and makes tests need the filesystem. A generic repository or unit-of-work framework: beyond what the spec needs.

## R9. Status input parsing

**Decision**: Status arguments are matched case-insensitively after normalising spaces, hyphens and underscores, so `pending`, `In Progress`, `in-progress`, `IN_PROGRESS` and `completed` are all accepted (FR-013). The canonical stored values are `pending`, `in_progress` and `completed`. The display names are `Pending`, `In Progress` and `Completed`.

**Rationale**: `in progress` contains a space, which is awkward to type in a shell. Accepting the hyphen and underscore forms makes the demo and scripts easier without making the rules unclear.

## R10. Coverage gates and the performance check

**Decision (domain coverage, constitution Technology & Quality Constraints)**: There are two coverage gates, and both MUST pass.

1. The whole-package gate: `[tool.coverage.report] fail_under = 80`, applied automatically by `uv run pytest` through pytest-cov.
2. The domain gate: right after the test run, `uv run coverage report --include="*/taskflow/models.py,*/taskflow/service.py" --fail-under=80` reads the same `.coverage` data and fails (exit code 2) if the domain modules together fall below 80%.

coverage.py cannot hold two report settings in one configuration file, so the domain gate is a documented command. It is recorded in a comment in `pyproject.toml`, run as its own CI step, and listed in quickstart.md. Verified on Python 3.14.6 with coverage 7.18: a module at 50% coverage makes the command exit 2 with "Coverage failure".

**Decision (performance, SC-002)**: The timing check lives in `tests/performance/test_performance.py`, marked `@pytest.mark.performance`. The marker is registered in `[tool.pytest.ini_options] markers`, and `addopts` includes `-m "not performance"`, so the default test run never includes timing checks. CI runs it in its own `performance` job with `uv run pytest -m performance --no-cov`, on every push and pull request. That job is a required merge gate, just like the `test` job. The later `-m` overrides the one in `addopts`, and `--no-cov` stops the coverage gate from failing a partial run. Both behaviours were verified on pytest 9.2. The threshold comes from SC-002: with 1,000 tasks seeded, each command run as `python -m taskflow` in a subprocess must have a median wall-clock time under 1.0 s over 3 runs.

**Why a separate CI job** (the constitution requires the full suite to pass on every merge):
- The performance tests are part of the suite and must pass before merge, so they cannot be left out of CI.
- Timing depends on the machine. Keeping it in its own job means the functional and coverage results in the `test` job never depend on runner speed.
- A slow runner shows up as a failed `performance` job, which can be read, and re-run, on its own, separately from a real functional failure.
- The job runs without coverage instrumentation, so the timings are not slowed by tracing, and the coverage gates are not affected by a partial run.

SC-002 is defined as a measurement on the developer's machine. That measurement is still taken and recorded in the PR (T038). The CI job enforces the same 1.0 s threshold on every change. If the CI job fails only because the runner is slow, the fix is to make the code faster or to investigate the runner, never to raise the threshold or drop the job.

**Alternatives considered**: A `pytest-benchmark` or `pytest-timeout` dependency (third-party, which Principle III discourages); timing assertions in the default suite (they would make functional results depend on runner speed); leaving the check out of CI and running it only by hand (rejected because the constitution requires the full suite to pass on every merge).
