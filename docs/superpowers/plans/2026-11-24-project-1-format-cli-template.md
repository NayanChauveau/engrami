# Project 1 — deckdock/1 format, `deckdock` CLI and template repo: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** deliver the spec of the compiled `deckdock/1` format, the `deckdock` Python CLI (`init`, `validate`, `build`, `check`), the GitHub Action that wraps it and the `deckdock-template` repo. Cards are written in YAML, and CI validates them then produces `dist/<edition>/deck.json` + `media/`.

**Architecture:**
- Monorepo `~/Documents/projets-perso/deckdock`, with the CLI in `cli/` (package `deckdock`, `src/` layout).
- The `deckdock.format` module (checking of the compiled format) and `deckdock.guid` use **only the standard library**, so that they can later be bundled into the Anki add-on. Pydantic is used only for the source YAML models.
- The template repo `~/Documents/projets-perso/deckdock-template` is the exact output of `deckdock init`. Its workflow calls the monorepo's Action, which installs the CLI from the same Git ref: no need for PyPI for the MVP.

**Tech Stack:** Python ≥ 3.13, uv, pydantic ≥ 2.9, PyYAML ≥ 6.0.2, markdown-it-py ≥ 3.0, pytest, jsonschema (dev only), ruff, basedpyright, GitHub Actions (composite action).

**Spec:** `docs/superpowers/specs/2026-11-24-deckdock-mvp-design.md`, sections 4 and 5. Implementers read the spec **and** this plan.

**Outside this plan:**
- **Migration of the three existing decks (§5.5).** It touches three other repos and will get a separate plan, once this plan is delivered. It will consume `deckdock.format` and `deckdock check`.
- `deckdock push`, which belongs to project 2.

## Global Constraints

- **Value of `format`:** `"deckdock/1"`, exactly.
- **One file per edition:** `dist/<edition>/deck.json` + `dist/<edition>/media/<filename>`.
- **Top-level keys of `deck.json`:** exactly `format`, `deck`, `notetypes`, `notes`, `media`. Any unknown key, at any object level, makes `check` fail.
- **Fields of the compiled format:** already-rendered HTML. Subdeck: `::` path relative to the root, `""` meaning the root.
- **GUID uniqueness:** within a file only. `deck.language` is a non-empty list of BCP-47 codes.
- **Optional fields:** `deck.anki_id`, `notetypes[].anki_id` (integers > 0), `deck.options` (`new_per_day`, `reviews_per_day`, integers ≥ 0), `deck.description`, `deck.homepage`, `deck.license`, `deck.generator`.
- **v1 limits:** 50,000 notes per edition, 10 MB (10,485,760 bytes) per media file, 500 MB (524,288,000 bytes) of media per edition.
- **`deck.version`:** value of the `DECKDOCK_VERSION` environment variable, or `"dev"` if it is absent. It is the only non-deterministic field of the build.
- **Card id:** regex `^[a-z0-9]+(?:-[a-z0-9]+)*$`, unique across the whole project. Deck id: same regex.
- **YAML card types:** `basic`, `reversed`, `cloze`, `mcq`. `status: draft` excludes the card from the build.
- **Written JSON:** UTF-8, `ensure_ascii=False`, `indent=2`, keys in insertion order, final newline.
- **Error format:** `<path>:<line>: <message>`, or `<path>: <message>` without a line. Exit code 1 on error, 0 otherwise. Never a traceback for a user error.
- **Hosting:** `NayanChauveau/deckdock`, `NayanChauveau/deckdock-template`. Action: `uses: NayanChauveau/deckdock/action@v1`.
- **Licenses:**
  - `spec/`, `cli/` and `action/`: MIT;
  - `hub/` and `addon/`: AGPL-3.0-or-later (folders created later);
  - template repo: MIT for the tooling, CC0-1.0 for the sample content.
- **Commands:** all from `cli/`: `uv run pytest`, `uv run ruff check .`, `uv run basedpyright`.

## Review Focus

1. **Invalid YAML file or one with an unexpected shape** (syntax error, list instead of a mapping, `cards:` missing): error `file:line: …`, without a traceback. Tested in Task 4.
2. **Same card id in two files:** an error that cites both locations. Tested in Task 4.
3. **Accents and special HTML characters** (`é`, `<`, `&`, `’`): text kept identical in `deck.json`, written in UTF-8 without `\u` escaping. Tested in Task 7.
4. **Image outside `media/`, missing, or whose name contains spaces:** error at `validate` for the first two cases; the name with spaces is accepted and correctly referenced. Tested in Tasks 4 and 5.
5. **Card present in only one language, or edition with no cards at all:** the card is omitted from the other edition; an empty edition makes the build fail with `edition '<code>' has no cards`. Tested in Task 7.

---

## File Structure

```
deckdock/
  README.md                                  # overview of the monorepo
  LICENSE-MIT                                # spec/, cli/, action/
  .gitignore
  .github/workflows/cli.yml                  # lint + types + tests + e2e of the Action
  spec/
    deckdock-1.md                            # readable spec of the compiled format
    deckdock-1.schema.json                   # JSON Schema (written by hand)
    deckdock-source-1.schema.json            # JSON Schema of the source YAML (generated from pydantic, committed)
    examples/valid/*.json, examples/invalid/*.json
  action/action.yml                          # composite action
  cli/
    pyproject.toml
    src/deckdock/
      __init__.py                            # __version__ = "0.1.0"
      issues.py                              # Issue + error format
      guid.py                                # guid_for, card_guid (stdlib)
      format/__init__.py                     # re-exports check_deck, check_dist, FORMAT, limits
      format/check.py                        # checking of the compiled format (stdlib)
      source/models.py                       # pydantic models of the source YAML
      source/load.py                         # YAML reading with line numbers
      source/validate.py                     # business rules of the sources
      build/markdown.py                      # Markdown → HTML + media rewriting
      build/notetypes.py                     # the 4 notetypes + translated labels
      build/notetypes/*.html, *.css, *.js    # template files (package data)
      build/builder.py                       # sources → compiled dict per edition → dist/
      scaffold/                              # files of the Hello World project (package data)
      init.py                                # deckdock init
      cli.py                                 # argparse, entry point
    tests/
      conftest.py                            # fixture make_project(tmp_path, files: dict[str, str|bytes])
      test_*.py
deckdock-template/                           # output of `deckdock init`, committed
```

---

### Task 1: monorepo skeleton and minimal CLI

**Files:**
- Create: `README.md`, `LICENSE-MIT`, `.gitignore`, `.github/workflows/cli.yml`, `cli/pyproject.toml`, `cli/src/deckdock/__init__.py`, `cli/src/deckdock/cli.py`, `cli/src/deckdock/issues.py`
- Test: `cli/tests/test_cli.py`, `cli/tests/test_issues.py`

**Interfaces:**
- Produces:
  - `deckdock.__version__: str = "0.1.0"`;
  - `deckdock.cli.main(argv: list[str] | None = None) -> int`;
  - script `deckdock = "deckdock.cli:main"`;
  - `@dataclass(frozen=True) class Issue(path: str, message: str, line: int | None = None)`, whose `__str__` produces the format from the Global Constraints;
  - `print_issues(issues: list[Issue]) -> int`, which writes to stderr and returns 1 if there are issues, 0 otherwise.

- [ ] **Step 1: write the failing tests**

```python
# cli/tests/test_cli.py
from deckdock import __version__
from deckdock.cli import main

def test_version_flag(capsys):
    assert main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == f"deckdock {__version__}"

def test_unknown_command_exits_2():
    import pytest
    with pytest.raises(SystemExit) as exc:
        main(["frobnicate"])
    assert exc.value.code == 2

# cli/tests/test_issues.py
from deckdock.issues import Issue, print_issues

def test_issue_format_with_and_without_line():
    assert str(Issue("cards/a.yaml", "boom", 12)) == "cards/a.yaml:12: boom"
    assert str(Issue("deckdock.yaml", "boom")) == "deckdock.yaml: boom"

def test_print_issues_returns_exit_code(capsys):
    assert print_issues([]) == 0
    assert print_issues([Issue("a", "b", 1)]) == 1
    assert "a:1: b" in capsys.readouterr().err
```

- [ ] **Step 2: run the tests and check that they fail**

Run: `cd cli && uv run pytest -q`. Expected: failure at import (`ModuleNotFoundError: deckdock`).

- [ ] **Step 3: implement**
  - **`pyproject.toml`:**
    - project `deckdock` 0.1.0, MIT license, `requires-python = ">=3.13"`;
    - dependencies `pydantic>=2.9`, `pyyaml>=6.0.2`, `markdown-it-py>=3.0`;
    - dev group `pytest`, `jsonschema`, `ruff`, `basedpyright`;
    - hatchling build, package data `build/notetypes/*` and `scaffold/**`;
    - `[tool.pytest.ini_options] testpaths = ["tests"]`.
  - **`main`:** argparse with `--version` and empty subcommands (`init`, `validate`, `build`, `check`), filled in by the following tasks.
  - **`.gitignore`:** `.venv/`, `__pycache__/`, `dist/`, `*.egg-info/`.
  - **`README.md`:** a paragraph about the project, the folder layout, and a link to the spec.
- [ ] **Step 4: write the CI** `.github/workflows/cli.yml`
  - trigger: `push` and `pull_request` with `paths: [cli/**, spec/**, action/**, .github/workflows/cli.yml]`;
  - `test` job: `astral-sh/setup-uv`, then `uv run ruff check .`, `uv run basedpyright` and `uv run pytest -q` in `cli/`. The `e2e` job will be added in Task 9.
- [ ] **Step 5: run the tests and check that they pass.** `cd cli && uv run pytest -q && uv run ruff check . && uv run basedpyright`: all PASS.
- [ ] **Step 6: commit.** `git add -A && git commit -m "chore: scaffold deckdock monorepo and CLI entry point"`

---

### Task 2: deterministic GUIDs

**Files:**
- Create: `cli/src/deckdock/guid.py`
- Test: `cli/tests/test_guid.py`

**Interfaces:**
- Produces:
  - `guid_for(*values: str) -> str`, compatible with `genanki.guid_for`;
  - `card_guid(deck_id: str, card_id: str, edition: str) -> str`, which equals `guid_for("deckdock", deck_id, card_id, edition)`.

- [ ] **Step 1: write the failing test**

```python
from deckdock.guid import card_guid, guid_for

def test_pinned_vectors():
    assert card_guid("hello-deck", "hello-001", "fr") == "x^#+V>S%em"
    assert card_guid("hello-deck", "hello-001", "en") == "kCwaq3>(Jd"

def test_guid_is_deterministic_and_anki_safe():
    g = guid_for("a", "b")
    assert g == guid_for("a", "b") and g != guid_for("a", "c")
    assert g and not any(ch.isspace() or ch in "\"'\\" for ch in g)
```

- [ ] **Step 2: run and check the failure.** `uv run pytest tests/test_guid.py -q`: FAIL (import).
- [ ] **Step 3: implement.** It is genanki's algorithm, to be reproduced exactly:

```python
import hashlib, string
_TABLE = string.ascii_letters + string.digits + "!#$%&()*+,-./:;<=>?@[]^_`{|}~"  # 91 characters

def guid_for(*values: str) -> str:
    digest = hashlib.sha256("__".join(values).encode("utf-8")).digest()[:8]
    number = int.from_bytes(digest, "big")
    out = []
    while number > 0:
        number, rest = divmod(number, len(_TABLE))
        out.append(_TABLE[rest])
    return "".join(reversed(out))
```

- [ ] **Step 4: run and check the success.** PASS.
- [ ] **Step 5: commit.** `git commit -am "feat: deterministic Anki GUIDs"` (add the new files with `git add`).

---

### Task 3: checker of the compiled format, spec, schema and `deckdock check`

**Files:**
- Create: `cli/src/deckdock/format/__init__.py`, `cli/src/deckdock/format/check.py`, `spec/deckdock-1.md`, `spec/deckdock-1.schema.json`, `spec/examples/valid/minimal.json`, `spec/examples/valid/full.json`, one file per invalid case under `spec/examples/invalid/`
- Modify: `cli/src/deckdock/cli.py` (`check` subcommand)
- Test: `cli/tests/test_format_check.py`, `cli/tests/test_spec_examples.py`

**Interfaces:**
- Consumes: `Issue` (Task 1).
- Produces:
  - `FORMAT = "deckdock/1"`, `MAX_NOTES = 50_000`, `MAX_MEDIA_BYTES = 10_485_760`, `MAX_TOTAL_MEDIA_BYTES = 524_288_000`;
  - `check_deck(data: object, *, path: str = "deck.json") -> list[Issue]`, for the structure only, without disk access;
  - `check_dist(dist_dir: Path) -> list[Issue]`, which checks each `<dist>/<edition>/deck.json`: structure, media on disk (presence, size, sha256), files listed and present, references;
  - CLI: `deckdock check [DIST]` (default `dist`) prints the issues and returns the exit code.

**Rules to implement** (each rule matches an invalid example and a test):
- **Keys.**
  - Top level: exactly the five keys, with `format == "deckdock/1"`.
  - `deck`, notetype, template, note and media objects: required keys present, unknown keys rejected.
  - `deck` requires `id`, `edition`, `name`, `language` and `version`.
- **`deck`.**
  - `id` matches the id regex. `edition` is non-empty and without `/`.
  - `language` is a non-empty list of strings.
  - `anki_id` is an integer > 0. `options` contains only `new_per_day` and `reviews_per_day`, integers ≥ 0.
- **Notetypes.**
  - `id` unique. `kind` is `standard` or `cloze`.
  - `fields` is non-empty, its names unique and non-empty.
  - `templates` is non-empty, and a `cloze` notetype has exactly one.
  - `name`, `front`, `back` and `css` are strings. `anki_id` is an integer > 0 if present.
- **Notes.**
  - `guid` non-empty and unique within the file. `notetype` exists.
  - The set of keys of `fields` equals that of the notetype's fields, and the values are strings.
  - `tags` is a list of non-empty strings without spaces.
  - `deck` is `""` or non-empty segments separated by `::`.
  - At most `MAX_NOTES` notes.
- **Media.**
  - `filename` non-empty, without `/`, without `\`, different from `.` and `..`, and unique.
  - `sha256` contains 64 lowercase hexadecimal characters. `size` is an integer ≥ 0, at most `MAX_MEDIA_BYTES`, and the total is at most `MAX_TOTAL_MEDIA_BYTES`.
- **References** (`check_dist` only): any name found in the fields, the templates or the CSS by the patterns `src="X"`, `src='X'`, `[sound:X]` and `url(X)` (quotes optional) must be listed, provided X contains neither `://` nor `/` and does not start with `data:`. A file in `media/` missing from the list, or the reverse, is an error.
- **Messages.** They cite the JSON path, for example `deck.json: notes[3].fields: missing field 'Back'`.

- [ ] **Step 1: write the failing tests**

```python
# cli/tests/test_spec_examples.py
import json, pathlib, pytest, jsonschema
from deckdock.format import check_deck
SPEC = pathlib.Path(__file__).parents[2] / "spec"
SCHEMA = json.loads((SPEC / "deckdock-1.schema.json").read_text())

@pytest.mark.parametrize("p", sorted((SPEC / "examples/valid").glob("*.json")), ids=lambda p: p.name)
def test_valid_examples_pass_checker_and_schema(p):
    data = json.loads(p.read_text())
    assert check_deck(data) == []
    jsonschema.validate(data, SCHEMA)

@pytest.mark.parametrize("p", sorted((SPEC / "examples/invalid").glob("*.json")), ids=lambda p: p.name)
def test_invalid_examples_fail_checker(p):
    assert check_deck(json.loads(p.read_text())) != []
```

The rest goes in `test_format_check.py`. Each test starts from the dict of `valid/minimal.json`, modifies it and checks that a message contains the given fragment:
  - `test_unknown_top_level_key` → `unknown key 'extra'`;
  - `test_wrong_format_version` → `format must be 'deckdock/1'`;
  - `test_duplicate_guid` → `duplicate guid`;
  - `test_note_fields_must_match_notetype` → `missing field 'Back'` and `unknown field 'Verso'`;
  - `test_cloze_notetype_has_one_template` → `exactly one template`;
  - `test_language_must_be_non_empty_list` → `language`;
  - `test_options_keys_and_values` → `options`;
  - `test_deck_path_segments` (`"A::::B"`) → `deck path`;
  - `test_media_filename_with_slash` → `filename`;
  - `test_too_many_notes` (monkeypatch of `MAX_NOTES` to 1) → `too many notes`;
  - `test_check_dist_media_sha_mismatch` (tmp_path) → `sha256 mismatch`;
  - `test_check_dist_unlisted_and_missing_media` → `not listed` and `missing file`;
  - `test_check_dist_unlisted_reference` (`<img src="x.png">` without a media entry) → `references unlisted media 'x.png'`;
  - `test_external_and_data_urls_ignored` (`src="https://…"`, `src="data:…"`) → no issue;
  - `test_cli_check_exit_codes`: `main(["check", str(dist)])` returns 0 on a valid dist and 1 on an invalid dist.

- [ ] **Step 2: run and check the failure.** `uv run pytest tests/test_format_check.py tests/test_spec_examples.py -q`: FAIL.
- [ ] **Step 3: write the examples and the schema.**
  - `minimal.json`: one `basic` notetype (fields `Front`, `Back`), one note, no media.
  - `full.json`: the four types, subdecks, `anki_id`, `options`, one media file.
  - `deckdock-1.schema.json`: JSON Schema 2020-12 that encodes the **structural** rules above (keys, types, `additionalProperties: false`, regex). The cross rules (uniqueness, field matching, references) remain the job of `check_deck`, and the spec says so.
- [ ] **Step 4: implement `check_deck`, `check_dist` and the `check` subcommand** (stdlib only, no import of pydantic or yaml in `deckdock.format` and `deckdock.guid`).
- [ ] **Step 5: write `spec/deckdock-1.md`.** Folder structure, table of each object and each key (type, required or not, rule), identity and uniqueness, media and references, limits, compatibility (`deckdock/1` then `deckdock/2`), example. Content taken from §5.1 of the design spec and the rules above.
- [ ] **Step 6: run and check the success.** `uv run pytest -q`: PASS. Add the safeguard test `test_format_module_is_stdlib_only`: walk the AST of `format/*.py` and `guid.py`, and check that no import starts with `pydantic`, `yaml` or `markdown_it`.
- [ ] **Step 7: commit.** `git add -A && git commit -m "feat: deckdock/1 format spec, schema and checker"`

---

### Task 4: source YAML models, loading and `deckdock validate`

**Files:**
- Create: `cli/src/deckdock/source/{__init__,models,load,validate}.py`, `spec/deckdock-source-1.schema.json`
- Modify: `cli/src/deckdock/cli.py` (`validate` subcommand)
- Test: `cli/tests/conftest.py`, `cli/tests/test_source_load.py`, `cli/tests/test_validate.py`

**Interfaces:**
- Consumes: `Issue`, `print_issues` (Task 1).
- Produces:
  - `class ProjectConfig(BaseModel)` with:
    - `id: str`;
    - `name: str | dict[str, str]`, `description: str | dict[str, str] | None`;
    - `editions: list[str]` (at least one, unique codes);
    - `license: str | None`, `homepage: str | None`, `options: DeckOptions | None`.
  - `class Card(BaseModel)` with:
    - `id: str`, `type: Literal["basic","reversed","cloze","mcq"]`;
    - `deck: str = ""`, `tags: list[str] = []`, `status: Literal["draft","reviewed"] = "reviewed"`;
    - content that is either **direct** (identical for all editions), or **per edition** (key = edition code).
  - Content per type:
    - `basic` and `reversed`: `front: str`, `back: str`;
    - `cloze`: `text: str`, `extra: str = ""`;
    - `mcq`: `question: str`, `choices: list[Choice]` (`text: str`, `correct: bool = False`), `explanation: str = ""`.
  - All models have `extra="forbid"`, except `Card`. Its unknown keys are treated as per-edition blocks: a `model_validator(mode="before")` validator moves them into `editions: dict[str, Content]`, validated against the content model of the `type`. The direct content fields are grouped in `direct: Content | None`.
  - `@dataclass(frozen=True) class LoadedCard(card: Card, path: str, line: int)`.
  - `@dataclass(frozen=True) class Project(root: Path, config: ProjectConfig, cards: list[LoadedCard])`.
  - `load_project(root: Path) -> tuple[Project | None, list[Issue]]` reads `deckdock.yaml` and `cards/**/*.yaml` and `*.yml`, sorted by relative path.
  - `validate_project(project: Project) -> list[Issue]`.
  - `Card.content_for(edition: str) -> BasicContent | ClozeContent | McqContent | None` returns the direct content or the edition's block, `None` if it is absent.
  - CLI: `deckdock validate [ROOT]` (default `.`).
  - Fixture `make_project(files: dict[str, str | bytes]) -> Path`, which writes the files into `tmp_path`. It provides a minimal valid `deckdock.yaml` by default (`id: test-deck`, `name: Test`, `editions: [fr, en]`) if the key is absent.

**Rules of `validate_project`** (message → test):
- card ids matching the regex → `invalid card id`;
- duplicate id → `duplicate card id 'x' (also at cards/a.yaml:3)`;
- language key that is not a declared edition → `unknown edition 'de'`;
- card with no content for any edition → `no content for any edition`;
- mix of direct and per-edition content → `mix of direct and per-edition content` (to be rejected in the model);
- cloze without `{{cN::…}}` → `cloze text has no deletion`;
- MCQ with fewer than 2 choices or a number of correct answers other than 1 → `exactly one correct choice`;
- Markdown image or local `src=` not starting with `media/` → `media must live in media/`;
- missing media file → `missing media file 'media/x.png'`;
- empty subdeck segment → `deck path`;
- `name` or `description` as a dict without a value for each edition → `missing name for edition 'en'`.

**Loading:**
- Use `yaml.compose` to get the line (1-based) of each element of `cards`, then `yaml.safe_load` for the values.
- YAML syntax error → `Issue(path, "invalid YAML: <problem>", line)`.
- Root that is not a mapping, or `cards` missing or not a list → issue with line.
- Pydantic errors → one issue per error, with the card's line and the field path (`hello-001.fr.front: Field required`).

- [ ] **Step 1: write the failing tests.** One test per rule above, plus the following loading tests:

```python
def test_yaml_syntax_error_reports_file_and_line(make_project):
    root = make_project({"cards/a.yaml": "cards:\n  - id: a\n    type: [basic\n"})
    project, issues = load_project(root)
    assert project is None and str(issues[0]).startswith("cards/a.yaml:3: invalid YAML")

def test_card_line_numbers(make_project):
    root = make_project({"cards/a.yaml": "cards:\n  - id: a-1\n    type: basic\n    front: x\n    back: y\n\n  - id: a-2\n    type: basic\n    front: x\n    back: y\n"})
    project, _ = load_project(root)
    assert [c.line for c in project.cards] == [2, 7]

def test_non_mapping_root(make_project):
    root = make_project({"cards/a.yaml": "- 1\n- 2\n"})
    _, issues = load_project(root)
    assert "cards/a.yaml:1:" in str(issues[0])

def test_duplicate_id_across_files_names_both(make_project): ...
def test_cli_validate_exit_codes(make_project): ...   # 0 on a valid project, 1 with the expected stderr output
```

- [ ] **Step 2: run and check the failure.** FAIL.
- [ ] **Step 3: implement** the models, `load_project`, `validate_project` and the subcommand.
- [ ] **Step 4: generate the source schema.** A test `test_source_schema_up_to_date` compares `spec/deckdock-source-1.schema.json` with the output of `deckdock.source.models.source_json_schema() -> dict`. This schema brings together `ProjectConfig` and a card file `{cards: list[Card]}` under `$defs`. Write the file once with `uv run python -c "…"`, so that the test passes.
- [ ] **Step 5: run and check the success.** `uv run pytest -q`: PASS.
- [ ] **Step 6: commit.** `git add -A && git commit -m "feat: source YAML models and deckdock validate"`

---

### Task 5: Markdown rendering and media rewriting

**Files:**
- Create: `cli/src/deckdock/build/__init__.py`, `cli/src/deckdock/build/markdown.py`
- Test: `cli/tests/test_markdown.py`

**Interfaces:**
- Produces: `render(text: str) -> tuple[str, set[str]]`, which returns the HTML and the set of referenced `media/…` files (paths relative to the root, for example `"media/a b.png"`).
  - Rendering with `MarkdownIt("commonmark", {"html": True})`.
  - If the output is exactly one paragraph, the enclosing `<p>…</p>` is removed.
  - Image `src` values that start with `media/` are rewritten to the bare filename.
  - The text is never modified in any other way.

- [ ] **Step 1: write the failing tests**

```python
from deckdock.build.markdown import render

def test_single_paragraph_is_unwrapped():
    assert render("**Hello**") == ("<strong>Hello</strong>", set())

def test_multi_paragraph_kept():
    assert render("a\n\nb")[0] == "<p>a</p>\n<p>b</p>"

def test_image_rewritten_to_basename_and_collected():
    html, media = render("![carte](media/carte%20bordeaux.png)")
    assert 'src="carte bordeaux.png"' in html and media == {"media/carte bordeaux.png"}

def test_inline_html_img_rewritten():
    html, media = render('<img src="media/x.png">')
    assert 'src="x.png"' in html and media == {"media/x.png"}

def test_cloze_and_accents_survive():
    assert render("La {{c1::Côte-d’Or}} & <b>Beaune</b>")[0] == "La {{c1::Côte-d’Or}} &amp; <b>Beaune</b>"
```

  If markdown-it escapes `&` differently from what the last test expects, align the test with the actual CommonMark behavior (`&amp;`) and keep the assertion on the accents and the cloze.
- [ ] **Step 2: run and check the failure.** FAIL.
- [ ] **Step 3: implement `render`.** Rewrite images through a markdown-it render rule for `image`, and raw HTML `<img src>` through a regex on `src=["']media/([^"']+)["']`. Decode the `%20` in Markdown URLs with `urllib.parse.unquote`.
- [ ] **Step 4: run and check the success.** PASS.
- [ ] **Step 5: commit.** `git add -A && git commit -m "feat: markdown rendering with media rewriting"`

---

### Task 6: the four DeckDock notetypes

**Files:**
- Create: `cli/src/deckdock/build/notetypes.py`, `cli/src/deckdock/build/notetypes/{base.css,basic.front.html,basic.back.html,reversed.front2.html,reversed.back2.html,cloze.front.html,cloze.back.html,mcq.front.html,mcq.back.html,mcq.js}`
- Test: `cli/tests/test_notetypes.py`

**Interfaces:**
- Produces: `notetype_for(card_type: str, edition: str) -> dict`, which returns a notetype in the compiled format (`id`, `name`, `kind`, `fields`, `templates`, `css`, without `anki_id`).

| type | `id` | `name` | `kind` | `fields` | templates |
|---|---|---|---|---|---|
| basic | `basic` | `DeckDock Basic` | standard | `Front`, `Back` | 1 |
| reversed | `reversed` | `DeckDock Basic (and reversed)` | standard | `Front`, `Back` | 2 |
| cloze | `cloze` | `DeckDock Cloze` | cloze | `Text`, `Extra` | 1 |
| mcq | `mcq` | `DeckDock MCQ` | standard | `Question`, `Choices`, `Explanation` | 1 |

- **MCQ `Choices` field:** HTML produced by the builder, of the form `<ol class="dd-choices"><li data-correct="1">…</li><li>…</li></ol>`. `mcq.js` is included on both sides.
  - **Front:** shuffles the `li` with an order stored in `sessionStorage` under the key `deckdock-mcq:<question text>`.
  - **Back:** reapplies the same order and adds the `dd-correct` class to the correct answer.
  - If `sessionStorage` is unavailable, the original order is kept (mobile).
- **Translated labels** via a dict `LABELS = {"en": {"explanation": "Explanation"}, "fr": {"explanation": "Explication"}}`, falling back to `en` for any other language. They are injected into the HTML at `notetype_for` time.
- **Shared CSS:** plain, with dark mode via `.nightMode`.

- [ ] **Step 1: write the failing tests**
  - `test_table_values`: for each row of the table, `id`, `name`, `kind`, `fields` and the number of templates.
  - `test_templates_reference_only_declared_fields`: extract `{{X}}` and `{{cloze:X}}` outside `FrontSide`, and check that each X belongs to `fields`.
  - `test_mcq_includes_shuffle_script_on_both_sides`.
  - `test_labels_localised`: `"Explication"` appears in the `mcq` notetype for `fr`, `"Explanation"` for `en` and for `de`.
  - `test_output_passes_check_deck`: a minimal deck built by hand with each notetype passes `check_deck`.
- [ ] **Step 2: run and check the failure.** FAIL.
- [ ] **Step 3: implement** the template files (read with `importlib.resources`) and `notetype_for`.
- [ ] **Step 4: run and check the success.** PASS.
- [ ] **Step 5: commit.** `git add -A && git commit -m "feat: built-in DeckDock notetypes"`

---

### Task 7: the builder and `deckdock build`

**Files:**
- Create: `cli/src/deckdock/build/builder.py`
- Modify: `cli/src/deckdock/cli.py` (`build` subcommand)
- Test: `cli/tests/test_builder.py`

**Interfaces:**
- Consumes:
  - `load_project`, `validate_project`, `Project`, `Card.content_for` (Task 4);
  - `render` (Task 5), `notetype_for` (Task 6), `card_guid` (Task 2);
  - `check_dist`, `FORMAT` (Task 3).
- Produces:
  - `compile_edition(project: Project, edition: str, version: str) -> tuple[dict, set[str]]`, which returns the compiled deck and the referenced media;
  - `build(root: Path, out: Path, version: str) -> list[Issue]`, which runs `validate`, empties `out` then writes each edition, runs `check_dist(out)` and returns all the issues;
  - CLI: `deckdock build [ROOT] [--out DIST]`, with `--out` defaulting to `ROOT/dist` and a version read from `DECKDOCK_VERSION`, `"dev"` by default.

**Rules:**
- **`deck`**: `id`, `edition`, `name` and `description` for the edition (a string applies to all), `language: [edition]`, `license`, `homepage`, `options` if present, `version`, `generator: "deckdock <__version__>"`. Absent keys are omitted.
- **Notes.**
  - Order: that of `project.cards` (sorted files, then order within the file). `draft` cards and cards with no content for the edition are excluded.
  - Fields: each text field goes through `render`. `Choices` is built from the rendered choices.
  - `guid = card_guid(config.id, card.id, edition)`, `deck = card.deck`, `tags = card.tags`.
- **Notetypes**: only those that are used, in order of first use.
- **Media**: copied from `ROOT/media/…` to `out/<edition>/media/<basename>`, with `filename`, `sha256` and `size` computed, sorted by `filename`. Two different source paths with the same basename give the error `media name collision 'x.png'`.
- **Edition with no notes at all** → `Issue("deckdock.yaml", "edition '<code>' has no cards")`.
- **JSON writing** according to the Global Constraints.

- [ ] **Step 1: write the failing tests**
  - `test_build_two_editions_layout`: `dist/fr/deck.json` and `dist/en/deck.json` exist, and `check_dist` returns `[]`.
  - `test_guid_matches_card_guid`: for `hello-001` in `fr`, `guid == card_guid("test-deck","hello-001","fr")`.
  - `test_card_missing_language_is_omitted_from_that_edition`.
  - `test_empty_edition_fails`.
  - `test_drafts_excluded`.
  - `test_accents_and_html_preserved_utf8`: the raw file contains `Côte-d’Or` literally and no `ô`.
  - `test_media_copied_with_sha_and_size`, and `test_media_with_space_in_name`.
  - `test_deterministic_output`: two builds with the same `DECKDOCK_VERSION` produce identical bytes.
  - `test_version_from_env_or_dev`.
  - `test_cli_build_exit_codes`: 0 on a valid project, 1 on an invalid project, without a traceback.
  - `test_mcq_choices_html`: `data-correct="1"` exactly once.
- [ ] **Step 2: run and check the failure.** FAIL.
- [ ] **Step 3: implement `compile_edition`, `build` and the subcommand.**
- [ ] **Step 4: run and check the success.** `uv run pytest -q`: PASS.
- [ ] **Step 5: commit.** `git add -A && git commit -m "feat: deckdock build"`

---

### Task 8: `deckdock init` and the Hello World project

**Files:**
- Create: `cli/src/deckdock/init.py`, and under `cli/src/deckdock/scaffold/`:
  - `deckdock.yaml`, `cards/hello.yaml`, `media/hello.png`;
  - `AGENTS.md`, `CONTENT_GUIDELINES.md`, `README.md`;
  - `LICENSE`, `LICENSE-CONTENT`;
  - `gitignore` (renamed to `.gitignore` on copy), `editorconfig` (→ `.editorconfig`), `pre-commit-config.yaml` (→ `.pre-commit-config.yaml`);
  - `github/workflows/deck.yml`, `github/ISSUE_TEMPLATE/card-problem.yml`, `github/PULL_REQUEST_TEMPLATE.md` (→ `.github/…`).
- Modify: `cli/src/deckdock/cli.py` (`init` subcommand)
- Test: `cli/tests/test_init.py`

**Interfaces:**
- Consumes: `build` (Task 7).
- Produces: `init_project(target: Path, *, deck_id: str | None = None) -> None`, which refuses a non-empty folder (`FileExistsError`, CLI message `target is not empty`). `deck_id` defaults to the folder name, normalized according to the id regex. The function creates the link `CLAUDE.md → AGENTS.md` (a copy if the link fails). CLI: `deckdock init [TARGET]` (default `.`).

**Fixed content:**
- **`deckdock.yaml`**: on the first line `# yaml-language-server: $schema=https://raw.githubusercontent.com/NayanChauveau/deckdock/v1/spec/deckdock-source-1.schema.json`; `id` (replaced), `name` and `description` in `fr` and `en`, `editions: [fr, en]`, `license: CC0-1.0`.
- **`cards/hello.yaml`**: same `$schema` line, then three cards, `hello-001` basic, `hello-002` cloze and `hello-003` MCQ, in FR and EN. `hello-001` displays `media/hello.png`.
- **`media/hello.png`**: valid PNG under 5 KB.
- **`deck.yml`** (workflow):
  - trigger: `pull_request` and `push` on `main`;
  - steps: `actions/checkout@v4`, then a shell step `echo "DECKDOCK_VERSION=$(date -u +%Y-%m-%dT%H:%M:%SZ)+${GITHUB_SHA::7}" >> "$GITHUB_ENV"`, then `NayanChauveau/deckdock/action@v1` with `command: build`;
  - then `actions/upload-artifact@v4` with the name `deck` and the path `dist/`;
  - a commented-out `Publish to DeckDock hub` step, with the note "available in project 2: add the DECKDOCK_TOKEN secret".
- **`.pre-commit-config.yaml`**: a local `deckdock validate` hook run via `uvx --from git+https://github.com/NayanChauveau/deckdock@v1#subdirectory=cli deckdock validate`.
- **`AGENTS.md`**: how to add cards (formats of the four types with examples, rules for permanent ids, media in `media/`, `status: draft`), commands to run (`deckdock validate`, `deckdock build`), and a reminder to read `CONTENT_GUIDELINES.md`. You can start from the `AGENTS.md` and `CONTENT_GUIDELINES.md` of `wine-theory-anki`, removing everything specific to wine.
- **`README.md`**: getting started in three steps (Use this template, edit `deckdock.yaml`, add cards and push), where to find the JSON (`deck` artifact), and a link to the spec.

- [ ] **Step 1: write the failing tests**
  - `test_init_then_build_is_valid`: `init_project(tmp/"mon-deck")`, then `build` returns `[]`. Two editions, three notes each, one media file.
  - `test_init_sets_deck_id_from_folder`: `id: mon-deck`.
  - `test_init_refuses_non_empty_dir`.
  - `test_dotfiles_renamed`: `.github/workflows/deck.yml`, `.gitignore`, `.editorconfig` and `.pre-commit-config.yaml` exist, and there is no `github/` without a dot.
  - `test_claude_md_points_to_agents`.
  - `test_workflow_uses_pinned_action`: `deck.yml` contains `NayanChauveau/deckdock/action@v1`.
- [ ] **Step 2: run and check the failure.** FAIL.
- [ ] **Step 3: write the scaffold and `init_project`.**
- [ ] **Step 4: run and check the success.** PASS.
- [ ] **Step 5: commit.** `git add -A && git commit -m "feat: deckdock init with hello-world scaffold"`

---

### Task 9: GitHub Action and end-to-end test in CI

**Files:**
- Create: `action/action.yml`, `action/README.md`
- Modify: `.github/workflows/cli.yml` (`e2e` job)

**Interfaces:**
- Produces: a composite action.
  - **Inputs:** `command` (`validate` | `build` | `check`, default `build`), `path` (default `.`), `deckdock-ref` (empty by default, which means `${{ github.action_ref }}`).
  - **Steps:** `astral-sh/setup-uv@v5`, then `uvx --from "git+https://github.com/NayanChauveau/deckdock@${REF}#subdirectory=cli" deckdock <command> <path>`, where `REF` is `inputs.deckdock-ref` or, failing that, `github.action_ref`.
  - **Local variant** (monorepo CI, where `action_ref` is empty): if `deckdock-ref` is `local`, the action runs `uvx --from "${{ github.action_path }}/../cli" deckdock …`.

- [ ] **Step 1: add the `e2e` job** to `cli.yml`:
  1. checkout;
  2. `uvx --from ./cli deckdock init /tmp/hello`;
  3. `uses: ./action` with `path: /tmp/hello`, `command: build`, `deckdock-ref: local`;
  4. `uvx --from ./cli deckdock check /tmp/hello/dist`.
- [ ] **Step 2: check locally** what the job runs: `cd cli && uv run deckdock init /tmp/dd-e2e && uv run deckdock build /tmp/dd-e2e && uv run deckdock check /tmp/dd-e2e/dist`. Expected: exit code 0 for each command. Validate the syntax of the action with `uvx check-jsonschema --builtin-schema vendor.github-actions action/action.yml` and of the workflow with `--builtin-schema vendor.github-workflows .github/workflows/cli.yml`.
- [ ] **Step 3: write `action/README.md`**: usage example, inputs, pinning to `@v1`.
- [ ] **Step 4: commit.** `git add -A && git commit -m "feat: GitHub Action wrapping the deckdock CLI"`

---

### Task 10: the `deckdock-template` repo

**Files:**
- Create: all of `~/Documents/projets-perso/deckdock-template/`, as the output of `deckdock init`.
- Create: `cli/tests/test_template_repo_in_sync.py` (in the monorepo)

**Interfaces:**
- Consumes: `init_project` (Task 8).

- [ ] **Step 1: write the sync test**, skipped if the neighboring repo is absent:

```python
TEMPLATE = Path(__file__).parents[3] / "deckdock-template"

@pytest.mark.skipif(not TEMPLATE.exists(), reason="template repo not checked out next to deckdock")
def test_template_repo_matches_init(tmp_path):
    init_project(tmp_path / "deckdock-template")
    # compare all files except .git/ ; same list, same bytes
```

- [ ] **Step 2: generate the repo.** `cd ~/Documents/projets-perso/deckdock/cli && uv run deckdock init ../../deckdock-template`. The folder contains only `.git/`: adapt `init_project` to ignore `.git` in the "non-empty folder" check, with the test `test_init_allows_existing_git_dir`.
- [ ] **Step 3: verify.** `uv run pytest -q`: PASS (sync included). `uv run deckdock build ../../deckdock-template`: exit code 0.
- [ ] **Step 4: commit in both repos.**
  - deckdock: `git commit -am "test: keep deckdock-template in sync with init"`.
  - deckdock-template: `git add -A && git commit -m "Initial hello-world deck from deckdock init"`.

---

### Task 11: publication on GitHub (stopping point, explicit approval required)

This task is **publicly visible**: do not run it without a "yes" from Nayan in the conversation.

- [ ] **Step 1: ask for approval**, listing what is going to happen:
  - creation of the public repos `NayanChauveau/deckdock` and `NayanChauveau/deckdock-template`;
  - push;
  - moving tag `v1` on `deckdock`;
  - marking `deckdock-template` as a template repo.
- [ ] **Step 2: publish.**
  - `gh repo create NayanChauveau/deckdock --public --source ~/Documents/projets-perso/deckdock --push`
  - `git -C ~/Documents/projets-perso/deckdock tag v1 && git -C ~/Documents/projets-perso/deckdock push origin v1`
  - `gh repo create NayanChauveau/deckdock-template --public --source ~/Documents/projets-perso/deckdock-template --push`
  - `gh repo edit NayanChauveau/deckdock-template --template`
- [ ] **Step 3: verify.** The `cli.yml` CI (test + e2e) is green on `deckdock`. The `deck.yml` workflow is green on `deckdock-template`, and the `deck` artifact contains `fr/deck.json`, `en/deck.json` and `media/hello.png`. If it is red, open the logs with `gh run view --log-failed` and fix.
