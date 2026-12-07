"""
        md-ask -- models

https://github.com/east-van-ai/md-ask

See the models Ollama has pulled on this machine, and pick the one search
asks. Typed alone, models prints this page, then the models under "on this
machine:", sorted. The chosen one carries a `*`.

Setting a model checks it against Ollama first. A typo fails here, not at
the next search, and nothing is saved. A name with no tag means the
:latest one, as in Ollama.

The choice is saved in ~/.config/md-ask/config.json, the one file md-ask
writes. To keep it somewhere else, set XDG_CONFIG_HOME.

md-ask finds Ollama at http://localhost:11434, where Ollama listens out of
the box. If Ollama runs somewhere else, set OLLAMA_HOST, the same variable
Ollama's own command reads.
"""

from . import ollama, settings
from .errors import ReadinessError

HELP = "see Ollama's models, and pick the one to ask"
USAGE = "md-ask models [--set MODEL]"
SLOTS = ()

HEADING = "on this machine:"
NONE_YET = "none yet. Pull one: ollama pull MODEL"


def on_this_machine():
    """Return the page's listing: Ollama's models, the chosen one marked.

    The page is documentation and never fails, so Ollama down, nothing
    pulled, or a broken settings file each become a line in the listing.
    """
    try:
        names = ollama.list_models()
    except ReadinessError as state:
        return f"{HEADING}\n  {state}"
    if not names:
        return f"{HEADING}\n  {NONE_YET}"
    lines = [HEADING]
    try:
        chosen, note = settings.load().get("model"), None
    except ReadinessError as state:
        chosen, note = None, str(state)
    lines += [f"  {'*' if name == chosen else ' '} {name}" for name in names]
    if note:
        lines.append(f"  {note}")
    return "\n".join(lines)


def run(parsed):
    """Check the model --set names against Ollama, then save it as the choice."""
    model = parsed.model
    names = ollama.list_models()
    # Ollama reads a name with no tag as NAME:latest, and so does md-ask.
    if model not in names and f"{model}:latest" in names:
        model = f"{model}:latest"
    if model not in names:
        missing = f"Ollama has no model {model!r}."
        if not names:
            raise ReadinessError(f"{missing} It has {NONE_YET}")
        listed = "\n".join(f"  {name}" for name in names)
        raise ReadinessError(f"{missing} It has:\n{listed}")
    data = settings.load()
    data["model"] = model
    settings.save(data)
    print(f"using {model}")
