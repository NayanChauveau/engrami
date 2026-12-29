# Engrami

**Your Anki deck is a Git repo. Push a fix, and every learner gets it in Anki, note by note.**

Free and open source · [engrami.app](https://engrami.app) ·
[Anki add-on](https://ankiweb.net/shared/info/33416300)

Engrami has four parts. All of them live in this repository, except the website:

- **The `engrami/1` format**: an open JSON format for a published deck edition
  ([spec](spec/engrami-1.md)).
- **The `engrami` CLI and Python library**: they check a deck against `engrami/1`.
- **The GitHub Action**: it runs the check in CI and can publish the deck to engrami.app.
- **The Anki add-on**: learners use it to follow a deck. Each new version arrives note by note,
  with no re-import, and review history is kept.

The website, [engrami.app](https://engrami.app), is in
[engrami-hub](https://github.com/NayanChauveau/engrami-hub).

## Quick start

**Authors:** start from [engrami-template](https://github.com/NayanChauveau/engrami-template).
Write your notes as YAML, push, and the Action checks the deck and publishes it. The full guide
is [Publish with GitHub](https://engrami.app/en/guide/publish-with-github).

**Learners:** install the [Anki add-on](https://ankiweb.net/shared/info/33416300), then paste the
address of a deck from [engrami.app](https://engrami.app) into it.

**Checking a deck by hand** (needs [uv](https://docs.astral.sh/uv/)):

```sh
uvx --from git+https://github.com/NayanChauveau/engrami@v0#subdirectory=cli engrami check dist
```

## Repository layout

| Folder | What it holds | License |
| --- | --- | --- |
| `spec/` | The `engrami/1` spec, its JSON Schema and examples | MIT |
| `cli/` | The `engrami` checker and Python library (standard library only) | MIT |
| `action/` | The composite GitHub Action ([README](action/README.md)) | MIT |
| `addon/` | The Anki add-on, with a vendored copy of the library | AGPL-3.0-or-later |
| `docs/` | Guides and past design notes | |

## Development

You need Python 3.13 and [uv](https://docs.astral.sh/uv/). `cli/` and `addon/` are separate
projects. In each one, run the same checks that CI runs:

```sh
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run basedpyright
```

The add-on keeps its own copy of the library. After you change `cli/src/`, refresh that copy
from `addon/` with `python scripts/vendor.py`. A test fails if you forget.
`python scripts/package.py` builds the `.ankiaddon` file.

## Contributing

1. Open an issue first for anything bigger than a small fix.
2. Branch from `main` and keep the change focused. Use
   [Conventional Commits](https://www.conventionalcommits.org/) (`fix(addon): …`, `docs: …`).
3. Make sure the checks above pass. If you change the format, update the spec, the schema and
   the examples.
4. Add a line to the [CHANGELOG](CHANGELOG.md) for any change users will notice, then open a
   pull request.

## Learn more

- [The `engrami/1` spec](spec/engrami-1.md), including "Writing your own compiler"
- [Publish to the Engrami hub from CI](docs/publish-to-the-hub.md)
- [CHANGELOG](CHANGELOG.md)

## License

`spec/`, `cli/` and `action/` are MIT (see `LICENSE-MIT`). `addon/` is AGPL-3.0-or-later
(see `addon/LICENSE`).
