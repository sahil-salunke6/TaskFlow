# CLI Contract: `taskflow`

**Feature**: [../spec.md](../spec.md) | **Data model**: [../data-model.md](../data-model.md)

This is the public interface of TaskFlow. Acceptance tests in `tests/acceptance/` check behaviour against this document. Each run performs exactly one command and exits (FR-030).

## Invocation

```text
taskflow [--data-file PATH] [--verbose] <command> [arguments]
python -m taskflow [--data-file PATH] [--verbose] <command> [arguments]
```

| Global option | Meaning |
|---------------|---------|
| `--data-file PATH` | Use `PATH` instead of the default `~/.taskflow/tasks.json` for this run only (FR-024). |
| `-v`, `--verbose` | Print diagnostic logs to stderr for this run (FR-031). |
| `-h`, `--help` | Show help for TaskFlow or for one command (FR-029). |

## Output streams and exit codes

- Success messages go to **stdout**. Error messages for exit codes 1 and 3 go to **stderr**, prefixed with `Error: `. Usage errors (exit code 2) keep argparse's own format; see [Usage errors](#usage-errors-exit-2).
- Only add, update, status and delete print a confirmation message (FR-025). List and view print their results only.
- Diagnostic logs appear on stderr only with `--verbose`. They never contain task titles or descriptions, or the full path of the user's home folder: locations inside it are shown starting with `~` (FR-031).
- No stack traces are shown unless `--verbose` is used (FR-028).

| Code | Meaning |
|------|---------|
| 0 | Success |
| 1 | Operation rejected: invalid input, unknown task ID, invalid status change, or an unexpected internal error (message: `Error: Something went wrong inside TaskFlow. Run the command again with --verbose for details.`) |
| 2 | Usage error: unknown command, missing or extra arguments (argparse) |
| 3 | Data file error: cannot read, invalid content, cannot write, or written by a newer TaskFlow |

A non-zero exit code means no data has changed (FR-018).

## Commands

The examples show the expected output. Exact wording is fixed by the acceptance tests; `<…>` marks values that vary.

### `add TITLE [-d DESCRIPTION]`

Create a task with status Pending (FR-001, FR-003).

```text
$ taskflow add "Write report" -d "Q4 numbers"
Created task 1: Write report
```

Errors (exit 1): `Error: Title is required.` · `Error: Title must be at most 200 characters (got 213).` · `Error: Title must be a single line.` · `Error: Description must be at most 2000 characters (got 2051).`

### `list`

List all tasks in ascending ID order (FR-004).

```text
$ taskflow list
ID  STATUS       TITLE
1   Pending      Write report
4   In Progress  Review budget
```

With no tasks (still exit 0):

```text
No tasks yet. Create one with: taskflow add "My first task"
```

Column widths adjust to the content. Long titles are shown in full, never cut short.

### `view ID`

Show every field of one task (FR-005).

```text
$ taskflow view 1
Task 1
  Title:       Write report
  Status:      Pending
  Description: Q4 numbers
  Created:     2026-12-17 10:15 +05:30
  Updated:     2026-12-17 10:15 +05:30
```

If there is no description, it shows `Description: (none)`. A description with several lines is shown with each extra line indented to line up under the first.

### `update ID [--title TITLE] [--description TEXT | --clear-description]`

Change the title and/or description. Fields that are not given stay the same (FR-006, FR-007).

```text
$ taskflow update 1 --title "Write final report"
Updated task 1 (Write final report): title changed

$ taskflow update 1 --description "Include Q4 numbers"
Updated task 1 (Write final report): description changed

$ taskflow update 1 --clear-description
Updated task 1 (Write final report): description cleared
```

The message always has the form `Updated task <id> (<current title>): <changes>`. When both fields change, the changes are joined with `and`, for example `title changed and description cleared` (FR-025).

- `--description` and `--clear-description` cannot be used together (usage error, exit 2).
- `--description ""`, or text that is only whitespace, also clears the description (FR-015).
- With neither option given: `Error: Nothing to update. Give --title, --description or --clear-description.` (exit 1, FR-017). `cli.py` writes this message and checks for this case before calling the service. The service has its own safeguard, which never mentions option names (data-model.md, Layer boundary).

### `status ID STATUS`

Change the status (FR-010 to FR-013). `STATUS` is not case-sensitive, and spaces, hyphens and underscores are treated the same: `pending`, `in-progress`, `"In Progress"`, `in_progress`, `completed`.

```text
$ taskflow status 1 in-progress
Task 1 (Write final report): Pending → In Progress
```

Errors (exit 1):
- `Error: Task 1 is already In Progress.`
- `Error: Unknown status 'done'. Valid statuses: Pending, In Progress, Completed.`
- A status longer than 20 characters is shortened: `Error: Unknown status 'aaaaaaaaaaaaaaaaaaaa…', 25 characters. Valid statuses: Pending, In Progress, Completed.`

### `delete ID`

Permanently delete a task, with no confirmation prompt (FR-008).

```text
$ taskflow delete 2
Deleted task 2: Old idea
```

### `help [COMMAND]`

Another way to get built-in help (FR-029, FR-030). `taskflow help` prints the same text as `taskflow --help`, which lists all commands. `taskflow help status` prints the same text as `taskflow status --help`. Exit 0. An unknown `COMMAND` is a usage error (exit 2).

## Errors shared by commands that take an ID

| Input | Message | Exit |
|-------|---------|------|
| ID does not match the ASCII pattern `[1-9][0-9]*` exactly (for example `abc`, `0`, `01`, `-3`, `+1`, `1.5`, `1_000`, `" 1"`, or non-ASCII digits such as `١`) | `Error: Task ID must be a positive whole number (got 'abc').` | 1 |
| An invalid ID longer than 20 characters | `Error: Task ID must be a positive whole number (got '99999999999999999999…', 5000 characters).` The first 20 characters are shown, then `…` and the total length (data-model.md, Quoting user input in messages) | 1 |
| ID does not exist | `Error: No task with ID 99. Run 'taskflow list' to see task IDs.` (the first sentence comes from the domain error; the CLI adds the `taskflow list` hint) | 1 |

## Data file errors (exit 3)

| Situation | Message |
|-----------|---------|
| Not valid JSON / fails validation | `Error: Could not read task data from <path>: <reason>. The file was not changed; fix or move it and try again.` |
| Written by a newer TaskFlow | `Error: <path> uses data format version <n>, but this TaskFlow supports up to 1. Please upgrade TaskFlow.` |
| Cannot write (permissions, disk full) | `Error: Could not save tasks to <path>: <reason>. Your previous tasks are unchanged.` |

## Usage errors (exit 2)

argparse handles these and keeps its own output format. The `Error: ` prefix is not used. The parser is created with `prog="taskflow"`. It uses `metavar="PATH"` for `--data-file`, `metavar="COMMAND"` for the subcommand, `metavar="TITLE"` for the `add` title, `metavar="DESCRIPTION"` for `add -d`, `metavar="ID"` for task IDs and `metavar="STATUS"` for the status argument, so the usage lines match this document. stdout is empty, and stderr has exactly two parts: a usage line, then an error line. The format below was checked on Python 3.14.6:

```text
$ taskflow
usage: taskflow [-h] [--data-file PATH] [-v] COMMAND ...
taskflow: error: the following arguments are required: COMMAND

$ taskflow frobnicate
usage: taskflow [-h] [--data-file PATH] [-v] COMMAND ...
taskflow: error: argument COMMAND: invalid choice: 'frobnicate' (choose from 'add', 'list', 'view', 'update', 'status', 'delete', 'help')

$ taskflow view
usage: taskflow view [-h] ID
taskflow view: error: the following arguments are required: ID

$ taskflow add
usage: taskflow add [-h] [-d DESCRIPTION] TITLE
taskflow add: error: the following arguments are required: TITLE

$ taskflow status 1
usage: taskflow status [-h] ID STATUS
taskflow status: error: the following arguments are required: STATUS
```

A usage error never reads or writes the data file, so its bytes stay exactly as they were.

- **What the tests check:** the first line of stderr starts with `usage: taskflow`, the last line starts with `taskflow` and contains `: error: `, and the exit code is 2. The text after `error:` belongs to argparse, so the tests check for its key words (for example `invalid choice: 'frobnicate'` or `required: COMMAND`) instead of the whole sentence.
- **Colour:** Python 3.14's argparse may colour this output when stderr is a terminal. It respects `NO_COLOR`, and captured output (tests, pipes) is plain text. Tests set `NO_COLOR=1` and unset `FORCE_COLOR` so their results don't depend on the environment.
- **Other usage errors:** mutually exclusive options (`--description` with `--clear-description`), an unknown option, and `help <unknown command>` also produce this format with exit 2.
