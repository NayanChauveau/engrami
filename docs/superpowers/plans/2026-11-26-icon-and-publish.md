# Deck icon, `deckdock publish` and the template's `homepage` Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the optional field `deck.icon` to the format, a `deckdock publish` command (publishing without GitHub CI) and a `homepage` filled in automatically by the template, then re-copy the library into the hub.

**Architecture:** The library (`deckdock/cli`) gains `icon` (spec, schema, checker) and a `deckdock.publish` module using only the standard library, which becomes the single implementation of publishing: the `deckdock publish` command calls it, and `action/publish.py` becomes just a launcher that imports it from the Action's repository (no installation, as today). The template adds `icon` to `deckdock.yaml` and computes `homepage` in CI. The hub re-copies the library (`scripts/vendor-deckdock.mjs`).

**Tech Stack:** Python 3.13 (stdlib, pytest, ruff, basedpyright, uv), pydantic in the template, Node for the hub.

**Spec:** `docs/superpowers/specs/2026-11-26-deckdock-hub-ux-redesign-design.md` (sections "Deck icon", "Source link", "`deckdock publish` command", "Decisions made during review").

## Global Constraints

- `icon` is **optional**; a backward-compatible addition to `deckdock/1` (the format number does not change). The add-on (non-strict reader) already ignores it; the strict checker accepts it.
- `icon` = **a single emoji**, text, at most 64 UTF-8 bytes. Refused in both modes (strict and non-strict) if present and invalid.
- Library version: **0.3.0** (`cli/pyproject.toml`, `deckdock.__version__`).
- `deckdock publish` has the **same behavior** as the Action's `publish` step: https required except `localhost`/`127.0.0.1`/`::1`; no redirect followed; hub messages escaped; archive limit (default 104857600 bytes); 330 s timeout; stop at the first failed edition; token read from `DECKDOCK_TOKEN`, never printed.
- `deckdock.publish` uses only the standard library (the Action runs it without installing the library).
- The template's `homepage`: the value in `deckdock.yaml` wins; otherwise `${GITHUB_SERVER_URL}/${GITHUB_REPOSITORY}` if both variables exist; otherwise absent.
- Rollout order: library pushed → the Action's `v2` tag moved → only then does the template use `icon`. Each push and the tag move require an explicit "yes" from the owner.
- Branches: `feat/icon-publish` (deckdock), `feat/icon-homepage` (deckdock-template), `feat/vendor-0.3` (deckdock-hub), from an up-to-date `main`. Local commits only after the owner's approval; no push without separate approval.
- Commits use the GitHub noreply address (already set in all three repositories).

## Review Focus

1. Composite emoji: flag (🇫🇷), ZWJ sequence (👩‍💻, 👨‍👩‍👧‍👦), skin tone (👍🏽), keycap (1️⃣), variation selector (❤️) — all accepted; two emoji side by side, an emoji followed by a space, a single letter — refused.
2. `deckdock publish` run outside CI on a folder with no edition, with an empty token or a remote `http://` URL: clear message, non-zero exit code, nothing is sent.
3. Output of `deckdock publish` in a terminal: readable, without `::error::` workflow commands; in the Action: the GitHub annotations stay identical to today.
4. Template compiled outside CI (locally): no invented `homepage`; in the CI of a repository created from the template: that repository's URL, not the template's.
5. A `deck.json` with `icon` passes the hub's checker after re-vendoring; an invalid `icon` is refused there with the location `deck.icon`.

---

### Task 1: `icon` field in the format (deckdock)

**Files:**
- Modify: `spec/deckdock-1.md` (`deck` table: `icon` row after `description`; rule "a single emoji, at most 64 UTF-8 bytes"), `spec/deckdock-1.schema.json` (`"icon": { "type": "string", "minLength": 1 }`), an example in `spec/examples/` with `icon`
- Modify: `cli/src/deckdock/format/types.py` (`icon: NotRequired[str]`), `cli/src/deckdock/format/check.py` (`_DECK_OPTIONAL` + validation)
- Create: `cli/src/deckdock/format/emoji.py`
- Modify: `cli/pyproject.toml` and `cli/src/deckdock/__init__.py` (0.3.0); the add-on's bundled copy via `addon/scripts/vendor.py`
- Test: `cli/tests/test_emoji.py`, `cli/tests/test_format_check.py`

**Interfaces:**
- Produces: `def is_single_emoji(value: str) -> bool` in `deckdock.format.emoji`. A sequence of elements separated by U+200D (ZWJ), where an element is: a pictographic code point (ranges below) followed by at most one U+FE0F and at most one skin tone U+1F3FB–1F3FF; **or** exactly two regional indicators U+1F1E6–1F1FF (flag, alone, no ZWJ); **or** a keycap `[0-9#*]` U+FE0F? U+20E3 (alone); **or** U+1F3F4 followed by tag characters U+E0020–E007E then U+E007F (region flags, alone). Pictographic ranges: U+00A9, U+00AE, U+203C, U+2049, U+2122, U+2139, U+2194–21AA, U+231A–23FF, U+24C2, U+25AA–25FE, U+2600–27BF, U+2934–2935, U+2B05–2B55, U+3030, U+303D, U+3297, U+3299, U+1F000–1FAFF (excluding regional indicators and skin tones). At most 64 UTF-8 bytes.

- [ ] **Step 1: Write the failing tests**

```python
# cli/tests/test_emoji.py
import pytest
from deckdock.format.emoji import is_single_emoji

@pytest.mark.parametrize("value", ["📚", "🇫🇷", "👩‍💻", "👨‍👩‍👧‍👦", "👍🏽", "1️⃣", "❤️", "🏴󠁧󠁢󠁳󠁣󠁴󠁿", "🗺️"])
def test_single_emoji_accepted(value): assert is_single_emoji(value)

@pytest.mark.parametrize("value", ["", "a", "📚📚", "📚 ", " 📚", "🇫", "🇫🇷🇩🇪", "📚a", "‍📚", "📚‍", "🏽", "1", "️"])
def test_not_a_single_emoji_refused(value): assert not is_single_emoji(value)

def test_longer_than_64_bytes_refused(): assert not is_single_emoji("‍".join(["👩"] * 20))
```

```python
# cli/tests/test_format_check.py (additions) — with the valid-deck factory already used by this file
def test_icon_is_optional_and_accepted_strict(): ...      # deck without icon → no issue; with "📚" → no issue
def test_invalid_icon_refused_in_both_modes(): ...        # "📚📚" → one issue where == "deck.icon", strict=True and strict=False
def test_icon_must_be_a_string(): ...                     # 5 → issue deck.icon
```

- [ ] **Step 2: Run** `cd cli && uv run pytest -q tests/test_emoji.py tests/test_format_check.py` — Expected: FAIL (module missing, `icon` unknown in strict mode).
- [ ] **Step 3: Implement** `emoji.py`, the `icon` key in `check.py` (string then `is_single_emoji`, message "must be a single emoji"), the spec, the schema, an example, version 0.3.0; rerun `addon/scripts/vendor.py`.
- [ ] **Step 4: Run** `cd cli && uv run ruff check . && uv run ruff format --check . && uv run basedpyright && uv run pytest -q` then the add-on's tests (`cd addon && uv run pytest -q`) — Expected: PASS (including `test_spec_examples.py` on the modified example).
- [ ] **Step 5: Commit** (after approval) `feat(format): optional deck.icon, a single emoji`

### Task 2: `deckdock publish` (deckdock)

**Files:**
- Create: `cli/src/deckdock/publish.py` (logic moved from `action/publish.py`, typed for basedpyright, standard library only)
- Modify: `cli/src/deckdock/cli.py` (`publish` subcommand), `action/publish.py` (launcher), `action/action.yml` if the path changes, `docs/publish-to-the-hub.md` ("Publish without GitHub" section)
- Test: `cli/tests/test_publish.py` (new), `action/tests/test_publish.py` (unchanged, must pass)

**Interfaces:**
- Consumes: nothing from the other tasks.
- Produces:
  - `def publish_dist(dist: Path, hub_url: str, token: str, *, max_bytes: int = DEFAULT_MAX_BYTES, reporter: Reporter) -> int` (0 if all editions are published, 1 otherwise)
  - `class Reporter(Protocol)`: `error(message: str) -> None`, `warning(edition: str, message: str) -> None`, `published(edition: str, status: str, version: str, notes: str) -> None`
  - `GithubReporter` (the Action's current output, `::error::` / `::warning::`, values escaped by `esc`) and `TextReporter` (plain text on stdout/stderr); `--json` prints `{"ok": bool, "editions": [{"edition", "status", "version", "notes", "warnings", "error"}]}`
  - `def main_from_env(env: Mapping[str, str]) -> int` — exact behavior of the current `action/publish.py:main` (variables `DECKDOCK_HUB_URL`, `DECKDOCK_TOKEN`, `DECKDOCK_PATH`, `DECKDOCK_MAX_BYTES`), with `GithubReporter`.
  - CLI: `deckdock publish [DIST] --hub URL [--max-bytes N] [--json]`; `DIST` default `dist`; `--hub` default `DECKDOCK_HUB_URL`; token in `DECKDOCK_TOKEN`.
  - `action/publish.py`: adds `Path(__file__).resolve().parent.parent / "cli" / "src"` at the front of `sys.path`, imports `deckdock.publish`, calls `main_from_env(os.environ)`; re-exports `DEFAULT_MAX_BYTES` and `POST_TIMEOUT` for its tests.

- [ ] **Step 1: Write the failing tests** (`cli/tests/test_publish.py`, with a fake `http.server` hub on 127.0.0.1 like `action/tests/test_publish.py`)

```python
def test_cli_publishes_each_edition_and_prints_plain_text(tmp_path, hub): ...   # 2 editions → 2 POSTs, output without "::"
def test_cli_json_report(tmp_path, hub): ...                                       # --json → ok true, 2 entries
def test_cli_requires_token(tmp_path, monkeypatch): ...                            # DECKDOCK_TOKEN missing → code 1, message, no POST
def test_cli_refuses_remote_http(tmp_path): ...                                    # --hub http://example.com → code 1
def test_cli_no_edition(tmp_path): ...                                             # empty folder → code 1 "No edition found"
def test_cli_stops_at_first_failed_edition(tmp_path, hub_failing_first): ...      # only 1 POST
def test_token_never_printed(tmp_path, hub, capsys): ...                           # the token appears neither on stdout nor on stderr
```

- [ ] **Step 2: Run** `cd cli && uv run pytest -q tests/test_publish.py` — Expected: FAIL (module missing).
- [ ] **Step 3: Implement** the module, the subcommand and the launcher; document the command in `docs/publish-to-the-hub.md`.
- [ ] **Step 4: Run** `cd cli && uv run ruff check . && uv run basedpyright && uv run pytest -q` then `uv run --project cli pytest -q action/tests` — Expected: PASS; the Action's existing tests pass without modification.
- [ ] **Step 5: Commit** (after approval) `feat(cli): deckdock publish, shared with the Action`

### Task 3: `icon` and `homepage` in the template (deckdock-template)

**Files:**
- Modify: `compiler/source/models.py` (`icon: str | None = None`), `schema/source.schema.json` (regenerated the way the repository already does it), `compiler/builder.py` (`deck["icon"]` after `description`; `homepage` computed), `compiler/cli.py` (passes the environment to the `homepage` computation)
- Modify: `deckdock.yaml` (`icon: 📚` with a comment « un seul emoji, facultatif » ("a single emoji, optional")), `README.md` (the `icon` field and a note: repositories created earlier have nothing to do), `CONTENT_GUIDELINES.md` if the fields are listed there
- Test: `tests/test_builder.py`, `tests/test_validate.py`

**Interfaces:**
- Produces: `def deck_homepage(configured: str | None, env: Mapping[str, str]) -> str | None` in `compiler/builder.py`.

- [ ] **Step 1: Write the failing tests**

```python
def test_icon_copied_to_every_edition(): ...                  # icon "📚" → deck["icon"] == "📚" in fr and en
def test_no_icon_no_key(): ...                                # no "icon" key
def test_homepage_from_github_env():
    assert deck_homepage(None, {"GITHUB_SERVER_URL": "https://github.com", "GITHUB_REPOSITORY": "alice/geo"}) == "https://github.com/alice/geo"
def test_configured_homepage_wins():
    assert deck_homepage("https://example.org", {"GITHUB_SERVER_URL": "https://github.com", "GITHUB_REPOSITORY": "a/b"}) == "https://example.org"
def test_no_homepage_outside_ci():
    assert deck_homepage(None, {}) is None
def test_invalid_icon_rejected_by_validation(): ...           # "📚📚" → project validation error on icon
```

- [ ] **Step 2: Run** `uv run --locked pytest -q tests/test_builder.py tests/test_validate.py` — Expected: FAIL.
- [ ] **Step 3: Implement**; the validation of `icon` reuses the rule from Task 1 (a copy of `is_single_emoji` in the compiler, since the template does not depend on the library at compile time; a test checks that both copies accept and refuse the same cases of Review Focus 1).
- [ ] **Step 4: Run** `uv run --locked pytest -q && uv run --locked compile` then the strict check with the local 0.3.0 library: `uv run --project ../deckdock/cli deckdock check dist` — Expected: PASS, `dist/*/deck.json` contains `"icon": "📚"`, and no `homepage` locally.
- [ ] **Step 5: Commit** (after approval) `feat: deck icon and homepage from the repository`

### Task 4: Re-vendoring into the hub (deckdock-hub)

**Files:**
- Modify: `vendor/deckdock/**` and `vendor/deckdock/SOURCE` via `node scripts/vendor-deckdock.mjs`
- Test: the hub's existing Python checker test (the file that covers `pythonChecker`) — two cases added

- [ ] **Step 1: Write the failing tests**: a valid `deck.json` with `"icon": "📚"` passes `check`; with `"icon": "📚📚"` it fails with an issue `where: "deck.icon"`.
- [ ] **Step 2: Run** the test (the hub's Python via `HUB_PYTHON` if `python3` < 3.13) — Expected: FAIL (`icon` unknown to library 0.2.0).
- [ ] **Step 3: Run** `node scripts/vendor-deckdock.mjs` (from `../deckdock` up to date on `feat/icon-publish`); `SOURCE` names the commit.
- [ ] **Step 4: Run** `pnpm test:unit` and `pnpm test --group=web` — Expected: PASS.
- [ ] **Step 5: Commit** (after approval) `chore(vendor): deckdock 0.3.0 (deck.icon)`

### Rollout (after the owner's approval at each step)

Order corrected after the final review: the current hub (library 0.2.0, strict check) refuses `icon`, and the template no longer compiles with a 0.2.0 library since it imports `deckdock.format.emoji`.

1. Push `feat/icon-publish` of deckdock, merge into `main`, then move the `v2` tag onto that `main`.
2. Push and merge the hub's `feat/vendor-0.3`, then **deploy** it (otherwise a deck with `icon` is refused by the hub).
3. In the template: `uv lock --upgrade-package deckdock` (the lock moves to the new `v2`), commit, then push and merge `feat/icon-homepage`.
