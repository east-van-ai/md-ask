"""
# ==============================================
# East Van AI -- AI for the rest of us!
# https://github.com/east-van-ai/md-ask
# contact: east-van-ai@proton.me
# license: MIT
# ==============================================

        md-ask

Ask a question about a long Markdown file, and get the answer from a small
model running through Ollama on this machine. The model never reads the
whole file. It reads the outline, picks one section, and answers from those
lines alone. See what Ollama has with `md-ask models`, pick one with
`md-ask models --set MODEL`, then ask with `md-ask search FILE QUESTION`.

Run a command with nothing after it for its own page.

piped input:
    md-ask reads none.

exit codes:
    0:     success, and documentation
    1:     md-ask's own error: an argument missing or stray, Ollama not
           reachable, no model chosen, a file it cannot read, or a line
           range the model picked that it cannot use
    2:     an unknown command, an unknown option, or a bad value
"""

import sys
from collections import namedtuple

from . import args, cli_models, cli_search, errors

# 2 never returns through main(): argparse's error() and the --version action
# call sys.exit() themselves. It exists to be asserted against.
EXIT_OK = 0
EXIT_ERROR = 1
EXIT_ARGPARSE = 2

Command = namedtuple("Command", "bare usage slots action")
"""A command word's answer to being typed alone, its usage line, the slots it
reads, and the action a full invocation runs.

`bare` returns the text for the bare word; `action` runs the command. For
`version`, both read from `version_line`, since running the command answers
the bare word.
"""


def command_page(module, add_command):
    """Return a command's answer to its bare word: its docstring, then its --help."""
    doc = module.__doc__.strip("\n")  # not strip(): the title's indent is layout
    return f"{doc}\n\n{args.command_help(add_command).rstrip()}"


COMMANDS = {
    "models": Command(
        lambda: (
            f"{command_page(cli_models, args.add_models)}\n\n"
            f"{cli_models.on_this_machine()}"
        ),
        cli_models.USAGE,
        cli_models.SLOTS,
        lambda paths, parsed: cli_models.run(parsed),
    ),
    "search": Command(
        lambda: (
            f"{command_page(cli_search, args.add_search)}\n\n"
            f"{cli_search.needs_on_path()}"
        ),
        cli_search.USAGE,
        cli_search.SLOTS,
        lambda paths, parsed: cli_search.run(*paths, parsed),
    ),
    "version": Command(
        args.version_line,
        "md-ask version",
        (),
        lambda paths, parsed: print(args.version_line()),
    ),
}


def usage_error(usage, message):
    """Report a command line md-ask could not read, with the matching usage."""
    sys.stdout.flush()
    print(f"md-ask: {message}", file=sys.stderr)
    print(f"Usage: {usage}", file=sys.stderr)
    return EXIT_ERROR


def readiness_error(message):
    """Report what the run needed and did not find, with no usage line."""
    sys.stdout.flush()
    print(f"md-ask: {message}", file=sys.stderr)
    return EXIT_ERROR


def runtime_error(message):
    """Report a run that stopped partway, naming what was written."""
    sys.stdout.flush()
    print(f"md-ask: {message}", file=sys.stderr)
    return EXIT_ERROR


def guarded(call):
    """Run a command's call and turn what it raises into a reported exit code."""
    try:
        call()
    except errors.ReadinessError as failure:
        return readiness_error(str(failure))
    except errors.RuntimeFailure as failure:
        return runtime_error(str(failure))
    return EXIT_OK


def main(argv=None):
    """Parse arguments, run the matching command, return an exit code."""
    tokens = list(sys.argv[1:] if argv is None else argv)

    if not tokens:
        print(f"{__doc__.strip()}\n\n{args.build_parser().format_help().rstrip()}")
        return EXIT_OK

    # A command word and nothing else is a question, and its own page answers.
    if len(tokens) == 1 and tokens[0] in COMMANDS:
        return guarded(lambda: print(COMMANDS[tokens[0]].bare()))

    parser = args.build_parser()
    parsed, extras = parser.parse_known_args(tokens)

    if any(extra.startswith("-") for extra in extras):
        parser.parse_args(tokens)  # argparse names the flag better, exit 2

    paths = args.leading_paths(tokens[1:])

    command = COMMANDS[parsed.command]

    if len(paths) < len(command.slots):
        needed = " and ".join(command.slots)
        if len(command.slots) > 1:
            needed = f"both {needed}"
        return usage_error(command.usage, f"{parsed.command} needs {needed}")

    # A word past the slots is a stray, and so is one argparse left over after a flag.
    strays = paths[len(command.slots) :] or extras
    if strays:
        last = command.slots[-1] if command.slots else "it"
        return usage_error(
            command.usage,
            f"{parsed.command} takes nothing after {last}: {strays[0]!r}",
        )

    return guarded(lambda: command.action(paths, parsed))


if __name__ == "__main__":
    sys.exit(main())
