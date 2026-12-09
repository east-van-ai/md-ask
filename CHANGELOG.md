# Changelog

## [Unreleased]

## [0.2.0] - 2026-12-09

### Added

- `search` refuses md-outline below 0.2.2, md-lines below 0.1.1, and ollama-turn
  below 0.1.0.
- Bare `search` lists the three commands, each with its minimum and what it found.

### Changed

- `models` and `search` reach Ollama only through ollama-turn, and `search` runs
  md-outline and md-lines. All three must be on PATH. md-ask has no Python
  dependency.
- A failed model turn reports ollama-turn's own message, such as `Ollama at ...
  refused the chat: 500 ...`.
- `search` still refuses a file that is not UTF-8, and now names the first bad line.

## [0.1.0] - 2026-12-07

### Added

- `search FILE QUESTION` answers from the line range the model picks from the file's
  outline, then prints that range.
- Bare `models` prints its page, then the models Ollama has pulled, the chosen one
  marked with `*`.
- `models --set MODEL` checks the model against Ollama and saves it in the settings
  file.
- `version` and `--version` print the installed version.
- Runs on Python 3.9, the `/usr/bin/python3` a Mac ships with.
