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
from pathlib import Path
from typing import TextIO

from taskflow.errors import (
    DataFileError,
    InvalidStatusTransitionError,
    TaskNotFoundError,
    ValidationError,
)
from taskflow.service import TaskService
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
    parser.add_subparsers(dest="command", metavar="COMMAND", required=True)
    return parser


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
