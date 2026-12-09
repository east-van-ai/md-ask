# md-ask - ask a Markdown file a question, on a small local model

![CI](https://github.com/east-van-ai/md-ask/actions/workflows/ci.yaml/badge.svg)

Ask a question about a long Markdown file, and get the answer from a small
model running on your own Mac. The model never reads the whole file. It
reads the outline, picks one section, and answers from those lines alone.

## Why

A small local model has a small context. A 3B or 4B model on an 8GB Mac
cannot hold a 900-line design doc. It cannot plan a search through one
either. Hand it tools and ask it to find the answer, and it mostly makes
one call and stops.

So md-ask holds the plan, and the model makes one choice at a time:

1. md-ask runs md-outline on the file. Every heading comes back with the
   lines its section covers.
2. The model reads the outline and the question, and picks a line range.
   Its reply is held to a small JSON shape, a start and an end, so there
   is nothing to guess at.
3. md-lines reads those lines from the file.
4. The model answers from that text and nothing else.

Headings are the chunks, and the outline is the index. No embeddings, no
vector store, nothing to build before the first question.

In a trial of eight questions over two long docs, the best of four 3B to
4B models found the right section seven times out of eight. Its one miss
still answered right, since the section it picked covered the answer too.
Every wrong answer came from a wrong pick of lines. Given the right lines,
every model answered correctly.

## Use it

md-ask talks to Ollama, so Ollama runs first, with a model pulled:

```bash
ollama pull granite4:3b
```

Pick that model once, then ask away:

```bash
md-ask models
md-ask models --set granite4:3b
md-ask search docs/DESIGN.md "Why does the row id stay stable?"
```

`models` shows the models Ollama has on this machine, and `models --set`
picks one and remembers it. `search` asks one question about one file.

md-ask only reads. It never writes to the file it asks about, so it is
safe to point at anything.

## Install

It runs on the Python 3.9 a Mac ships with. It leans on three small
commands: md-outline for the outline, md-lines for the lines, and
ollama-turn for Ollama. Install all four as commands with uv, which fetches
the Python each one needs:

```bash
uv tool install md-outline
uv tool install git+https://github.com/east-van-ai/md-lines
uv tool install git+https://github.com/east-van-ai/ollama-turn
uv tool install git+https://github.com/east-van-ai/md-ask
```

## More documentation

Every command answers with its own page when typed alone, such as
`md-ask search`.

- [Design](docs/DESIGN.md): the model, the boundaries, and the reasons
- [Changelog](CHANGELOG.md): project history and releases

## Use of AI

Code and documentation are written in collaboration with remote and local AI; design
decisions, code review, semantic and auditory review, and final judgement stay human.

---

**East Van AI** · AI for the rest of us! · Vancouver, BC, Canada

[github.com/east-van-ai](https://github.com/east-van-ai) · <east-van-ai@proton.me>

Copyright (c) 2026 Go Nakamaru
