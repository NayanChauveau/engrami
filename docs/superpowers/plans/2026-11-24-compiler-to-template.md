# The compiler moves to the template repo: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development. Steps use checkbox (`- [ ]`) syntax.

**Goal:** apply revision §8 of the design. `deckdock` keeps only the format (spec, schema, stdlib-only library, `deckdock check`). The YAML → `deck.json` compiler moves to `deckdock-template`, as an editable example with its tests.

**Architecture:** the existing code and tests are **moved**, not rewritten. The template becomes a uv project (`pyproject.toml` + `uv.lock`) that depends on the `deckdock` library. During development, this dependency is a local path (`../deckdock/cli`). At publication, it becomes `git` at tag `v2`.

**Spec:** `docs/superpowers/specs/2026-11-24-deckdock-mvp-design.md` §8 (and §5.1 for the format, unchanged).

## Global Constraints

- **Format unchanged:** `deckdock/1`, with the same schema, the same rules and the same `check`. Not a single byte of the Hello World's `dist/` may change, except `version`.
- **`deckdock` library (cli/src/deckdock):** stdlib only, **with no third-party dependency at all**. The CLI contains only `deckdock --version` and `deckdock check [DIST]`. Package version: `0.2.0`.
- **The template's compiler imports** `deckdock.format` (types, `check_dist`, `SLUG_RE`), `deckdock.guid` and `deckdock.issues`. It never duplicates this code.
- **The template workflow takes 3 commands**, with output identical to today's:
  - `uv run compile`, which validates then writes `dist/`;
  - `uv run compile --validate-only`;
  - `uv run compile --out DIR`.

  The exit code, the `file:line: message` error format and the "never a traceback" rule stay as they are today.
- **Action `NayanChauveau/deckdock/action`:** the only command is `check`. The `path` input defaults to `dist` and runs `deckdock check <path>`. The template uses it at `@v2`.
- **Always before handing back:** ruff check, ruff format --check, basedpyright 0/0 and pytest green **in every repo touched**.
- **Nothing is pushed or published** before Task 4, which requires Nayan's explicit approval.

## Review Focus

1. After the move, the template compiles exactly the same `dist/` as before (byte-for-byte comparison with `DECKDOCK_VERSION` pinned).
2. The security protections (path traversal for media and editions, symbolic links) and their tests survive the move.
3. `deckdock check` still works on its own, without pydantic, yaml or markdown-it installed.
4. The docs (template README, AGENTS.md, spec) no longer mention `deckdock init`, `deckdock build` or `deckdock validate`.

---

### Task 1: the example compiler in `deckdock-template`

**Repo:** `~/Documents/projets-perso/deckdock-template` (branch `main`, local commits).

**Target layout:**

```
pyproject.toml          # name "deck-compiler", private ; requires-python >=3.13
                        # deps : deckdock, pydantic>=2.9, pyyaml>=6.0.2, markdown-it-py>=3.0
                        # dev : pytest, ruff, basedpyright
                        # [project.scripts] compile = "compiler.cli:main"
                        # [tool.uv.sources] deckdock = { path = "../deckdock/cli", editable = true }   (temporary, Task 4)
uv.lock
compiler/               # flat package (no src/)
  __init__.py
  cli.py                # main(argv) -> int : [--validate-only] [--out DIR] ; root = current directory
  source/{__init__,models,load,validate}.py     # from deckdock/source
  render/{__init__,markdown}.py                 # from deckdock/build/markdown.py
  media.py, notetypes.py, builder.py            # from deckdock/build
  notetypes/*.html|css|js                       # from deckdock/build/notetypes
tests/                  # moved and adapted tests (builder, markdown, notetypes, source_load, validate, + doc examples)
docs/source-format.md   # from deckdock/spec/deckdock-source-1.md, adapted ("format of the example compiler")
schema/source.schema.json  # from spec/deckdock-source-1.schema.json ; "up to date" test moved here
```

- [ ] **Step 1: copy the code and the tests** from `~/Documents/projets-perso/deckdock/cli` (the monorepo is not modified in this task).
  - Rename the imports `deckdock.source` → `compiler.source`, `deckdock.build.*` → `compiler.*`.
  - Keep `deckdock.format`, `deckdock.guid` and `deckdock.issues` imported from the library.
  - The deck's `generator` becomes `"deck-compiler (deckdock-template)"`.
- [ ] **Step 2: `compiler/cli.py`.** It reuses `build()` and `load_project` / `validate_project`. The exit code and the printing of issues go through `deckdock.issues.print_issues`. It reads `DECKDOCK_VERSION`, `"dev"` by default.
- [ ] **Step 3: relative `$schema` lines.** `deckdock.yaml`: `# yaml-language-server: $schema=./schema/source.schema.json`. `cards/*.yaml`: `# yaml-language-server: $schema=../schema/source.schema.json`. They survive "Use this template".
- [ ] **Step 4: CI `.github/workflows/deck.yml`.**
  - Trigger: `pull_request` and `push` on `main`.
  - Steps: checkout → `astral-sh/setup-uv@v5` → `uv sync --locked` → `uv run --locked pytest -q` → version step (`echo "DECKDOCK_VERSION=$(date -u +%Y-%m-%dT%H:%M:%SZ)+${GITHUB_SHA::7}" >> "$GITHUB_ENV"`) → `uv run --locked compile` → `uses: NayanChauveau/deckdock/action@v2` with `command: check` and `path: dist` → `actions/upload-artifact@v4` (`deck`, `dist/`).
  - The commented-out publication step stays in place.
- [ ] **Step 5: `.pre-commit-config.yaml`.** Local hook `uv run compile --validate-only`.
- [ ] **Step 6: docs.**
  - **README:** getting started (Use this template → edit `deckdock.yaml` → add cards → `uv run compile` locally, optional → push), "This repo contains its own compiler: change it freely", link to the monorepo's `deckdock-1.md` spec.
  - **AGENTS.md:** a section **"Changing the compiler"** (where each piece lives, how to add a card type: a notetype + a content model + tests; the only requirement is that `deckdock check` passes), and the commands `uv run compile`, `uv run pytest`.
  - Every mention of `deckdock init`, `build` or `validate` is removed.
  - The `.gitignore` adds `.venv/`, `__pycache__/` and `.pytest_cache/`.
- [ ] **Step 7: verify.**
  - `uv run pytest -q`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run basedpyright` (0/0) are green.
  - **Non-regression:** with `DECKDOCK_VERSION=fixed`, the `dist/` produced by `uv run compile` is byte-for-byte identical to `cd ../deckdock/cli && DECKDOCK_VERSION=fixed uv run deckdock build ../../deckdock-template --out <tmp>`. Run this command **before** Task 2, which removes `build`; only the `generator` field may differ.
  - Then `uv run --project ../deckdock/cli deckdock check dist` must pass.
- [ ] **Step 8: commit(s)** on the template's `main`.

### Task 2: slim down `deckdock` (format + check only)

**Repo:** `~/Documents/projets-perso/deckdock`, new branch `feat/format-only` from `main`.

- [ ] **Step 1: delete** `cli/src/deckdock/{init.py,build/,source/,scaffold/}`, `spec/deckdock-source-1.md`, `spec/deckdock-source-1.schema.json`, and the tests that now only concern the compiler: `test_builder`, `test_markdown`, `test_notetypes`, `test_source_load`, `test_validate`, `test_init`, `test_template_repo_in_sync`, and in `conftest` the `make_project` fixture if it is no longer used.
- [ ] **Step 2: `cli.py`.** It keeps only `--version` and `check [DIST]`. `pyproject.toml`: `dependencies = []`, version `0.2.0`, description "Reference checker and Python library for the deckdock/1 Anki deck format", with no package data `include`. `uv lock` rerun.
- [ ] **Step 3: safeguard.** Add the test `test_package_has_no_third_party_imports`: the AST of **all** files in `cli/src/deckdock` imports only the stdlib and `deckdock`. Keep `test_format_module_is_stdlib_only`, or replace it.
- [ ] **Step 4: Action.** The only accepted command is `check`, and `path` defaults to `dist`, which runs `deckdock check "$path"`. Any other command triggers `::error::`. Update `action/README.md`.
- [ ] **Step 5: CI `cli.yml` e2e.**
  - Build a dist from `spec/examples/valid/minimal.json` (`mkdir -p /tmp/dist/<edition>` then copy the file there under the name `deck.json`, the edition being read from the file).
  - Run `uses: ./action` with `path: /tmp/dist` and `deckdock-ref: local`.
  - Add a second case that **must fail** on an invalid example (`continue-on-error` + check of the failure).
- [ ] **Step 6: spec `deckdock-1.md`.**
  - Add a section **"Writing your own compiler"**:
    - any language or tool will do;
    - requirements: stable GUIDs, unique per file; `deck.id`, edition codes and note ids permanent (changing them resets users' history); flat media names; `deckdock check` must pass in strict mode;
    - recommendation: in Python, use `deckdock.format` (TypedDicts), `deckdock.guid.guid_for` (genanki-compatible) and `check_dist`;
    - link to `deckdock-template` as the example compiler.
  - Remove the references to `deckdock-source-1.md`.
- [ ] **Step 7: root README.** Present it as "format + checker", with the `check` commands, how to use the Action, and the link to the template for compiling.
- [ ] **Step 8: verify.**
  - pytest, ruff check, ruff format --check and basedpyright 0/0 are green.
  - `uv run --isolated --no-dev --project cli deckdock check <valid dist>` passes.
  - The template (Task 1) still passes its tests and compilation with the slimmed-down library, via the path dependency.
- [ ] **Step 9: commit(s)** on `feat/format-only`.

### Task 3: final review of both repos and fixes

Review of the whole branch (most capable model), followed by a single wave of fixes and a targeted re-review.

### Task 4: `v2` publication (stopping point, Nayan's explicit approval required)

1. `deckdock`: merge `feat/format-only` into `main`, push, set the `v2` tag and push it. `v1` stays intact.
2. Template: replace the uv source with `deckdock = { git = "https://github.com/NayanChauveau/deckdock", tag = "v2", subdirectory = "cli" }`, run `uv lock`, check the tests and the compilation, commit, push.
3. Check that CI is green on both sides, and that the template's `deck` artifact contains `fr/deck.json`, `en/deck.json` and the media file.
