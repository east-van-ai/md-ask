"""`search` against a stand-in Ollama: the four steps, the range checks, failures."""

import json
import os
import shutil
from pathlib import Path

import pytest

from md_ask import cli_search, settings, tools
from md_ask.cli import EXIT_ERROR, EXIT_OK
from md_ask.errors import ReadinessError, RuntimeFailure

DOC = """\
# Guide

Intro line.

## Install

Run the installer.
Then restart.

## Usage

Type the command.
"""


@pytest.fixture
def doc(tmp_path):
    """Write the sample document and return its path as a string."""
    path = tmp_path / "guide.md"
    path.write_text(DOC)
    return str(path)


@pytest.fixture
def ready(ollama):
    """A stand-in Ollama with granite4:3b pulled and chosen."""
    ollama.models = ["granite4:3b"]
    settings.save({"model": "granite4:3b"})
    return ollama


def pick(start, end):
    """Return a range reply as the model sends it."""
    return json.dumps({"start": start, "end": end})


def test_search_answers_with_its_source(run, ready, doc):
    """stdout is the answer, a blank line, then the file and the lines."""
    ready.replies = [pick(5, 9), "  Run the installer, then restart.\n"]
    code, out, err = run("search", doc, "How do I install it?")
    assert code == EXIT_OK
    assert out == f"Run the installer, then restart.\n\n{doc} lines 5-9\n"
    assert err == ""


def test_range_request_carries_the_schema(run, ready, doc):
    """The first chat holds the reply to the range schema, at temperature 0."""
    ready.replies = [pick(5, 9), "ok"]
    run("search", doc, "How do I install it?")
    first = ready.chats[0]
    assert first["model"] == "granite4:3b"
    assert first["format"] == cli_search.RANGE
    assert first["options"] == {"temperature": 0}
    assert first["stream"] is False
    prompt = first["messages"][0]["content"]
    assert prompt.startswith("Question: How do I install it?\n\n")
    assert prompt.endswith("L1-L12 # Guide\nL5-L9 ## Install\nL10-L12 ## Usage\n")


def test_answer_request_carries_exactly_the_lines(run, ready, doc):
    """The second chat holds the picked lines and nothing else of the file."""
    ready.replies = [pick(5, 8), "ok"]
    run("search", doc, "How do I install it?")
    second = ready.chats[1]
    assert "format" not in second
    prompt = second["messages"][0]["content"]
    assert prompt.endswith(
        "Text (lines 5-8):\n## Install\n\nRun the installer.\nThen restart."
    )
    assert "Intro line." not in prompt
    assert "Type the command." not in prompt


def test_both_bodies_are_the_probes(run, ready, doc):
    """Ollama gets the body md-ask sent before ollama-turn, key for key."""
    ready.replies = [pick(5, 8), "ok"]
    run("search", doc, "How do I install it?")
    first, second = ready.chats
    assert first == {
        "model": "granite4:3b",
        "messages": first["messages"],
        "stream": False,
        "options": {"temperature": 0},
        "format": cli_search.RANGE,
    }
    assert second == {
        "model": "granite4:3b",
        "messages": second["messages"],
        "stream": False,
        "options": {"temperature": 0},
    }
    assert [len(chat["messages"]) for chat in (first, second)] == [1, 1]
    assert {chat["messages"][0]["role"] for chat in (first, second)} == {"user"}


@pytest.mark.parametrize(
    "start, end, shown",
    [(0, 3, "1-3"), (-4, 2, "1-2"), (10, 99, "10-12"), (12, 12, "12-12")],
)
def test_range_is_clamped(run, ready, doc, start, end, shown):
    """A start below 1 or an end past the last line is pulled back inside."""
    ready.replies = [pick(start, end), "ok"]
    code, out, _err = run("search", doc, "q")
    assert code == EXIT_OK
    assert out.endswith(f"lines {shown}\n")


@pytest.mark.parametrize(
    "reply, message",
    [
        ("not json", "the model picked no usable line range: 'not json'"),
        ('{"start": 3}', "the model picked no usable line range"),
        ('{"start": "x", "end": 4}', "the model picked no usable line range"),
        ("[1, 2]", "the model picked no usable line range"),
        (
            pick(13, 20),
            "the model picked a range starting at line 13, past the file's 12 lines",
        ),
        (pick(9, 5), "the model picked a range that runs backwards"),
    ],
)
def test_unusable_range(run, ready, doc, reply, message):
    """A pick md-ask cannot use stops the search before the second chat."""
    ready.replies = [reply]
    code, out, err = run("search", doc, "q")
    assert code == EXIT_ERROR
    assert out == ""
    assert err.startswith(f"md-ask: {message}")
    assert len(ready.chats) == 1


def test_no_model_chosen(run, ollama, doc):
    """Before the first use, search says how to pick one."""
    ollama.models = ["granite4:3b"]
    code, _out, err = run("search", doc, "q")
    assert code == EXIT_ERROR
    assert err == "md-ask: no model chosen yet. Pick one: md-ask models --set MODEL\n"
    assert ollama.chats == []


def test_chosen_model_gone(run, ollama, doc):
    """A chosen model Ollama no longer has is a readiness error."""
    ollama.models = ["phi4-mini:3.8b"]
    settings.save({"model": "granite4:3b"})
    code, _out, err = run("search", doc, "q")
    assert code == EXIT_ERROR
    assert err == (
        "md-ask: Ollama no longer has 'granite4:3b'. "
        "Pull it again, or pick another: md-ask models --set MODEL\n"
    )
    assert ollama.chats == []


def test_ollama_down(run, doc):
    """With no Ollama, search names the address it tried."""
    settings.save({"model": "granite4:3b"})
    code, _out, err = run("search", doc, "q")
    assert code == EXIT_ERROR
    assert err.startswith("md-ask: cannot reach Ollama at http://127.0.0.1:")


def test_ollama_http_error_mid_search(run, ready, doc):
    """An HTTP error from the chat call is a runtime failure naming the status."""
    ready.replies = [(500, "model runner crashed")]
    code, _out, err = run("search", doc, "q")
    assert code == EXIT_ERROR
    assert err == (
        f"md-ask: Ollama at {ready.host} refused the chat: 500 model runner crashed\n"
    )


def test_model_that_cannot_chat(run, ready, doc):
    """Ollama's own words reach the user when the chosen model cannot chat."""
    ready.replies = [(400, '"all-minilm:latest" does not support chat')]
    code, out, err = run("search", doc, "q")
    assert code == EXIT_ERROR
    assert out == ""
    assert err == (
        f"md-ask: Ollama at {ready.host} refused the chat: "
        '400 "all-minilm:latest" does not support chat\n'
    )


def test_chat_reply_without_content(run, ready, doc):
    """A reply with no message content is a runtime failure."""
    ready.replies = [{"done": True}]
    code, _out, err = run("search", doc, "q")
    assert code == EXIT_ERROR
    assert err == "md-ask: ollama-turn sent a reply md-ask cannot read\n"


@pytest.mark.parametrize(
    "name, message", [("nope.md", "no such file"), (".", "not a file")]
)
def test_unreadable_file(run, ready, tmp_path, name, message):
    """md-outline's own message reaches the user, before any chat."""
    code, _out, err = run("search", str(tmp_path / name), "q")
    assert code == EXIT_ERROR
    assert message in err
    assert "Usage:" not in err
    assert ready.chats == []


def test_file_with_no_headings(run, ready, tmp_path):
    """A file with no outline leaves the model nothing to pick from."""
    path = tmp_path / "flat.md"
    path.write_text("just text\nno headings\n")
    code, _out, err = run("search", str(path), "q")
    assert code == EXIT_ERROR
    assert err == f"md-ask: {path} has no headings, so there is nothing to pick from\n"


def test_file_not_utf8(run, ready, tmp_path):
    """A byte that is never UTF-8 stops the search with md-outline's line, before any chat."""
    path = tmp_path / "bad.md"
    path.write_bytes(b"# Title \xff\n")
    code, out, err = run("search", str(path), "q")
    assert code == EXIT_ERROR
    assert out == ""
    assert err == f"md-ask: md-outline: {path} is not UTF-8 text (line 1)\n"
    assert ready.chats == []


def test_file_in_utf8_keeps_its_accents(run, ready, tmp_path):
    """UTF-8 text beyond ASCII reaches the model as it is in the file."""
    path = tmp_path / "cafe.md"
    path.write_text("# Caf\u00e9\n", encoding="utf-8")
    ready.replies = [pick(1, 1), "ok"]
    code, out, _err = run("search", str(path), "q")
    assert code == EXIT_OK
    assert out.endswith(f"{path} lines 1-1\n")
    assert "# Caf\u00e9" in ready.chats[0]["messages"][0]["content"]
    assert "# Caf\u00e9" in ready.chats[1]["messages"][0]["content"]


def test_search_only_reads(run, ready, doc):
    """The asked-about file keeps its bytes and its mtime."""
    before = (Path(doc).read_bytes(), os.stat(doc).st_mtime_ns)
    ready.replies = [pick(5, 9), "ok"]
    run("search", doc, "q")
    assert (Path(doc).read_bytes(), os.stat(doc).st_mtime_ns) == before


def test_command_not_on_path(run, ready, doc, monkeypatch, tmp_path):
    """md-outline or md-lines missing from PATH is a readiness error, before any chat.

    PATH holds ollama-turn alone, since the model list is read first.
    """
    (tmp_path / "ollama-turn").symlink_to(shutil.which("ollama-turn"))
    monkeypatch.setenv("PATH", str(tmp_path))
    code, _out, err = run("search", doc, "q")
    assert code == EXIT_ERROR
    assert err == "md-ask: search needs md-outline 0.2.2 or later: not on PATH\n"
    assert ready.chats == []


def test_failed_md_lines_relays_its_error_line(doc):
    """A failed md-lines run reaches the user as its error line, not its usage."""
    with pytest.raises(RuntimeFailure) as failure:
        tools.read_lines(doc, 99, 99)
    assert (
        str(failure.value) == "md-lines failed: md-lines: error: the file has 12 lines"
    )


@pytest.mark.parametrize(
    "name, old, needed",
    [
        ("md-outline", "0.2.1", "0.2.2"),
        ("md-lines", "0.1.0", "0.1.1"),
        ("ollama-turn", "0.0.9", "0.1.0"),
    ],
)
def test_command_too_old(stub, name, old, needed):
    """A command below its floor is a readiness error naming both versions."""
    stub(name, f"{name} {old}")
    with pytest.raises(ReadinessError) as refusal:
        tools.check_commands()
    assert str(refusal.value) == (
        f"search needs {name} {needed} or later: found {old}, too old"
    )


def test_command_version_unreadable(stub):
    """A version line md-ask cannot read is refused, not guessed at."""
    stub("md-lines", "md-lines dev")
    with pytest.raises(ReadinessError) as refusal:
        tools.check_commands()
    assert (
        str(refusal.value)
        == "search needs md-lines 0.1.1 or later: no readable version"
    )


def test_newer_command_passes(stub):
    """A command past its floor, a dev build included, is accepted."""
    stub("md-outline", "md-outline 0.10.0.dev1")
    tools.check_commands()


def test_search_refuses_an_old_command(run, ready, doc, stub):
    """A search with md-outline too old stops before any chat."""
    stub("md-outline", "md-outline 0.2.1")
    code, _out, err = run("search", doc, "q")
    assert code == EXIT_ERROR
    assert (
        err == "md-ask: search needs md-outline 0.2.2 or later: found 0.2.1, too old\n"
    )
    assert ready.chats == []
