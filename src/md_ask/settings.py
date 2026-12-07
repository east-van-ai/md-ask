"""md-ask's settings file: where it lives, reading it, and writing it."""

import json
import os
import tempfile
from pathlib import Path

from .errors import ReadinessError, RuntimeFailure


def path():
    """Return the settings file's path, under XDG_CONFIG_HOME or ~/.config."""
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "md-ask" / "config.json"


def load():
    """Return the settings as a dict, empty when the file does not exist yet."""
    file = path()
    try:
        text = file.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    except OSError as error:
        raise ReadinessError(f"cannot read {file}: {error.strerror}")
    try:
        data = json.loads(text)
    except ValueError as error:
        raise ReadinessError(f"{file} is not valid JSON: {error}")
    if not isinstance(data, dict):
        raise ReadinessError(f"{file} should hold a JSON object")
    return data


def save(data):
    """Write the settings, through a temporary file renamed into place."""
    file = path()
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        handle, temporary = tempfile.mkstemp(dir=str(file.parent), suffix=".tmp")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as out:
                json.dump(data, out)
                out.write("\n")
            os.replace(temporary, str(file))
        except BaseException:
            os.unlink(temporary)
            raise
    except OSError as error:
        raise RuntimeFailure(f"cannot write {file}: {error.strerror or error}")
