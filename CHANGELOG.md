# Changelog

## [Unreleased]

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
