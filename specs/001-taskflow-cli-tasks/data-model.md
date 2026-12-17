# Data Model: TaskFlow Command-Line Task Management

**Feature**: [spec.md](./spec.md) | **Plan**: [plan.md](./plan.md) | **Date**: 2026-12-17

Domain types live in `src/taskflow/models.py` and have no I/O. How they are stored on disk is defined in [contracts/data-file.schema.json](./contracts/data-file.schema.json).

## TaskStatus (enumeration)

| Member | Stored value | Display name |
|--------|--------------|--------------|
| `PENDING` | `pending` | Pending |
| `IN_PROGRESS` | `in_progress` | In Progress |
| `COMPLETED` | `completed` | Completed |

**Parsing user input** (FR-013, research R9): the input is trimmed, lower-cased, and spaces and hyphens become `_`. It is then compared with the stored values. Anything else raises `ValidationError` with "Unknown status <quoted input>. Valid statuses: Pending, In Progress, Completed.", where the input is quoted using the rule in [Quoting user input in messages](#quoting-user-input-in-messages).

### State transitions (FR-011, FR-012)

```text
          ┌──────────────┐
          │   Pending    │◄─────────┐
          └──┬───────▲───┘          │
             │       │              │
             ▼       │              │
          ┌──────────┴───┐          │
          │ In Progress  │          │
          └──┬───────▲───┘          │
             │       │              │
             ▼       │              │
          ┌──────────┴───┐          │
          │  Completed   ├──────────┘
          └──────────────┘
   (and Pending → Completed directly)
```

The transition table is written out explicitly in code (constitution Principle IV), not implied by "anything except itself":

| From \ To | Pending | In Progress | Completed |
|-----------|---------|-------------|-----------|
| Pending | ✗ same | ✓ | ✓ |
| In Progress | ✓ | ✗ same | ✓ |
| Completed | ✓ | ✓ | ✗ same |

A ✗ raises `InvalidStatusTransitionError` ("Task 3 is already In Progress"), and the task is not modified.

## Task (entity)

| Field | Type | Rules | Source |
|-------|------|-------|--------|
| `id` | `int` | ≥ 1; unique in the collection; given by the collection, never by the user; never reused | FR-002, FR-016 |
| `title` | `str` | Trimmed; 1–200 characters; no `\n` or `\r` | FR-014 |
| `description` | `str \| None` | Trimmed; ≤ 2,000 characters; line breaks allowed; empty after trimming → `None` | FR-015, FR-007 |
| `status` | `TaskStatus` | One of the three members; new tasks are `PENDING` | FR-003, FR-010 |
| `created_at` | `datetime` (tz-aware) | Set once at creation; never changes | FR-003, FR-009 |
| `updated_at` | `datetime` (tz-aware) | Equals `created_at` at creation; set to "now" on every successful edit or status change; never earlier than `created_at` | FR-003, FR-009 |

**Validation functions** (pure, in `models.py`, raising `ValidationError` with a message that says how to fix the input):

- `validate_title(raw: str) -> str`: "Title is required.", "Title must be at most 200 characters (got 213).", "Title must be a single line."
- `validate_description(raw: str | None) -> str | None`: "Description must be at most 2000 characters (got 2051)."
- `parse_task_id(raw: str) -> int`: "Task ID must be a positive whole number (got <quoted input>).", for example "(got 'abc')". The input is quoted using the rule below. This runs before any lookup (FR-016). A task ID is accepted only if the whole string matches the ASCII pattern `[1-9][0-9]*`, checked with `re.fullmatch` before any conversion. `int()` is called only on a string that has already matched. So these are all rejected with the same message: an empty string; surrounding or inner whitespace (`" 1"`, `"1 "`, `"1\n"`); leading zeros (`"0"`, `"01"`); signs (`"+1"`, `"-3"`); underscores (`"1_000"`); decimals (`"1.5"`); letters (`"abc"`); and non-ASCII digits (`"١"`, `"１"`). A matching string too long for `int()` to convert (Python's limit is 4,300 digits) is also reported as this `ValidationError`, never as an unexpected error, and its message is shortened like any other long input.
- `TaskStatus.parse(raw: str) -> TaskStatus`: see above.

Lengths count Unicode characters (code points), so emoji and non-English text are counted fairly and stored as entered.

### Quoting user input in messages

Two messages repeat what the user typed: the invalid task ID message and the unknown status message. Both quote the input with one rule, `quote_input(raw: str) -> str` in `models.py`:

- **Up to 20 characters** (Unicode code points): the input as Python's `repr()` shows it, for example `'abc'`, `' 1'` or `'1\n'`. These messages are exactly as before: "Task ID must be a positive whole number (got 'abc')." and "Unknown status 'done'. Valid statuses: Pending, In Progress, Completed."
- **More than 20 characters**: the first 20 characters with `…` added, shown by `repr()` (that is, `repr(raw[:20] + "…")`, so the `…` is inside the quotes), then a comma and the total length in characters. For example, a 5,000-digit ID gives "Task ID must be a positive whole number (got '99999999999999999999…', 5000 characters).", and a 25-character status gives "Unknown status 'aaaaaaaaaaaaaaaaaaaa…', 25 characters. Valid statuses: Pending, In Progress, Completed."

So a message never contains more than 20 characters of the user's input. Messages that report a length instead of repeating the input, such as the title and description length errors, are unchanged.

## TaskCollection (aggregate)

| Field | Type | Rules |
|-------|------|-------|
| `tasks` | `dict[int, Task]` | Keys match `task.id`. The order tasks were stored or loaded in has no meaning: the loader accepts valid task records in any order, and anything that presents or returns more than one task sorts by ID |
| `next_id` | `int` | ≥ 1; always greater than every ID ever handed out; only ever goes up |

**Operations** (used by `TaskService`, which is the only thing that changes a collection):

- `add(title, description, now) -> Task`: gives the task `next_id`, then adds one to `next_id`.
- `get(task_id) -> Task`: raises `TaskNotFoundError` ("No task with ID 99."). The error carries the `task_id` attribute. The CLI adds the hint " Run 'taskflow list' to see task IDs." (contracts/cli.md).
- `remove(task_id) -> Task`: removes the task and leaves `next_id` unchanged (FR-002, Story 4 scenario 2).
- `sorted_tasks() -> list[Task]`: returns tasks sorted by ascending ID (FR-004). It sorts every time, without relying on the order the tasks were added or loaded. The storage layer also writes tasks in this order.

**Invariants** (checked by the storage loader, research R4): IDs are unique, every `id < next_id`, and every task's `updated_at` is not earlier than its `created_at`. A file that breaks any of them is rejected with `DataFileError` and left unchanged.

## TaskService (business logic, no I/O)

Built from a `TaskRepository` and a clock. There are two kinds of method:

- **Changing methods** (`create_task`, `update_task`, `change_status`, `delete_task`) load, validate, change, save, and return the result the CLI needs to build its message. If validation fails, they raise before `save` is called, so rejected operations never write anything (FR-018).
- **Read-only methods** (`list_tasks`, `get_task`) only load and return. They never call `save`, even when they succeed.

| Method | Returns | Raises |
|--------|---------|--------|
| `create_task(title, description=None)` | `Task` | `ValidationError` |
| `list_tasks()` | `list[Task]` | none |
| `get_task(task_id)` | `Task` | `TaskNotFoundError` |
| `update_task(task_id, *, title=UNSET, description=UNSET)` | `(before: Task, after: Task)` | `ValidationError` (nothing given, bad field), `TaskNotFoundError` |
| `change_status(task_id, new_status)` | `(old: TaskStatus, task: Task)` | `InvalidStatusTransitionError`, `TaskNotFoundError` |
| `delete_task(task_id)` | `Task` (the removed task) | `TaskNotFoundError` |

`UNSET` is a sentinel that tells "not given" apart from `None`. Passing `description=None` clears the description (FR-007). Leaving out both `title` and `description` is a `ValidationError` with the message "Nothing to update: give a new title or description." (FR-017).

**Layer boundary (Principle III)**: Service and model messages describe the domain only. They never name command-line options such as `--title`, `--description` or `--clear-description`, or commands such as `taskflow list`. Any guidance that mentions command-line options or commands belongs in `cli.py`. For example, the CLI adds the `taskflow list` hint to `TaskNotFoundError`, and it checks for an `update` with no options before calling the service and prints its own message (contracts/cli.md, `update`). The service check remains as a safeguard for any other caller.

`DataFileError` can come out of any method through the repository.

## TaskRepository (port)

```text
Protocol TaskRepository:
    load()  -> TaskCollection   # missing file → empty collection (next_id = 1)
    save(c: TaskCollection) -> None   # atomic replace; creates parent folder
```

Implementations: `JsonFileRepository(path: Path)` in `storage.py`, and an in-memory fake in `tests/`.

## Error types (`errors.py`)

```text
TaskFlowError
├── ValidationError                 # bad user input; exit 1
├── TaskNotFoundError               # unknown ID; exit 1
├── InvalidStatusTransitionError    # same-status change; exit 1
└── DataFileError                   # unreadable/invalid/unwritable/newer-format file; exit 3
```

Each error carries a message written for the user. `DataFileError` also carries the file path it refers to.
