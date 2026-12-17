# Implementation Plan: TaskFlow Command-Line Task Management

**Branch**: `001-taskflow-cli-tasks` | **Date**: 2026-12-17 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/001-taskflow-cli-tasks/spec.md`

## Summary

TaskFlow is a single-user command-line task manager. Each run performs one command (`add`, `list`, `view`, `update`, `status`, `delete`, or `help`) and exits with a meaningful exit code. Tasks have a title, an optional description, one of three statuses with an explicit transition table, and creation and update timestamps. They are stored in a versioned JSON file at `~/.taskflow/tasks.json`, or at another path given with `--data-file`, and every save is atomic.

The design is four standard-library-only layers: **models** (pure domain plus validation), **service** (business operations over a repository port), **storage** (atomic JSON repository) and **cli** (argparse, output formatting, exit codes, logging setup). It is built test-first with pytest, and Ruff and mypy are the quality gates. The whole toolchain has been checked on Python 3.14.6 ([research.md](./research.md) R1).

## Technical Context

**Language/Version**: Python 3.14.x (verified on CPython 3.14.6). `requires-python = ">=3.14,<3.15"`

**Primary Dependencies**: Runtime is the standard library only (`argparse`, `json`, `pathlib`, `dataclasses`, `enum`, `datetime`, `logging`, `tempfile`, `os`). Development tools, declared in the `dev` dependency group of `pyproject.toml` so that `uv sync` installs them: pytest 9.2, pytest-cov 7.1, ruff 0.17, mypy 2.5. Build backend: uv_build 0.13 (all verified on 3.14.6, research R1).

**Storage**: A single UTF-8 JSON file, `~/.taskflow/tasks.json` by default, or the path given with `--data-file`. It carries a version number (`schema_version: 1`) and is written atomically with a temp file, fsync and `os.replace` (research R3 and R4, [contracts/data-file.schema.json](./contracts/data-file.schema.json)).

**Testing**: pytest with pytest-cov. The layers are unit (models, service with an in-memory repository), integration (JSON repository on `tmp_path`, including corrupt-file and atomicity cases) and acceptance (one test module per user story, driving `cli.main(argv)` in-process, plus a smoke test that runs `python -m taskflow` as a subprocess). `[tool.pytest.ini_options]` sets:
- `testpaths = ["tests"]`;
- `markers = ["performance: SC-002 timing checks, run separately"]`;
- `addopts = '-m "not performance" --cov=taskflow --cov-report=term-missing'`.

So a plain `uv run pytest` measures coverage and skips timing checks. Coverage has two gates (research R10):
- the whole package, through `[tool.coverage.report] fail_under = 80`;
- the domain modules, through `uv run coverage report --include="*/taskflow/models.py,*/taskflow/service.py" --fail-under=80`, which is recorded in a `pyproject.toml` comment and run as its own CI step.

The SC-002 performance check (`tests/performance/`) runs separately with `uv run pytest -m performance --no-cov`.

**CI jobs**: `.github/workflows/ci.yml` runs on every push and every pull request, with two independent jobs. Both are required merge gates for `main`:
- `test`: format check, lint, type check, `uv run pytest` (every test except the performance tests, with the package coverage gate), then the domain coverage gate.
- `performance`: `uv run pytest -m performance --no-cov`, the SC-002 timing tests.

*Why a separate job* (research R10): The constitution requires the full suite, performance tests included, to pass on every merge. But timing depends on the machine. Keeping the timing tests in their own job means functional and coverage results never depend on runner speed, a slow runner shows up as a clearly labelled failure that can be re-run on its own, and the timings are taken without coverage tracing. Leaving out the performance tests is the only difference between the default local run and the `test` job. Neither job is optional. `[tool.mypy]` sets `strict = true` and `files = ["src", "tests"]`, so a plain `uv run mypy` checks everything.

**Target Platform**: Any OS with CPython 3.14: Windows, macOS and Linux. Development and verification happen on Windows 11. Paths use `pathlib` and `Path.home()`.

**Project Type**: Single-project command-line application (installable package with a `taskflow` console script and `python -m taskflow`).

**Performance Goals**: Each command finishes in under 1 s with 1,000 tasks (SC-002). Loading and saving the whole file is O(n), and 1,000 tasks is roughly 300 KB, well within that.

**Constraints**: No runtime third-party dependencies. One operation per run, never interactive (FR-030). No stack traces unless `--verbose` (FR-028). Logs identify tasks by ID only and never show the full home-folder path (FR-031, constitution V, research R6). Rejected operations never write (FR-018).

**Scale/Scope**: One user, one machine, one command at a time. Six task commands plus `help`, about 600 lines of application code, and up to about 1,000 tasks.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

Checked against `.specify/memory/constitution.md` v1.1.0.

| # | Principle / Constraint | How this plan complies | Pre-research | Post-design |
|---|------------------------|------------------------|:---:|:---:|
| I | Code Quality: target version; format, lint, type check with zero errors; type hints and docstrings; PEP 8 | Python 3.14 declared in `pyproject.toml`; `ruff format`, `ruff check` (rule sets E, F, W, I, N, UP, B, SIM, D with the Google docstring convention, ANN) and `mypy --strict` are configured in `pyproject.toml` and run in CI | ✅ | ✅ |
| II | Test-First (NON-NEGOTIABLE): red-green-refactor; every story has an acceptance test; regression tests; full suite on merge | Tasks will be ordered tests before code per layer. `tests/acceptance/test_us1_*.py` to `test_us4_*.py` map one-to-one to the user stories. Every test, including the SC-002 performance tests, is written before the code it covers. CI runs the full suite in two required jobs, `test` and `performance` (see CI jobs above) | ✅ | ✅ |
| III | Simplicity & Boundaries: YAGNI; domain separate from I/O; justify dependencies; track violations | Four modules with one-way dependencies; the service depends on a one-method-pair `TaskRepository` Protocol (research R8). No runtime dependencies. Development tools are justified in R1. No plugin or configuration system. The only optional setting is `--data-file`, which FR-024 requires | ✅ | ✅ |
| IV | Data Integrity: explicit transitions; validate at the boundary; atomic multi-record writes; migration path | Explicit transition table ([data-model.md](./data-model.md)); validation in `models.py` called by the service before any change; whole-file atomic replace (R3); `schema_version` plus a migration table (R4) | ✅ | ✅ |
| V | Observability & Errors: `logging` not `print` for diagnostics; specific exception types; actionable messages; no personal data in logs | `taskflow` logger, silent by default, `--verbose` sends it to stderr (R6). `TaskFlowError` hierarchy (R7). Every message in [contracts/cli.md](./contracts/cli.md) says how to fix the problem. Logs use IDs only. `print` is used only in `cli.py`, for the program's actual output, not diagnostics (R6) | ✅ | ✅ |
| T1 | Python 3.14.x declared and used in CI | `requires-python = ">=3.14,<3.15"`; `.python-version` = `3.14`; GitHub Actions runs `setup-python` with `3.14` | ✅ | ✅ |
| T2 | Dependency compatibility verified on 3.14.x | Done on 2026-12-17 (R1). The lock file pins the verified versions | ✅ | ✅ |
| T3 | Packaging: `pyproject.toml` and a committed lock | `pyproject.toml` with `uv.lock` committed | ✅ | ✅ |
| T4 | Tooling: Ruff and a type checker configured and run in CI | `[tool.ruff]` and `[tool.mypy]` in `pyproject.toml`; `.github/workflows/ci.yml` | ✅ | ✅ |
| T5 | pytest; domain coverage ≥ 80% | Two gates, both at 80% and both run in CI: the whole package (`fail_under = 80`), and `models.py` + `service.py` alone through `coverage report --include=… --fail-under=80` (research R10). The domain gate enforces the constitution's domain-logic floor directly | ✅ | ✅ |
| T6 | Secrets from environment or a store | No secrets exist in this feature | ✅ (N/A) | ✅ (N/A) |
| W | Spec Kit flow; PR review; merge gates; Conventional Commits | specify → clarify → plan (this) → tasks → implement. All implementation happens on the `001-taskflow-cli-tasks` branch and reaches `main` only through a reviewed pull request (see Development Workflow). CI runs the gates on that PR | ✅ | ✅ |

**Result**: PASS, with no violations and nothing in Complexity Tracking.

## Project Structure

### Documentation (this feature)

```text
specs/001-taskflow-cli-tasks/
├── spec.md                      # Feature spec (clarified 2026-12-17)
├── plan.md                      # This file
├── research.md                  # Phase 0: decisions R1–R10, dependency verification
├── data-model.md                # Phase 1: TaskStatus, Task, TaskCollection, TaskService, errors
├── quickstart.md                # Phase 1: setup, quality gates, demo and validation walkthrough
├── contracts/
│   ├── cli.md                   # Phase 1: commands, output, exit codes, error messages
│   └── data-file.schema.json    # Phase 1: on-disk JSON format v1
├── checklists/
│   └── requirements.md          # Spec quality checklist
└── tasks.md                     # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
pyproject.toml                   # project metadata, console script, ruff/mypy/pytest/coverage config, perf marker
uv.lock                          # pinned, verified dependency versions
.python-version                  # 3.14
.github/workflows/ci.yml         # job `test`: format, lint, type-check, tests + package coverage, domain coverage gate; job `performance`: SC-002 timing tests
README.md                        # install + usage (points to quickstart)

src/taskflow/
├── __init__.py                  # package docstring
├── __main__.py                  # python -m taskflow → cli.main()
├── errors.py                    # TaskFlowError hierarchy (R7)
├── models.py                    # TaskStatus + transitions, Task, TaskCollection, validators (pure)
├── service.py                   # TaskRepository Protocol, TaskService (business operations)
├── storage.py                   # JsonFileRepository: load/validate/migrate, atomic save (R3, R4)
└── cli.py                       # argparse, formatting, exit-code mapping, logging setup, main()

tests/
├── conftest.py                  # fixed clock, in-memory repository, tmp data-file fixtures
├── unit/
│   ├── test_models.py           # validators, status parsing, transition table, collection IDs
│   └── test_service.py          # each service operation incl. no-save-on-rejection
├── integration/
│   ├── test_storage.py          # round-trip, missing file, corrupt/invalid file, newer version
│   └── test_storage_atomicity.py  # failed replace leaves old file intact, no temp files left
├── acceptance/
│   ├── test_cli_general.py      # usage errors, exit-code mapping, verbose/stderr privacy, unexpected errors, help, subprocess smoke
│   ├── test_us1_capture_review.py
│   ├── test_us2_status.py
│   ├── test_us3_edit.py
│   └── test_us4_delete.py
└── performance/
    └── test_performance.py      # SC-002 timing check; marker `performance`; left out of the default run, run by the `performance` CI job
```

**Structure Decision**: A single project using the `src/` layout, with one module per layer instead of one folder per layer, because each layer is a single small file. That is the simplest structure that still keeps models, business logic, storage and CLI apart (Principle III). Tests are split by level, so the domain unit tests run with no filesystem access.

## Development Workflow

These follow from the constitution's Development Workflow & Quality Gates. They are part of how the work is done, not application tasks.

- **Branch**: All implementation for this feature MUST be done on the feature branch `001-taskflow-cli-tasks`, created from the current main line, never directly on `main` or `master`. The Spec Kit documents in `specs/001-taskflow-cli-tasks/` are committed on the same branch.
- **Commits**: Small and focused on one change, using Conventional Commits (`test:`, `feat:`, `chore:`, `docs:`). Ideally each green test-and-implementation pair is its own commit, so the red-to-green order is visible.
- **Pull request**: The finished feature MUST reach `main` through a pull request from `001-taskflow-cli-tasks`. The PR must be reviewed by someone who confirms it follows the constitution, and every CI gate must pass: in the `test` job, format, lint, type check, the test suite, the package coverage gate and the domain coverage gate; and the whole `performance` job. The SC-002 measurement on the developer's machine (`uv run pytest -m performance --no-cov`) and the manual quickstart validation (T039) are recorded in the PR description.

## Complexity Tracking

No constitution violations, so nothing to justify.
