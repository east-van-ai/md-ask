"""Ollama's HTTP API, on the standard library."""

import json
import os
import urllib.error
import urllib.request

from .errors import ReadinessError, RuntimeFailure

DEFAULT_HOST = "http://localhost:11434"

# /api/tags answers at once, even while a model loads, and the models page waits on it.
LIST_TIMEOUT = 3

# A cold 4B model on an 8GB Mac can take minutes to load.
CHAT_TIMEOUT = 600


def base_url():
    """Return Ollama's address from OLLAMA_HOST, filled in as Ollama's own CLI does.

    No scheme means http and port 11434. An explicit http:// or https:// with no
    port means 80 or 443.
    """
    value = os.environ.get("OLLAMA_HOST", "").strip().rstrip("/")
    if not value:
        return DEFAULT_HOST
    scheme, found, rest = value.partition("://")
    if not found:
        scheme, rest, port = "http", value, "11434"
    else:
        port = "443" if scheme == "https" else "80"
    hostport, slash, path = rest.partition("/")
    # A colon after the closing bracket of an IPv6 literal is a port.
    if ":" not in hostport.rsplit("]", 1)[-1]:
        hostport = f"{hostport}:{port}"
    return f"{scheme}://{hostport}{slash}{path}"


def request(path, timeout, body=None):
    """Send one request to Ollama and return the decoded JSON reply.

    A BODY is sent as JSON. Raises the standard library's own errors, which
    each caller classifies.
    """
    data = None if body is None else json.dumps(body).encode()
    headers = {} if body is None else {"Content-Type": "application/json"}
    req = urllib.request.Request(base_url() + path, data, headers)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.load(response)


def http_detail(error):
    """Return an HTTP error's status and the start of Ollama's own message."""
    try:
        text = json.loads(error.read().decode()).get("error", "")
    except (ValueError, AttributeError, OSError):
        text = ""
    return f"{error.code} {text}".strip()


def list_models():
    """Return the names of the models Ollama has pulled, sorted.

    Every failure here is a readiness error: nothing has run yet.
    """
    try:
        reply = request("/api/tags", LIST_TIMEOUT)
    except urllib.error.HTTPError as error:
        raise ReadinessError(
            f"Ollama at {base_url()} refused the model list: {http_detail(error)}"
        )
    except (OSError, ValueError):
        raise ReadinessError(
            f"cannot reach Ollama at {base_url()}. Is it running? "
            "OLLAMA_HOST sets the address."
        )
    return sorted(model["name"] for model in reply.get("models", []))


def chat(model, prompt, schema=None):
    """Send one user message to MODEL at temperature 0 and return the reply text.

    SCHEMA, a JSON schema, holds the reply to that shape. Any failure is a
    runtime failure, since the model list has already been read.
    """
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "options": {"temperature": 0},
    }
    if schema is not None:
        body["format"] = schema
    try:
        return request("/api/chat", CHAT_TIMEOUT, body)["message"]["content"]
    except urllib.error.HTTPError as error:
        raise RuntimeFailure(f"Ollama answered {http_detail(error)}")
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise RuntimeFailure(f"lost Ollama at {base_url()} mid-search: {error}")
