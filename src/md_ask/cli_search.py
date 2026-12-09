"""
        md-ask -- search

https://github.com/east-van-ai/md-ask

Ask one question about one Markdown file. The model never reads the whole
file. md-ask runs md-outline on FILE, and the model picks the line range
most likely to hold the answer. md-lines reads those lines, and the model
answers from them alone.

The answer comes first, then the lines it came from, so it can be checked
against the file. FILE is only read, never written.

Pick a model with `md-ask models --set MODEL` before the first search.

The model picks one range. A question whose answer sits in two distant
sections gets the half in the range it picked.

Typed alone, search prints this page, then the three commands it runs under
"needs on PATH:", each with its minimum version and what md-ask found. A
search refuses to start when one is missing or older than its minimum.
"""

import json

from . import settings, tools
from .errors import ReadinessError, RuntimeFailure

HELP = "ask one question about one Markdown file"
USAGE = "md-ask search FILE QUESTION"
SLOTS = ("FILE", "QUESTION")


HEADING = "needs on PATH:"


def needs_on_path():
    """Return the page's listing: each command's minimum, then what md-ask found.

    The page is documentation and never fails, so every problem is a line.
    """
    wanted = {name: tools.needs(name) for name in tools.FLOORS}
    width = max(len(text) for text in wanted.values())
    lines = [HEADING]
    for name, text in wanted.items():
        _ok, status = tools.standing(name)
        lines.append(f"  {text.ljust(width)}  {status}")
    return "\n".join(lines)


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
    if model not in tools.list_models():
        raise ReadinessError(
            f"Ollama no longer has {model!r}. "
            "Pull it again, or pick another: md-ask models --set MODEL"
        )
    return model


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
    tools.check_commands()
    outline = tools.read_outline(path)
    pick = tools.chat(
        model,
        f"Question: {question}\n\n"
        f"Below is the outline of a document, with the line range of each section.\n"
        f"Which line range most likely answers the question? "
        f"Reply with start and end.\n\n"
        f"{outline}",
        RANGE,
    )
    count = tools.line_count(outline)
    start, end = usable_range(pick, count)
    text = "\n".join(tools.read_lines(path, start, end))
    answer = tools.chat(
        model,
        f"Answer the question using only the text below.\n\n"
        f"Question: {question}\n\nText (lines {start}-{end}):\n{text}",
    )
    print(answer.strip())
    print()
    print(f"{path} lines {start}-{end}")
