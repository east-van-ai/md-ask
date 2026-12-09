# md-ask design

md-ask answers one question about one long Markdown file with a small local
model. This document holds the decisions under that, and the reasons.

## The model

The host holds the plan. The model makes one choice per call.

1. md-ask runs md-outline on the file. Each heading comes back with the line
   range its section covers.
2. The model reads the outline and the question, and picks a line range.
3. md-lines reads those lines from the file.
4. The model answers from those lines alone.

A 3B or 4B model handed tools mostly makes one call and stops. It does not
plan a search. So md-ask never offers it tools. Each call asks for one
decision, and the code carries the sequence.

**Headings are the chunks, and the outline is the index.** No embeddings
and no vector store. A Markdown file already says where its sections begin
and end, and the author chose those boundaries for a reader. Nothing is
built before the first question, and nothing goes stale when the file
changes.

**The range comes back as schema-held JSON,** through Ollama's `format`
field: an object with an integer `start` and an integer `end`. Ollama
constrains the reply to that shape, so there is nothing to parse loosely.
Tool calling was the alternative. It asks a small model for more than it
reliably does.

**One range per question.** An answer spread over two distant sections
gets only the part in the range the model picks. That limit is accepted,
since one choice per call is what a small model does well.

**A pick that overshoots is clamped, and one that misses is refused.** A
start below line 1 or an end past the last line is pulled back inside the
file, since the intent is plain. A reply that is not a range, a start past
the end, or a range that runs backwards stops the search. There is no
retry: at temperature 0, the same prompt gives the same guess.

**A file with no headings is refused.** Its outline is empty, so the model
has nothing to pick from.

**The answer comes first, then the lines it came from,** as the file name
and the range. A small model can answer from the wrong lines and still
sound right, and the range lets a reader check the answer against the
file.

**A model that cannot chat is Ollama's to report.** An embedding model
such as all-minilm can be chosen, and the first chat fails with Ollama's
own message, `does not support chat`. Checking capabilities up front would
ask Ollama for more than this one case needs.

## Evidence

In a probe of eight questions over two long design docs, granite4:3b picked
the right range seven times out of eight. Its miss still answered right,
because the section it picked also named the answer. Across the four
Ollama models tried, every wrong answer came from a wrong range. So the
pick is where most of the accuracy is won or lost, and the probe's prompts
carry over word for word.

Apple's on-device model breaks the pattern once. Given the right lines, it
misread a table and answered wrong. The pick still decides most of its
score, but the answer step is not free for every model.

Eight questions over two documents is thin. A file with flat or very deep
headings may score worse.

## Boundaries

- **md-ask only reads.** It never writes to the file it asks about, so it
  is safe to point at anything. The one file it writes is its own settings
  file, and only `models --set` writes it.
- **Ollama is the only engine.**
- **Ollama is at `http://localhost:11434`,** where it listens out of the
  box. `OLLAMA_HOST` moves it, as it moves Ollama's own command. ollama-turn
  reads it, and md-ask holds no address of its own. The address is never a
  setting, so md-ask and Ollama cannot disagree about where Ollama is.
- **Python 3.9, the `/usr/bin/python3` a Mac ships with.** md-ask runs
  where a small model runs, on an ordinary Mac. The standard library
  covers JSON, processes, and the command line.
- **Three commands: md-outline, md-lines, and ollama-turn.** md-ask runs
  them on PATH and imports none, so it has no Python dependency.
  ollama-turn speaks to Ollama, for the model list and both turns of a
  search. It runs on its own Python, so md-ask's floor stays at 3.9. Each
  tool is used the way a person uses it, and a missing one is named before
  the first chat.
- **Each command has a minimum version.** md-ask reads `--version` before a
  search and refuses one that is older. A minimum is the first release with
  behaviour md-ask relies on, such as md-outline and md-lines refusing a
  file that is not UTF-8. An older install still runs, and that refusal
  would quietly go. The bare `search` page lists all three, each with its
  minimum and what md-ask found, so the state is visible before a search.
- **The outline is a contract in md-outline.** md-ask relies on it without
  parsing around it. A section runs to the file's last line when no heading
  follows, so the largest end in the outline is the line count. A pick is
  clamped to it, and md-lines reads the same lines md-outline numbered.

## Settings

`models --set` saves the chosen model in `~/.config/md-ask/config.json`.
`XDG_CONFIG_HOME` moves it, as it moves other tools' settings.

- **JSON, because Python 3.9 has no TOML reader,** and no Python version
  has a TOML writer.
- **An object, not a bare name:** `{"model": "granite4:3b"}`. A later key,
  such as an engine, fits without a format change.
- **`~/.config`, not `~/Library/Application Support`.** The space in the
  Mac path makes it awkward to read or edit from a shell.
- **`--set` checks the name against Ollama's models before saving.** A
  typo fails there, not at the next search, and the error lists the names
  Ollama has, so the right one is a copy away. A name with no tag means its
  `:latest`, as Ollama reads it.
- **Keys md-ask does not know survive a save,** so a later version's
  settings outlive a `--set` from an older one.
- **The write goes through a temporary file renamed into place.** A crash
  mid-write never leaves half a file.

## The command line

md-ask follows the house command-line style shared by the East Van AI
tools, with two departures.

- **Pages close on an `arguments:` heading,** where the house style says
  `paths:`. `FILE` is a path, and `QUESTION` is not.
- **The `models` page ends with a live listing.** Typed alone, `models`
  prints its page, then what Ollama has under `on this machine:`, the
  chosen model marked with `*`. Someone who types the word wants two
  answers: what can be picked, and how to pick it. One screen gives both.
  A `--list` flag would make the common question a round trip.

The page is documentation, so it never fails. Ollama down, nothing
pulled, or a broken settings file is one line in the listing's spot, and
the page still exits 0. The model-list call times out after 3 seconds, so
a silent Ollama holds the page only briefly.

### Exit codes

- **0:** success, and documentation. The `models` page exits 0 whatever
  Ollama's state.
- **1:** md-ask's own error. An argument is missing or stray, a command
  md-ask runs is missing or older than its minimum, Ollama is not
  reachable when a command needs it, the model to set is not one Ollama
  has, no model is chosen or Ollama no longer has it, the settings file
  cannot be read or written, the file cannot be read or has no headings,
  the model cannot chat, or the model picked a line range md-ask cannot
  use.
- **2:** argparse's own error. An unknown command, an unknown option, or a
  bad value.

## Use of AI

Both the use of AI and its disclosure are deliberate. Code and documentation in
this project are written in collaboration with Artificial Intelligence (AI). The
division of labour: the AI explores, challenges assumptions and edge cases, and
drafts; the human initiates, drafts the designs, explores alongside the AI,
reviews every change, and decides what gets committed.

---

**East Van AI** · AI for the rest of us! · Vancouver, BC, Canada

[github.com/east-van-ai](https://github.com/east-van-ai) · <east-van-ai@proton.me>

Copyright (c) 2026 Go Nakamaru
