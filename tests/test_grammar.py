"""The accepted command line, pinned.

A command line that drifts from the documented grammar still parses. It just
means something else, so nothing fails on its own when the shape moves. That
is what this file is for.
"""

import re

import pytest

from md_ask import args, cli, cli_models, cli_search
from md_ask.cli import EXIT_ARGPARSE, EXIT_ERROR, EXIT_OK

#: Every command with the add_* function that builds its subparser.
SUBPARSERS = {
    "models": (cli_models, args.add_models),
    "search": (cli_search, args.add_search),
}


@pytest.fixture
def unreached(monkeypatch):
    """Make every command's action fail the test if it is ever reached."""

    def reached(*arguments):
        raise AssertionError("the action ran")

    for module in (cli_models, cli_search):
        monkeypatch.setattr(module, "run", reached)
    for word, command in cli.COMMANDS.items():
        if word != "version":
            monkeypatch.setitem(cli.COMMANDS, word, command._replace(action=reached))


def test_bare_tool_prints_banner_then_help(run):
    """Bare md-ask prints the banner, then the root --help."""
    code, out, err = run()
    assert code == EXIT_OK
    assert out.startswith("# ===")
    assert out.rstrip().endswith(args.build_parser().format_help().rstrip())
    assert err == ""


def test_bare_search_prints_its_page_then_the_commands(run, unreached):
    """Bare search prints its docstring and its help, then each minimum and what it found."""
    code, out, err = run("search")
    assert code == EXIT_OK
    assert out.startswith("        md-ask -- search\n")
    help_text = args.command_help(args.add_search).rstrip()
    assert f"{help_text}\n\nneeds on PATH:\n" in out
    listing = out.split("needs on PATH:\n")[1].splitlines()
    assert len(listing) == 3
    for line, name in zip(listing, ("md-outline", "md-lines", "ollama-turn")):
        assert re.fullmatch(rf"  {name} [\d.]+ or later +found \d+\.\d+\.\d+", line)
    assert err == ""


def test_bare_search_lists_what_is_wrong(run, unreached, stub):
    """A command too old or missing is a line on the page, and the page still exits 0."""
    stub("md-outline", "md-outline 0.2.1")
    stub("md-lines", None)
    stub("ollama-turn", "ollama-turn 0.1.0")
    code, out, err = run("search")
    assert code == EXIT_OK
    assert out.endswith(
        "needs on PATH:\n"
        "  md-outline 0.2.2 or later   found 0.2.1, too old\n"
        "  md-lines 0.1.1 or later     not on PATH\n"
        "  ollama-turn 0.1.0 or later  found 0.1.0\n"
    )
    assert err == ""


def test_bare_models_prints_its_page_then_the_listing(run, unreached, ollama):
    """Bare models prints its docstring and its help, then what Ollama has."""
    ollama.models = ["granite4:3b"]
    code, out, err = run("models")
    assert code == EXIT_OK
    assert out.startswith("        md-ask -- models\n")
    help_text = args.command_help(args.add_models).rstrip()
    assert out.endswith(f"{help_text}\n\non this machine:\n    granite4:3b\n")
    assert err == ""


@pytest.mark.parametrize("word", sorted(SUBPARSERS))
def test_command_help_starts_with_usage(run, word):
    """`md-ask COMMAND --help` opens on the row's own usage line."""
    module, _add = SUBPARSERS[word]
    code, out, _err = run(word, "--help")
    assert code == EXIT_OK
    assert out.startswith(f"usage: {module.USAGE}\n")


def test_root_usage_joins_every_command():
    """The root usage lists each command's USAGE, so it cannot drift from them."""
    usage = args.build_parser().format_usage()
    for module in (cli_models, cli_search):
        assert module.USAGE in usage
    assert "md-ask version" in usage
    assert "md-ask use" not in usage


@pytest.mark.parametrize(
    "tokens, message, usage",
    [
        (("search", "a.md"), "search needs both FILE and QUESTION", cli_search.USAGE),
        (
            ("models", "--set", "a", "b"),
            "models takes nothing after it: 'b'",
            cli_models.USAGE,
        ),
        (
            ("search", "a.md", "q", "x"),
            "search takes nothing after QUESTION: 'x'",
            cli_search.USAGE,
        ),
        (("models", "x"), "models takes nothing after it: 'x'", cli_models.USAGE),
        (("version", "x"), "version takes nothing after it: 'x'", "md-ask version"),
    ],
)
def test_slot_errors(run, unreached, tokens, message, usage):
    """A missing or stray argument names itself and prints the row's usage."""
    code, out, err = run(*tokens)
    assert code == EXIT_ERROR
    assert out == ""
    assert err == f"md-ask: {message}\nUsage: {usage}\n"


@pytest.mark.parametrize(
    "tokens",
    [
        ("nope",),
        ("models", "--nope"),
        ("models", "--set"),
        ("models", "--set", "a", "--nope"),
        ("use",),
        ("use", "granite4:3b"),
        ("search", "--nope"),
        ("search", "a.md", "q", "--nope"),
        ("search", "a.md", "--nope", "q"),
        ("--nope",),
    ],
)
def test_unknown_command_or_flag_is_argparse(run, unreached, tokens):
    """An unknown command or flag is argparse's own error, exit 2."""
    code, _out, err = run(*tokens)
    assert code == EXIT_ARGPARSE
    prefixes = ("md-ask: error:", f"md-ask {tokens[0]}: error:")
    assert err.splitlines()[-1].startswith(prefixes)


def test_no_flag_abbreviates(run):
    """`--vers` is not `--version`: abbreviation is off from the first commit."""
    code, _out, _err = run("--vers")
    assert code == EXIT_ARGPARSE
