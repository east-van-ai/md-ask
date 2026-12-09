"""Shared fixtures: running md-ask, a stand-in Ollama, and a private settings home."""

import json
import shutil
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from md_ask import cli


@pytest.fixture
def run(capsys):
    """Return a function that runs md-ask on a list of tokens.

    It returns the exit code, stdout, and stderr. Codes arrive both as
    returns from `main` and as `SystemExit` from argparse, so it catches both.
    """

    def invoke(*tokens):
        """Run md-ask with these tokens and return (code, out, err)."""
        try:
            code = cli.main(list(tokens))
        except SystemExit as exit_:
            code = exit_.code
        out, err = capsys.readouterr()
        return code, out, err

    return invoke


def closed_port():
    """Return a local port nothing listens on."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Point settings at a temporary directory and Ollama at a closed port."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("OLLAMA_HOST", f"http://127.0.0.1:{closed_port()}")


class FakeOllama:
    """A real HTTP server answering /api/tags and /api/chat from what the test sets.

    `models` is the list of names. `failure`, when set, is a `(status,
    message)` pair /api/tags answers instead, as Ollama reports an error.
    `replies` is the queue of chat reply texts, `(status, message)` pairs
    for an HTTP error, or dicts sent as the whole reply. `chats` records each
    chat request body.
    """

    def __init__(self):
        """Start the server on a free port, in a daemon thread."""
        self.models = []
        self.failure = None
        self.replies = []
        self.chats = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            """Answer from the FakeOllama that owns this server."""

            def log_message(self, *arguments):
                """Keep the test output quiet."""

            def answer(self, status, payload):
                """Send a JSON reply."""
                body = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                """Answer the model list, or the failure the test set."""
                if fake.failure:
                    self.answer(fake.failure[0], {"error": fake.failure[1]})
                else:
                    self.answer(200, {"models": [{"name": n} for n in fake.models]})

            def do_POST(self):
                """Record the chat body and answer the next queued reply."""
                length = int(self.headers["Content-Length"])
                fake.chats.append(json.loads(self.rfile.read(length)))
                reply = fake.replies.pop(0)
                if isinstance(reply, tuple):
                    self.answer(reply[0], {"error": reply[1]})
                elif isinstance(reply, dict):
                    self.answer(200, reply)
                else:
                    self.answer(200, {"message": {"content": reply}})

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.host = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(
            target=self.server.serve_forever, args=(0.05,), daemon=True
        ).start()


@pytest.fixture
def ollama(monkeypatch):
    """Start a stand-in Ollama and point OLLAMA_HOST at it."""
    fake = FakeOllama()
    monkeypatch.setenv("OLLAMA_HOST", fake.host)
    yield fake
    fake.server.shutdown()
    fake.server.server_close()


@pytest.fixture
def stub(tmp_path, monkeypatch):
    """Return a function that swaps one command on PATH for a stand-in.

    PATH becomes one directory holding the real md-outline, md-lines, and
    ollama-turn as links. `stub(NAME, LINE)` replaces NAME with a script
    printing LINE, and `stub(NAME, None)` removes it.
    """
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("md-outline", "md-lines", "ollama-turn"):
        (bin_dir / name).symlink_to(shutil.which(name))
    monkeypatch.setenv("PATH", str(bin_dir))

    def swap(name, line):
        """Replace NAME on PATH with a script printing LINE, or remove it for None."""
        target = bin_dir / name
        target.unlink()
        if line is not None:
            target.write_text(f"#!/bin/sh\necho '{line}'\n")
            target.chmod(0o755)

    return swap
