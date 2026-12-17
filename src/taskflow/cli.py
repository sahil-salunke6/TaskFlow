"""Command-line interface: argument parsing, output, exit codes and logging setup.

This is the only module that writes to stdout and stderr. Success messages go to
stdout; error messages go to stderr prefixed with ``Error: `` (contracts/cli.md).
"""

import argparse
import codecs
import logging
import os
import re
import sys
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path
from typing import TextIO

from taskflow.errors import (
    DataFileError,
    InvalidStatusTransitionError,
    TaskNotFoundError,
    ValidationError,
)
from taskflow.models import TaskStatus, parse_task_id
from taskflow.service import UNSET, TaskService, Unset
from taskflow.storage import JsonFileRepository

logger = logging.getLogger(__name__)

GENERIC_ERROR = (
    "Something went wrong inside TaskFlow. "
    "Run the command again with --verbose for details."
)
NOT_FOUND_HINT = "Run 'taskflow list' to see task IDs."

Handler = Callable[[argparse.Namespace, TaskService], None]

_installed_handlers: list[logging.Handler] = []


class HomeRedactingFormatter(logging.Formatter):
    """A formatter that replaces the home-folder path with ``~`` (research.md R6).

    The replacement is applied to the fully formatted record, including any
    traceback, so exception messages and file paths cannot leak the user's
    account name.
    """

    def format(self, record: logging.LogRecord) -> str:
        """Format the record, then redact the home folder.

        Args:
            record: The log record.

        Returns:
            The formatted text with every occurrence of the home folder as ``~``.
        """
        return _redact_home(super().format(record))


def _redact_home(text: str) -> str:
    home = Path.home()
    flags = re.IGNORECASE if os.name == "nt" else 0
    for variant in {str(home), home.as_posix()}:
        text = re.sub(re.escape(variant), "~", text, flags=flags)
    return text


def configure_logging(verbose: bool) -> None:
    """Set up the ``taskflow`` logger for this run.

    Nothing is printed by default. With ``verbose``, DEBUG records go to stderr
    through ``HomeRedactingFormatter``. Calling this again replaces the handlers
    it added before, so output is never duplicated.

    Args:
        verbose: Whether to print diagnostic logs to stderr.
    """
    root = logging.getLogger("taskflow")
    for handler in _installed_handlers:
        root.removeHandler(handler)
    _installed_handlers.clear()
    root.propagate = False
    handlers: list[logging.Handler] = [logging.NullHandler()]
    if verbose:
        stream_handler = logging.StreamHandler(sys.stderr)
        stream_handler.setLevel(logging.DEBUG)
        stream_handler.setFormatter(
            HomeRedactingFormatter("%(levelname)s %(name)s: %(message)s")
        )
        handlers.append(stream_handler)
        root.setLevel(logging.DEBUG)
    else:
        root.setLevel(logging.WARNING)
    for handler in handlers:
        root.addHandler(handler)
        _installed_handlers.append(handler)


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for every TaskFlow command.

    Returns:
        The configured parser. Each subcommand sets a ``handler`` default.
    """
    parser = argparse.ArgumentParser(
        prog="taskflow",
        description="TaskFlow: manage your tasks from the command line.",
    )
    parser.add_argument(
        "--data-file",
        metavar="PATH",
        type=Path,
        default=Path.home() / ".taskflow" / "tasks.json",
        help="use PATH instead of ~/.taskflow/tasks.json for this run",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="print diagnostic logs to stderr",
    )
    commands = parser.add_subparsers(dest="command", metavar="COMMAND", required=True)

    add = commands.add_parser("add", help="create a task", description="Create a task.")
    add.add_argument("title", metavar="TITLE", help="the task title")
    add.add_argument(
        "-d",
        "--description",
        metavar="DESCRIPTION",
        help="an optional longer description",
    )
    add.set_defaults(handler=_cmd_add)

    list_ = commands.add_parser(
        "list", help="list all tasks", description="List all tasks in ID order."
    )
    list_.set_defaults(handler=_cmd_list)

    view = commands.add_parser(
        "view", help="show every detail of a task", description="Show one task."
    )
    view.add_argument("task_id", metavar="ID", help="the task ID")
    view.set_defaults(handler=_cmd_view)

    update = commands.add_parser(
        "update",
        help="change a task's title or description",
        description="Change a task's title and/or description.",
    )
    update.add_argument("task_id", metavar="ID", help="the task ID")
    update.add_argument("--title", metavar="TITLE", help="the new title")
    description_group = update.add_mutually_exclusive_group()
    description_group.add_argument(
        "--description",
        metavar="TEXT",
        help='the new description ("" clears it)',
    )
    description_group.add_argument(
        "--clear-description",
        action="store_true",
        help="remove the description",
    )
    update.set_defaults(handler=_cmd_update)

    status = commands.add_parser(
        "status",
        help="change a task's status",
        description=(
            "Change a task's status to Pending, In Progress or Completed. "
            "Letter case is ignored, and spaces, hyphens and underscores are "
            "treated the same (for example: in-progress)."
        ),
    )
    status.add_argument("task_id", metavar="ID", help="the task ID")
    status.add_argument(
        "status", metavar="STATUS", help="pending, in-progress or completed"
    )
    status.set_defaults(handler=_cmd_status)

    delete = commands.add_parser(
        "delete",
        help="permanently delete a task",
        description="Permanently delete a task. There is no confirmation prompt.",
    )
    delete.add_argument("task_id", metavar="ID", help="the task ID")
    delete.set_defaults(handler=_cmd_delete)

    help_ = commands.add_parser(
        "help",
        help="show help for TaskFlow or for one command",
        description="Show help for TaskFlow, or for one command.",
    )
    help_.add_argument(
        "topic",
        metavar="COMMAND",
        nargs="?",
        choices=list(commands.choices),
        help="the command to show help for",
    )

    def show_help(args: argparse.Namespace, service: TaskService) -> None:
        target = parser if args.topic is None else commands.choices[args.topic]
        target.print_help()

    help_.set_defaults(handler=show_help)
    return parser


def _cmd_add(args: argparse.Namespace, service: TaskService) -> None:
    task = service.create_task(args.title, args.description)
    print(f"Created task {task.id}: {task.title}")


def _cmd_list(args: argparse.Namespace, service: TaskService) -> None:
    tasks = service.list_tasks()
    if not tasks:
        print('No tasks yet. Create one with: taskflow add "My first task"')
        return
    rows = [("ID", "STATUS", "TITLE")] + [
        (str(task.id), task.status.display_name, task.title) for task in tasks
    ]
    id_width = max(len(row[0]) for row in rows)
    status_width = max(len(row[1]) for row in rows)
    for task_id, status, title in rows:
        print(f"{task_id:<{id_width}}  {status:<{status_width}}  {title}")


def _cmd_view(args: argparse.Namespace, service: TaskService) -> None:
    task = service.get_task(parse_task_id(args.task_id))
    label = "  Description: "
    description = task.description or "(none)"
    description = description.replace("\n", "\n" + " " * len(label))
    print(
        f"Task {task.id}\n"
        f"  Title:       {task.title}\n"
        f"  Status:      {task.status.display_name}\n"
        f"{label}{description}\n"
        f"  Created:     {_format_time(task.created_at)}\n"
        f"  Updated:     {_format_time(task.updated_at)}"
    )


def _cmd_update(args: argparse.Namespace, service: TaskService) -> None:
    task_id = parse_task_id(args.task_id)
    if args.title is None and args.description is None and not args.clear_description:
        raise ValidationError(
            "Nothing to update. Give --title, --description or --clear-description."
        )
    title: str | Unset = UNSET if args.title is None else args.title
    description: str | None | Unset = UNSET
    if args.clear_description:
        description = None
    elif args.description is not None:
        description = args.description
    before, after = service.update_task(task_id, title=title, description=description)
    changes = []
    if not isinstance(title, Unset):
        changes.append("title changed")
    if not isinstance(description, Unset):
        cleared = after.description is None
        changes.append("description cleared" if cleared else "description changed")
    print(f"Updated task {before.id} ({after.title}): {' and '.join(changes)}")


def _cmd_status(args: argparse.Namespace, service: TaskService) -> None:
    task_id = parse_task_id(args.task_id)
    new_status = TaskStatus.parse(args.status)
    old_status, task = service.change_status(task_id, new_status)
    print(
        f"Task {task.id} ({task.title}): "
        f"{old_status.display_name} → {task.status.display_name}"
    )


def _cmd_delete(args: argparse.Namespace, service: TaskService) -> None:
    task = service.delete_task(parse_task_id(args.task_id))
    print(f"Deleted task {task.id}: {task.title}")


def _format_time(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%d %H:%M %:z")


def run_command(action: Callable[[], None]) -> int:
    """Run one command action and map its outcome to an exit code (R7).

    Args:
        action: The command to run.

    Returns:
        0 on success; 1 for a rejected operation or an unexpected error; 3 for
        a data file error.
    """
    try:
        action()
    except TaskNotFoundError as exc:
        _print_error(f"{exc} {NOT_FOUND_HINT}")
        return 1
    except (ValidationError, InvalidStatusTransitionError) as exc:
        _print_error(str(exc))
        return 1
    except DataFileError as exc:
        _print_error(str(exc))
        return 3
    except Exception:
        logger.exception("Unexpected error while running the command")
        _print_error(GENERIC_ERROR)
        return 1
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run TaskFlow with the given arguments.

    Args:
        argv: The arguments, without the program name. Defaults to
            ``sys.argv[1:]``.

    Returns:
        The exit code: 0 success, 1 rejected, 2 usage error, 3 data file error.
    """
    for stream in (sys.stdout, sys.stderr):
        _ensure_utf8(stream)
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return _exit_code(exc.code)
    configure_logging(args.verbose)
    service = TaskService(JsonFileRepository(args.data_file))
    handler: Handler = args.handler
    return run_command(lambda: handler(args, service))


def _ensure_utf8(stream: TextIO | None) -> None:
    encoding = getattr(stream, "encoding", None)
    if not encoding or codecs.lookup(encoding).name == "utf-8":
        return
    reconfigure = getattr(stream, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(encoding="utf-8", errors="replace")


def _exit_code(code: str | int | None) -> int:
    if code is None:
        return 0
    if isinstance(code, int):
        return code
    return 1


def _print_error(message: str) -> None:
    print(f"Error: {message}", file=sys.stderr)
