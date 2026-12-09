"""The commands md-ask runs: ollama-turn for the model and its turns, md-outline and md-lines for the file."""

import json
import re
import shutil
import subprocess

from .errors import ReadinessError, RuntimeFailure

#: The commands search runs, each with the first version that does what md-ask relies on.
FLOORS = {
    "md-outline": (0, 2, 2),
    "md-lines": (0, 1, 1),
    "ollama-turn": (0, 1, 0),
}


def needs(name):
    """Return what search needs of one command in FLOORS, as `NAME X.Y.Z or later`."""
    return f"{name} {'.'.join(str(part) for part in FLOORS[name])} or later"


def standing(name):
    """Return (ok, status) for one command in FLOORS, never raising.

    OK is True when the command is on PATH and new enough. STATUS says what
    md-ask found, such as `found 0.1.1`, `found 0.2.1, too old`, or `not on PATH`.
    """
    if not shutil.which(name):
        return False, "not on PATH"
    try:
        result = command(name, "--version")
    except RuntimeFailure as failure:
        return False, str(failure)
    found = re.match(rf"{re.escape(name)} (\d+)\.(\d+)\.(\d+)", result.stdout)
    if result.returncode != 0 or not found:
        return False, "no readable version"
    version = ".".join(found.groups())
    if tuple(int(part) for part in found.groups()) < FLOORS[name]:
        return False, f"found {version}, too old"
    return True, f"found {version}"


def check_commands():
    """Refuse to start unless every command in FLOORS is on PATH and new enough."""
    for name in FLOORS:
        ok, status = standing(name)
        if not ok:
            raise ReadinessError(f"search needs {needs(name)}: {status}")


def command(*tokens, stdin=None):
    """Run a command and return its finished process, its output read as UTF-8.

    STDIN, a string, is sent as the command's input.
    """
    try:
        return subprocess.run(
            tokens,
            input=stdin,
            capture_output=True,
            check=False,
            encoding="utf-8",
            errors="replace",
        )
    except OSError as error:
        raise RuntimeFailure(f"could not run {tokens[0]}: {error}")


def read_outline(path):
    """Return md-outline's outline of the file, refusing a file with no headings."""
    result = command("md-outline", path)
    if result.returncode != 0:
        raise ReadinessError(result.stderr.strip())
    outline = result.stdout
    if not outline.strip():
        raise ReadinessError(
            f"{path} has no headings, so there is nothing to pick from"
        )
    return outline


def line_count(outline):
    """Return the file's line count: the largest end among the outline's ranges."""
    return max(int(end) for end in re.findall(r"^L\d+-L(\d+)", outline, re.MULTILINE))


def read_lines(path, start, end):
    """Return lines START to END of the file, as the md-lines command prints them."""
    result = command("md-lines", path, str(start), str(end))
    if result.returncode != 0:
        # argparse prints its usage line above the error; only the error matters.
        lines = result.stderr.strip().splitlines() or [f"exit {result.returncode}"]
        raise RuntimeFailure(f"md-lines failed: {lines[-1]}")
    return result.stdout.splitlines()


def list_models():
    """Return the names of the models Ollama has pulled, as ollama-turn lists them, sorted.

    Every failure here is a readiness error: nothing has run yet. A failing
    ollama-turn's one stderr line is relayed without its prefix.
    """
    if not shutil.which("ollama-turn"):
        raise ReadinessError(
            "ollama-turn is not on PATH, and md-ask runs it for the model list"
        )
    result = command("ollama-turn", "models", "--json")
    if result.returncode != 0:
        raise ReadinessError(ollama_turn_error(result))
    try:
        return sorted(
            model["name"] for model in json.loads(result.stdout).get("models", [])
        )
    except (ValueError, AttributeError, KeyError, TypeError):
        raise ReadinessError("ollama-turn sent a model list md-ask cannot read")


def ollama_turn_error(result):
    """Return a failed ollama-turn run's one stderr line, without its prefix."""
    lines = result.stderr.strip().splitlines() or [f"exit {result.returncode}"]
    return lines[-1].removeprefix("ollama-turn: ")


def chat(model, prompt, schema=None):
    """Send PROMPT to MODEL as one turn through ollama-turn and return the reply text.

    SCHEMA, a JSON schema, holds the reply to that shape. ollama-turn fills
    in the model, no streaming, and temperature 0. Any failure is a runtime
    failure, since the model list has already been read.
    """
    body = {"messages": [{"role": "user", "content": prompt}]}
    if schema is not None:
        body["format"] = schema
    result = command("ollama-turn", "chat", model, "--json", stdin=json.dumps(body))
    if result.returncode != 0:
        raise RuntimeFailure(ollama_turn_error(result))
    try:
        content = json.loads(result.stdout)["message"]["content"]
    except (ValueError, KeyError, TypeError):
        content = None
    if not isinstance(content, str):
        raise RuntimeFailure("ollama-turn sent a reply md-ask cannot read")
    return content
