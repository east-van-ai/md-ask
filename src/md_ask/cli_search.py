"""
        md-ask -- search

https://github.com/east-van-ai/md-ask

Ask one question about one Markdown file. The model never reads the whole
file. md-ask runs md-outline on FILE, and the model picks the line range
most likely to hold the answer. md-ask reads those lines, and the model
answers from them alone.

The answer comes first, then the lines it came from, so it can be checked
against the file. FILE is only read, never written.

Pick a model with `md-ask models --set MODEL` before the first search.

The model picks one range. A question whose answer sits in two distant
sections gets the half in the range it picked.
"""

import json

from md_outline import md_outline

from . import ollama, settings
from .errors import ReadinessError, RuntimeFailure

HELP = "ask one question about one Markdown file"
USAGE = "md-ask search FILE QUESTION"
SLOTS = ("FILE", "QUESTION")


#: The shape the model's pick is held to.
RANGE = {
    "type": "object",
    "properties": {"start": {"type": "integer"}, "end": {"type": "integer"}},
    "required": ["start", "end"],
}


def chosen_model():
    """Return the model `models --set` picked, after checking Ollama still has it."""
    model = settings.load().get("model")
    if not model:
        raise ReadinessError("no model chosen yet. Pick one: md-ask models --set MODEL")
    if model not in ollama.list_models():
        raise ReadinessError(
            f"Ollama no longer has {model!r}. "
            "Pull it again, or pick another: md-ask models --set MODEL"
        )
    return model


def read_file(path):
    """Return the file's outline and its lines, refusing a file with no headings."""
    try:
        outline = md_outline(path)
        with open(path, encoding="utf-8") as handle:
            lines = handle.read().split("\n")
    except OSError as error:
        raise ReadinessError(str(error))
    except UnicodeDecodeError:
        raise ReadinessError(f"{path} is not UTF-8 text")
    if not outline.strip():
        raise ReadinessError(
            f"{path} has no headings, so there is nothing to pick from"
        )
    # The newline that ends the last line opens no line of its own.
    if lines[-1] == "":
        lines.pop()
    return outline, lines


def usable_range(reply, count):
    """Return the (start, end) the model picked, clamped to the file's COUNT lines."""
    try:
        span = json.loads(reply)
        start, end = int(span["start"]), int(span["end"])
    except (ValueError, KeyError, TypeError):
        raise RuntimeFailure(f"the model picked no usable line range: {reply!r}")
    start, end = max(start, 1), min(end, count)
    if start > count:
        raise RuntimeFailure(
            f"the model picked a range starting at line {start}, "
            f"past the file's {count} lines"
        )
    if start > end:
        raise RuntimeFailure(f"the model picked a range that runs backwards: {reply!r}")
    return start, end


def run(path, question, parsed):
    """Answer QUESTION from the section of the file at PATH the model picks."""
    model = chosen_model()
    outline, lines = read_file(path)
    pick = ollama.chat(
        model,
        f"Question: {question}\n\n"
        f"Below is the outline of a document, with the line range of each section.\n"
        f"Which line range most likely answers the question? "
        f"Reply with start and end.\n\n"
        f"{outline}",
        RANGE,
    )
    start, end = usable_range(pick, len(lines))
    text = "\n".join(lines[start - 1 : end])
    answer = ollama.chat(
        model,
        f"Answer the question using only the text below.\n\n"
        f"Question: {question}\n\nText (lines {start}-{end}):\n{text}",
    )
    print(answer.strip())
    print()
    print(f"{path} lines {start}-{end}")
