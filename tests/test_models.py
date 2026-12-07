"""`models` against a stand-in Ollama: the page's listing, and --set."""

import json
import socket
import time

import pytest

from md_ask import ollama as ollama_api
from md_ask import settings
from md_ask.cli import EXIT_ERROR, EXIT_OK


def choose(content):
    """Write the settings file by hand."""
    settings.path().parent.mkdir(parents=True, exist_ok=True)
    settings.path().write_text(content)


def listing(out):
    """Return what the page prints from its `on this machine:` heading on."""
    _head, found, tail = out.rpartition("\non this machine:\n")
    assert found, out
    return tail


# The page's listing, every state exit 0.


def test_page_lists_sorted_and_marks_the_chosen(run, ollama):
    """The listing is last, sorted, the chosen one starred."""
    ollama.models = ["phi4-mini:3.8b", "granite4:3b", "llama3.2:latest"]
    choose('{"model": "granite4:3b"}')
    code, out, err = run("models")
    assert code == EXIT_OK
    assert listing(out) == "  * granite4:3b\n    llama3.2:latest\n    phi4-mini:3.8b\n"
    assert err == ""


def test_page_none_chosen(run, ollama):
    """Before any choice, no name carries a star."""
    ollama.models = ["granite4:3b"]
    _code, out, _err = run("models")
    assert listing(out) == "    granite4:3b\n"


def test_page_chosen_one_gone(run, ollama):
    """A chosen model Ollama no longer has is simply not marked."""
    ollama.models = ["phi4-mini:3.8b"]
    choose('{"model": "granite4:3b"}')
    _code, out, _err = run("models")
    assert listing(out) == "    phi4-mini:3.8b\n"


def test_page_nothing_pulled(run, ollama):
    """An Ollama with nothing pulled is a line in the page."""
    code, out, _err = run("models")
    assert code == EXIT_OK
    assert listing(out) == "  none yet. Pull one: ollama pull MODEL\n"


def test_page_ollama_down(run):
    """With Ollama down, the page still prints, the address in the listing's spot."""
    code, out, err = run("models")
    assert code == EXIT_OK
    assert listing(out) == (
        f"  cannot reach Ollama at {ollama_api.base_url()}. Is it running? "
        "OLLAMA_HOST sets the address.\n"
    )
    assert out.startswith("        md-ask -- models\n")
    assert err == ""


def test_page_http_error(run, ollama):
    """An HTTP error from the model list is a line naming the status."""
    ollama.failure = (500, "something broke")
    code, out, _err = run("models")
    assert code == EXIT_OK
    assert listing(out) == (
        f"  Ollama at {ollama.host} refused the model list: 500 something broke\n"
    )


@pytest.mark.parametrize(
    "content, message",
    [("{nope", "is not valid JSON"), ("[1]", "should hold a JSON object")],
)
def test_page_bad_settings_file(run, ollama, content, message):
    """A broken settings file lists the names unmarked, then says what is wrong."""
    ollama.models = ["granite4:3b"]
    choose(content)
    code, out, _err = run("models")
    assert code == EXIT_OK
    lines = listing(out).splitlines()
    assert lines[0] == "    granite4:3b"
    assert lines[1].startswith(f"  {settings.path()} {message}")


def test_page_does_not_wait_on_a_silent_ollama(run, monkeypatch):
    """A server that accepts and never answers holds the page for the timeout only."""
    silent = socket.socket()
    silent.bind(("127.0.0.1", 0))
    silent.listen(1)
    monkeypatch.setenv("OLLAMA_HOST", f"http://127.0.0.1:{silent.getsockname()[1]}")
    monkeypatch.setattr(ollama_api, "LIST_TIMEOUT", 0.2)
    started = time.monotonic()
    try:
        code, out, _err = run("models")
    finally:
        silent.close()
    assert time.monotonic() - started < 2
    assert code == EXIT_OK
    assert listing(out).startswith("  cannot reach Ollama at")


def test_list_timeout_is_three_seconds():
    """The model list waits 3 seconds at most."""
    assert ollama_api.LIST_TIMEOUT == 3


# --set MODEL.


def test_set_writes_the_choice(run, ollama):
    """--set saves the model as a JSON object and says so."""
    ollama.models = ["granite4:3b"]
    code, out, err = run("models", "--set", "granite4:3b")
    assert code == EXIT_OK
    assert out == "using granite4:3b\n"
    assert err == ""
    assert json.loads(settings.path().read_text()) == {"model": "granite4:3b"}


def test_set_fills_in_latest(run, ollama):
    """A name with no tag means its :latest, as Ollama reads it."""
    ollama.models = ["llama3.2:latest"]
    _code, out, _err = run("models", "--set", "llama3.2")
    assert out == "using llama3.2:latest\n"
    assert settings.load() == {"model": "llama3.2:latest"}


def test_set_refuses_an_unknown_model(run, ollama):
    """A name Ollama does not have writes nothing, and the error lists what it has."""
    ollama.models = ["phi4-mini:3.8b", "granite4:3b"]
    code, out, err = run("models", "--set", "granite4:3")
    assert code == EXIT_ERROR
    assert out == ""
    assert err == (
        "md-ask: Ollama has no model 'granite4:3'. It has:\n"
        "  granite4:3b\n"
        "  phi4-mini:3.8b\n"
    )
    assert not settings.path().exists()


def test_set_with_nothing_pulled(run, ollama):
    """With nothing pulled, the error says how to pull one."""
    code, _out, err = run("models", "--set", "granite4:3b")
    assert code == EXIT_ERROR
    assert err == (
        "md-ask: Ollama has no model 'granite4:3b'. "
        "It has none yet. Pull one: ollama pull MODEL\n"
    )
    assert not settings.path().exists()


def test_set_keeps_unknown_keys(run, ollama):
    """A key md-ask does not know survives a --set."""
    ollama.models = ["granite4:3b", "phi4-mini:3.8b"]
    choose('{"model": "granite4:3b", "engine": "later"}')
    run("models", "--set", "phi4-mini:3.8b")
    assert settings.load() == {"model": "phi4-mini:3.8b", "engine": "later"}


def test_set_leaves_no_temporary_file(run, ollama):
    """The write goes through a temporary file renamed into place."""
    ollama.models = ["granite4:3b"]
    run("models", "--set", "granite4:3b")
    assert [p.name for p in settings.path().parent.iterdir()] == ["config.json"]


def test_set_with_ollama_down(run):
    """Here Ollama is needed, not described, so its absence is exit 1."""
    code, _out, err = run("models", "--set", "granite4:3b")
    assert code == EXIT_ERROR
    assert err.startswith("md-ask: cannot reach Ollama at")
    assert "Usage:" not in err
    assert not settings.path().exists()


def test_set_with_a_bad_settings_file(run, ollama):
    """A settings file that is not JSON is refused, and left as it was."""
    ollama.models = ["granite4:3b"]
    choose("{nope")
    code, _out, err = run("models", "--set", "granite4:3b")
    assert code == EXIT_ERROR
    assert err.startswith(f"md-ask: {settings.path()} is not valid JSON")
    assert settings.path().read_text() == "{nope"


def test_set_cannot_write(run, ollama):
    """A settings folder md-ask cannot write in is a runtime failure naming the file."""
    ollama.models = ["granite4:3b"]
    folder = settings.path().parent
    folder.mkdir(parents=True)
    folder.chmod(0o500)
    try:
        code, _out, err = run("models", "--set", "granite4:3b")
    finally:
        folder.chmod(0o700)
    assert code == EXIT_ERROR
    assert err.startswith(f"md-ask: cannot write {settings.path()}")
    assert list(folder.iterdir()) == []


# Where settings live, and where Ollama is.


def test_settings_path_from_xdg(monkeypatch, tmp_path):
    """XDG_CONFIG_HOME, when set, holds the md-ask folder."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert settings.path() == tmp_path / "md-ask" / "config.json"


@pytest.mark.parametrize("set_empty", [True, False])
def test_settings_path_falls_back(monkeypatch, tmp_path, set_empty):
    """An empty or unset XDG_CONFIG_HOME means ~/.config."""
    if set_empty:
        monkeypatch.setenv("XDG_CONFIG_HOME", "")
    else:
        monkeypatch.delenv("XDG_CONFIG_HOME")
    monkeypatch.setenv("HOME", str(tmp_path))
    assert settings.path() == tmp_path / ".config" / "md-ask" / "config.json"


@pytest.mark.parametrize(
    "value, url",
    [
        (None, "http://localhost:11434"),
        ("", "http://localhost:11434"),
        ("127.0.0.1", "http://127.0.0.1:11434"),
        ("myhost:9000", "http://myhost:9000"),
        ("http://myhost", "http://myhost:80"),
        ("https://myhost", "https://myhost:443"),
        ("https://myhost:8443/", "https://myhost:8443"),
        ("[::1]", "http://[::1]:11434"),
        ("[::1]:9000", "http://[::1]:9000"),
    ],
)
def test_ollama_host(monkeypatch, value, url):
    """OLLAMA_HOST is filled in as Ollama's own CLI fills it."""
    if value is None:
        monkeypatch.delenv("OLLAMA_HOST")
    else:
        monkeypatch.setenv("OLLAMA_HOST", value)
    assert ollama_api.base_url() == url
