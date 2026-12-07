"""The command line's vocabulary: the parser, the subparsers, and the version line."""

import argparse
import sys
from importlib import metadata

from . import cli_models, cli_search

PROG = "md-ask"

# On 3.14 argparse colours help on a terminal. md-ask's help stays plain.
MONOCHROME = {"color": False} if sys.version_info >= (3, 14) else {}

ARGUMENTS = """\
arguments:
  FILE      the Markdown file to ask about
  QUESTION  the question, quoted as one argument
  Arguments come right after COMMAND, then options in any order."""


def leading_paths(tokens):
    """Return the tokens ahead of the first flag."""
    paths = []
    for token in tokens:
        if token.startswith("-"):
            break
        paths.append(token)
    return paths


def installed_version():
    """Return the version of the installed md-ask distribution."""
    try:
        return metadata.version("md-ask")
    except metadata.PackageNotFoundError:
        return "unknown (not installed)"


def version_line():
    """Return the program name and the installed version on one line."""
    return f"{PROG} {installed_version()}"


def add_models(subparsers):
    """Add the `models` subparser and return it."""
    models = subparsers.add_parser(
        "models", help=cli_models.HELP, usage=cli_models.USAGE, allow_abbrev=False
    )
    models.add_argument(
        "--set",
        dest="model",
        metavar="MODEL",
        help="check MODEL against Ollama, then save it as the model to ask",
    )
    return models


def add_search(subparsers):
    """Add the `search` subparser and return it."""
    search = subparsers.add_parser(
        "search", help=cli_search.HELP, usage=cli_search.USAGE, allow_abbrev=False
    )
    group = search.add_argument_group("arguments")
    group.add_argument(
        "file", nargs="?", metavar="FILE", help="the Markdown file to ask about"
    )
    group.add_argument(
        "question",
        nargs="?",
        metavar="QUESTION",
        help="the question, quoted as one argument",
    )
    return search


def build_parser():
    """Build the parser for every command.

    `--version` stays on the top-level parser alone, so asking a command for
    the version is an unknown flag and exits 2.
    """
    parser = argparse.ArgumentParser(
        prog=PROG,
        usage="\n       ".join([cli_models.USAGE, cli_search.USAGE, f"{PROG} version"]),
        epilog=ARGUMENTS,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
        **MONOCHROME,
    )
    parser.add_argument(
        "--version",
        action="version",
        version=version_line(),
        help="print the installed version and exit",
    )
    # Without prog=, a command's own error names the root's whole usage block.
    subparsers = parser.add_subparsers(
        dest="command", metavar="COMMAND", required=True, prog=PROG
    )
    add_models(subparsers)
    add_search(subparsers)
    subparsers.add_parser(
        "version", help="print the installed version and exit", allow_abbrev=False
    )
    return parser


def command_help(add_command):
    """Return one command's own `--help` text, as argparse prints it."""
    subparsers = argparse.ArgumentParser(prog=PROG, **MONOCHROME).add_subparsers()
    return add_command(subparsers).format_help()
