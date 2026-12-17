<!--
Sync Impact Report
==================
Version change: 1.0.0 → 1.1.0
Bump rationale: MINOR. The language constraint was changed and a dependency compatibility
verification rule was added (materially expanded guidance). No principle or governance rule
was removed or redefined.
Modified principles:
  - I. Code Quality & Pythonic Standards: now refers to the declared target Python version
    instead of a "minimum" version; intent unchanged.
  - III. Simplicity & Clear Boundaries: boundary examples made technology-neutral (no
    interface or framework implied); intent unchanged.
  - IV. Data Integrity & Task State Correctness: input examples made technology-neutral;
    intent unchanged.
  - V. Observability & Explicit Errors: scope wording made technology-neutral; intent
    unchanged.
  - II. Test-First Development: unchanged.
Modified sections:
  - Technology & Quality Constraints: Python 3.11+ replaced by Python 3.14.x target with
    dependency compatibility verification; Ruff named as formatter and linter; static type
    checking retained without selecting a specific checker; pytest and the 80% domain-logic
    coverage floor retained.
Added sections: none
Removed sections: none
Removed content: obsolete first-draft review notes (inferred-principle and assumed Python
version follow-ups), now resolved.
Governance and Spec Kit workflow: unchanged.
Deferred items: none.
-->

# TaskFlow Constitution

## Core Principles

### I. Code Quality & Pythonic Standards

- All code MUST run on the target Python version declared in Technology & Quality
  Constraints and MUST pass formatting, linting, and static type checking with zero
  errors before merge.
- Public functions, methods, and classes MUST carry type hints and a docstring stating
  purpose, parameters, return value, and raised exceptions.
- Code MUST follow PEP 8 naming conventions; deviations require an inline justification.

**Rationale**: Uniform, typed, linted code keeps TaskFlow readable and lets tooling catch
defects before tests or users do.

### II. Test-First Development (NON-NEGOTIABLE)

- Tests MUST be written before the implementation they cover and MUST be observed to fail
  first (Red → Green → Refactor).
- Every user story in a spec MUST map to at least one automated acceptance test.
- Every bug fix MUST include a regression test that fails without the fix.
- The test suite MUST pass in full on every merge to the main branch; skipped tests require
  a linked issue and an expiry note.

**Rationale**: Task-management logic (scheduling, status transitions, dependencies) is
easy to break subtly; tests written first define correct behavior before code exists.

### III. Simplicity & Clear Boundaries

- Start with the simplest design that satisfies the current spec (YAGNI); speculative
  abstractions, plugin systems, or configuration options MUST NOT be added without a
  spec requirement.
- Domain logic (tasks, workflows, state) MUST be kept separate from interface and
  infrastructure code (user interaction, persistence, external services) so it can be
  tested without them.
- New third-party dependencies MUST be justified in the plan and preferred only when they
  replace non-trivial code.
- Any violation of this principle MUST be recorded in the plan's Complexity Tracking table.

**Rationale**: Small, well-bounded modules are cheaper to change, test, and reason about.

### IV. Data Integrity & Task State Correctness

- Task state transitions MUST be explicitly defined (allowed states and transitions) and
  invalid transitions MUST be rejected with a clear error, never silently ignored.
- All external input (user input, files, data from external systems) MUST be validated at
  the boundary before reaching domain logic.
- Persistence operations that change more than one record MUST be atomic; partial writes
  MUST NOT leave tasks in an inconsistent state.
- Schema or storage-format changes MUST ship with a migration path for existing data.

**Rationale**: A task tracker that loses or corrupts tasks loses user trust; correctness of
stored state outranks feature velocity.

### V. Observability & Explicit Errors

- Application code MUST use the standard `logging` module (or a structured wrapper around
  it) for diagnostic output, never bare `print`.
- Errors MUST be raised as specific, project-defined exception types; bare `except:` and
  silently swallowed exceptions are prohibited.
- User-facing error messages MUST state what failed and, where possible, how to fix it.
- Logs MUST NOT contain secrets or personal data.

**Rationale**: Clear errors and structured logs make failures diagnosable without a debugger.

## Technology & Quality Constraints

- **Language**: The target development version is Python 3.14.x, declared in
  `pyproject.toml` (`requires-python`) and used in CI.
- **Dependency compatibility**: Every dependency MUST be verified to install and pass the
  test suite on Python 3.14.x before it is adopted. If a required dependency cannot support
  3.14.x, the plan MUST record the incompatibility, and changing the target version
  requires an amendment to this constitution.
- **Packaging**: Dependencies MUST be declared in `pyproject.toml` with a committed lock or
  pinned constraints file for reproducible installs.
- **Tooling**: Ruff MUST be used for formatting and linting, and a static type checker MUST
  be configured in `pyproject.toml`; both MUST run in CI.
- **Testing**: `pytest` is the test runner; line coverage for domain logic MUST NOT fall
  below 80%.
- **Security**: Secrets MUST come from environment variables or a secrets store, never from
  committed files.

## Development Workflow & Quality Gates

- Every feature MUST follow the Spec Kit flow: specify → (clarify) → plan → tasks →
  implement, with the plan's Constitution Check passing before implementation starts.
- Every change MUST land through a reviewed pull request; the reviewer MUST confirm
  compliance with this constitution.
- Merge gates (all MUST pass): formatting, linting, type checking, full test suite, and
  coverage threshold.
- Commits SHOULD be small and scoped to one concern, with messages following Conventional
  Commits (`feat:`, `fix:`, `docs:`, etc.).

## Governance

- This constitution supersedes all other project practices and guidelines. Where a
  conflict exists, the constitution wins until it is amended.
- **Amendments**: Proposed via `/speckit-constitution` or a pull request that edits this
  file, including a Sync Impact Report, rationale, and any migration steps for existing
  code or artifacts. Amendments take effect on merge.
- **Versioning**: The constitution follows semantic versioning:
  MAJOR for removing or redefining a principle or governance rule; MINOR for adding a
  principle or section or materially expanding guidance; PATCH for clarifications and
  wording fixes.
- **Compliance review**: Every plan MUST include a Constitution Check; every pull request
  review MUST verify compliance. Unjustified complexity or principle violations block merge.
- Runtime development guidance for agents lives in `CLAUDE.md` once created; it MUST NOT
  contradict this constitution.

**Version**: 1.1.0 | **Ratified**: 2026-12-17 | **Last Amended**: 2026-12-17
