# DeckDock Anki add-on (MVP): implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** an Anki Desktop add-on, "DeckDock", that subscribes to an edition of a published deck (base URL containing `deck.json` and `media/`), installs it and applies its updates note by note. It keeps review history, never deletes anything, and never overwrites a local change.

**Architecture:**
- The code lives in `deckdock/addon/` (monorepo).
- **Pure engine** (`engine.py`, no Anki import): it takes the deck, the local state and the received fingerprints, and produces an action plan and a summary.
- **Adapter** (`adapter.py`): it reads the state of a `Collection` and executes a plan as a single undo entry.
- `sources.py` (HTTP), `store.py` (persistence), `ui.py` (Qt).
- The `deckdock` library (stdlib) is **copied** into `src/deckdock_addon/vendor/deckdock`, then made importable by adding `vendor/` to `sys.path` at load time.

**Tech Stack:** Python ≥ 3.13, uv, pytest, ruff, basedpyright; in development, `anki==26.9.4` (PyPI, for integration tests on a real `Collection`); Qt via `aqt.qt` at runtime only.

**Spec:** `docs/superpowers/specs/2026-11-24-deckdock-anki-addon-design.md` (read it in full, in particular §5.4 to 5.6 and the API notes) and `spec/deckdock-1.md`.

## Global Constraints

- **Minimum version:** Anki ≥ 26.09, `manifest.json` → `"min_point_version": 260900`. Display name `DeckDock`, package `deckdock_addon`. License AGPL-3.0-or-later (`addon/LICENSE`).
- **No Anki in the engine:** `engine.py`, `store.py` (except the two functions that read and write the config) and `sources.py` import **neither `anki` nor `aqt`**. An AST test checks this, modeled on the stdlib safeguard in `cli/`.
- **Validation:** each `deck.json` is validated with `check_deck(data, strict=False)` before any action. An issue blocks the whole subscription.
- **What we never do:** delete a note, a card or a media file; recreate a note deleted by the user; overwrite a note whose local fingerprint differs from the received fingerprint.
- **Retirement tag:** `DeckDock::Deleted`. Tags starting with `DeckDock::` are managed by the add-on.
- **Collection config:** key `deckdock`, `{"version": 1, "subscriptions": [...]}` (§5.6). Local full versions: `<profile>/deckdock/<subscription_id>.json`.
- **Fingerprint:** `fingerprint(fields: dict[str, str]) -> str` = the first 16 hexadecimal characters of the sha256 of `json.dumps(fields, ensure_ascii=False, sort_keys=True, separators=(",", ":"))`. Fields are taken with the **original media names**.
- **Anki name of a notetype:** `f"{deck['name']} ({deck['edition']}) · {notetype['name']}"`. After that, it is always found by its stored id.
- **Caps:**
  - `deck.json` ≤ 67,108,864 bytes, `index.json` ≤ 1,048,576;
  - media: `MAX_MEDIA_BYTES` and `MAX_TOTAL_MEDIA_BYTES` from `deckdock.format`;
  - HTTPS only, redirects included;
  - 5 redirects at most.
- **Automatic check:** at most once every 24 h per subscription (`check_interval_hours` in `config.json`, default 24).
- **Interface:** FR if Anki's language starts with `fr`, EN otherwise (same rule as `anki-deckdock/src/strings.py`). The undo entry is called `DeckDock: update {name}` / `DeckDock : mise à jour de {name}`.
- **Commands,** from `addon/`: `uv run pytest -q`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run basedpyright` (0/0). The commit message ends with the project's `Co-Authored-By` line.
- **Nothing is pushed or published** without Nayan's explicit approval (Task 8).

## Review Focus

1. **Network cut in the middle of the media:** nothing is applied to the collection, the error is shown and a new attempt works. Tested in Task 5.
2. **Deck root renamed or deleted by the user:** if it is renamed, we follow it by its id. If it is deleted, we recreate `deck.name` and store the new id, without crashing. Tested in Task 5.
3. **Large deck (5,000 notes):** reading the local state and applying are done in batch (one SQL query to read, not one search per note). The 5,000-note integration test must pass in under 30 s. Tested in Task 5.
4. **Profile closed during a background check:** no exception and no write to the wrong collection. We use an epoch counter, as in `anki-deckdock/src/ui.py`. Checked in Task 6.
5. **`deck.json` changed on the server during application** (a new version arrives between the check and the application): the application re-reads `deck.json` and recomputes the plan before acting. Tested in Task 5.

---

## File Structure

```
addon/
  pyproject.toml            # uv project "deckdock-addon" ; dev: pytest, ruff, basedpyright, anki==26.9.4, deckdock (path ../cli)
  uv.lock
  LICENSE                   # AGPL-3.0-or-later
  scripts/vendor.py         # copies cli/src/deckdock → src/deckdock_addon/vendor/deckdock
  scripts/package.py        # builds dist/deckdock-<version>.ankiaddon
  src/deckdock_addon/
    __init__.py             # adds vendor/ to sys.path ; if aqt is importable: ui.register()
    manifest.json, config.json
    vendor/deckdock/…       # committed copy (equality test)
    sources.py              # URLs, HTTP (ETag), index.json, deck.json, media
    store.py                # Subscription, Catalog, (de)serialization, fingerprint, full versions
    engine.py               # pure engine: plan + summary
    adapter.py              # reading the local state + executing the plan on a Collection
    strings.py              # FR/EN texts
    ui.py                   # window, dialogs, startup
  tests/
    conftest.py             # fixtures: sample deckdock/1 decks, temporary Collection
    test_vendor.py, test_sources.py, test_store.py, test_engine.py, test_adapter.py, test_strings.py, test_package.py
.github/workflows/addon.yml # tests + package (.ankiaddon artifact)
```

---

### Task 1: add-on skeleton and bundled library

**Files:** Create `addon/pyproject.toml`, `addon/LICENSE`, `addon/scripts/vendor.py`, `addon/src/deckdock_addon/{__init__.py,manifest.json,config.json}`, `addon/src/deckdock_addon/vendor/deckdock/**`, `addon/tests/test_vendor.py`, `.github/workflows/addon.yml`. Modify: `README.md` (root, one line about `addon/`).

**Interfaces:**
- Produces:
  - `deckdock_addon.VENDOR_DIR: Path`.
  - After `import deckdock_addon`, `import deckdock` loads **the bundled copy** when the monorepo's `deckdock` package is not installed. In development, the installed package and the copy are identical (test).
  - `scripts/vendor.py`: `vendor(src: Path, dest: Path) -> None` replaces `dest` entirely with the `.py` and `py.typed` files of `src`, without `__pycache__`.
- `manifest.json`: `{"package": "deckdock_addon", "name": "DeckDock", "min_point_version": 260900}`.
- `config.json`: `{"check_interval_hours": 24}`.

- [ ] **Step 1: write the failing tests** (`tests/test_vendor.py`)
  - `test_vendored_copy_matches_library`: all files of `../cli/src/deckdock` (`.py`, `py.typed`) exist under `src/deckdock_addon/vendor/deckdock`, with the same content byte for byte, and there is no extra file.
  - `test_import_does_not_require_aqt`: `import deckdock_addon` succeeds in an environment without `aqt` (Anki absent from `sys.modules`) and does not call `ui.register`.
  - `test_engine_modules_do_not_import_anki`: the AST of `engine.py` and `sources.py` imports neither `anki` nor `aqt`. Skipped while the files do not exist; this safeguard will serve Tasks 2 to 4.
- [ ] **Step 2: run.** `cd addon && uv run pytest -q`: FAIL.
- [ ] **Step 3: implement.** `pyproject.toml` (no runtime dependencies; hatchling build, `packages = ["src/deckdock_addon"]`; `[tool.uv.sources] deckdock = { path = "../cli", editable = true }` for dev), `vendor.py`, run `uv run python scripts/vendor.py`, `__init__.py`, `manifest.json`, `config.json`, and `LICENSE` (official AGPL-3.0 text).
- [ ] **Step 4: CI** `.github/workflows/addon.yml`.
  - Trigger: `paths: [addon/**, cli/src/**, .github/workflows/addon.yml]`.
  - `working-directory: addon`; `setup-uv@v5`; `uv sync --locked`; `ruff check`; `ruff format --check`; `basedpyright`; `pytest -q`.
  - The equality test catches any forgotten `vendor.py` run after a change to `cli/`.
- [ ] **Step 5: verify** (all four commands green) **and commit.**

---

### Task 2: sources: URLs, HTTP, index, deck, media

**Files:** Create `addon/src/deckdock_addon/sources.py`, `addon/tests/test_sources.py`.

**Interfaces:**
- Produces:
  - `class SourceError(Exception)` with `.code: str`, one of `"https_required"`, `"not_found"`, `"http_error"`, `"too_large"`, `"invalid_json"`, `"invalid_deck"`, `"sha_mismatch"`, `"redirect_rejected"`, `"cancelled"`, `"invalid_url"`.
  - `@dataclass(frozen=True) class Response(status: int, headers: dict[str, str], body: bytes)`; `Transport = Callable[[str, dict[str, str], int], Response]` (url, headers, maximum number of bytes). `urllib_transport` is the default implementation: HTTPS only, at most 5 redirects, all HTTPS, capped read.
  - `parse_source(text: str) -> Source`, where `@dataclass(frozen=True) class Source(kind: Literal["github", "base"], url: str, index_url: str | None, owner: str | None, repo: str | None)`.
    - A URL `https://github.com/<owner>/<repo>` (with or without `/`, `.git` or `www.`) gives `index_url = https://raw.githubusercontent.com/<owner>/<repo>/dist/index.json`.
    - An HTTPS URL ending with `/` gives `kind="base"`.
    - Otherwise, `SourceError("invalid_url")`.
  - `edition_base_url(source: Source, edition: str) -> str`. github case: `https://raw.githubusercontent.com/<owner>/<repo>/dist/<edition>/`. base case: `source.url`.
  - `fetch_index(source, *, transport=urllib_transport) -> list[IndexEdition]`, with `@dataclass(frozen=True) class IndexEdition(edition: str, name: str, language: list[str], version: str)`. The expected format is `"deckdock-index/1"`, otherwise `invalid_json`.
  - `fetch_deck(base_url: str, *, etag: str | None, transport=...) -> FetchedDeck | None`, with `@dataclass(frozen=True) class FetchedDeck(deck: CompiledDeck, etag: str | None)`. A 304 response returns `None`. An issue from `check_deck(strict=False)` raises `SourceError("invalid_deck")`, with a message containing the first issue.
  - `fetch_media(base_url: str, entry: MediaEntry, *, transport=..., cancelled: Callable[[], bool] = lambda: False) -> bytes` reads `base_url + "media/" + quote(filename)`, then checks the size and the sha256 (otherwise `sha_mismatch`).

- [ ] **Step 1: write the failing tests,** with a fake transport defined in the test:
  - `test_parse_github_repo_variants` (4 forms give the same `index_url`);
  - `test_parse_base_url_requires_trailing_slash_and_https`;
  - `test_edition_base_url`;
  - `test_fetch_index_parses_editions` and `test_fetch_index_rejects_unknown_format`;
  - `test_fetch_deck_sends_if_none_match_and_handles_304`;
  - `test_fetch_deck_rejects_invalid_deck` (a deck without `notes`);
  - `test_fetch_deck_accepts_unknown_keys` (a `future` key at the root passes, since the mode is non-strict);
  - `test_fetch_deck_too_large` (the transport receives the 67,108,864 cap and raises `too_large`);
  - `test_fetch_media_checks_sha_and_size` and `test_fetch_media_quotes_name` (`"a b.png"` → `media/a%20b.png`);
  - `test_404_maps_to_not_found`;
  - `test_redirect_to_http_rejected` (via `urllib_transport`, with a simulated opener, modeled on `anki-deckdock/src/download.py`).
- [ ] **Step 2: run.** FAIL.
- [ ] **Step 3: implement `sources.py`,** reusing the techniques of `anki-deckdock/src/download.py` and `github.py` (redirect handler, capped chunked read), without an allowlist of hosts, but strictly HTTPS.
- [ ] **Step 4: verify and commit.**

---

### Task 3: store: subscriptions, fingerprints, full versions

**Files:** Create `addon/src/deckdock_addon/store.py`, `addon/tests/test_store.py`.

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class MediaRecord(sha256: str, local_name: str)`.
  - `@dataclass(frozen=True) class Received(fingerprint: str, tags: tuple[str, ...])`.
  - `@dataclass(frozen=True) class Subscription` with:
    - identity: `id: str`, `source_url: str`, `base_url: str`, `deck_id: str`, `edition: str`, `name: str`;
    - tracking: `installed_version: str | None = None`, `etag: str | None = None`, `last_checked_at: str | None = None`, `last_error: str | None = None`;
    - pending update: `available_version: str | None = None`;
    - mappings: `root_deck_anki_id: int | None = None`, `notetype_ids: dict[str, int]` (empty by default), `media: dict[str, MediaRecord]` (empty by default), `received: dict[str, Received]` (empty by default).
  - `@dataclass(frozen=True) class Catalog(subscriptions: tuple[Subscription, ...] = ())`.
  - `CONFIG_KEY = "deckdock"`, `SCHEMA_VERSION = 1`.
  - `dump_catalog(c) -> dict[str, object]` and `load_catalog(payload: object) -> Catalog`. `None` gives an empty catalog. An unknown version, an invalid shape or an unknown key in a subscription raise `ValueError`.
  - `add`, `replace` and `remove` (`Catalog`, `Subscription` or id → `Catalog`). `add` rejects with `DuplicateSubscription(ValueError)` the same `(deck_id, edition)`, and with `ConflictingEdition(ValueError)` the same `deck_id` under another edition (§5.2).
  - `fingerprint(fields: dict[str, str]) -> str`, according to the definition in the Global Constraints.
  - `full_versions_path(profile_dir: Path, subscription_id: str) -> Path`; `write_full_versions(path, versions: dict[str, dict[str, str]]) -> None` (atomic write: temporary file then `replace`); `read_full_versions(path) -> dict[str, dict[str, str]]` (missing or corrupt file → `{}`).
  - `read_catalog(col) -> Catalog` and `write_catalog(col, c) -> None`: the **only two** functions that touch Anki, via `col.get_config(CONFIG_KEY, None)` and `col.set_config`.
  - `check_is_due(last_checked_at: str | None, now: datetime, interval_hours: int) -> bool` (taken from the Deck Manager).

- [ ] **Step 1: write the failing tests:**
  - `test_round_trip_with_media_and_received`;
  - `test_load_none_is_empty`;
  - `test_load_rejects_unknown_version_and_keys`;
  - `test_add_rejects_duplicate_and_other_edition_of_same_deck`;
  - `test_fingerprint_is_order_independent_and_pinned`, with the pinned value `fingerprint({"Front": "a", "Back": "b"}) == "<computed>"`. The value is computed once at implementation time according to the definition, then pinned in the test;
  - `test_full_versions_atomic_and_tolerant`;
  - `test_check_is_due`.
- [ ] **Step 2: run.** FAIL.
- [ ] **Step 3: implement.**
- [ ] **Step 4: verify and commit.**

---

### Task 4: pure engine: plan and summary

**Files:** Create `addon/src/deckdock_addon/engine.py`, `addon/tests/test_engine.py`.

**Interfaces:**
- Consumes: `Subscription`, `Received`, `MediaRecord`, `fingerprint` (Task 3); `CompiledDeck` and the TypedDicts of `deckdock.format`.
- Produces:
  - **Inputs.**
    - `@dataclass(frozen=True) class LocalNote(note_id: int, guid: str, notetype_anki_id: int, fields: dict[str, str], tags: tuple[str, ...])`, with the **local** media names.
    - `@dataclass(frozen=True) class LocalNotetype(anki_id: int, field_names: tuple[str, ...], template_count: int, is_cloze: bool)`.
    - `@dataclass(frozen=True) class LocalState(notes_by_guid: dict[str, LocalNote], notetypes: dict[int, LocalNotetype], root_deck_exists: bool)`.
  - **Actions and plan.**
    - `NotetypeChange = Literal["create", "update", "append_fields", "unchanged"]`.
    - `@dataclass(frozen=True) class NotetypeAction(slug: str, change: NotetypeChange, anki_id: int | None, appended_fields: tuple[str, ...])`.
    - `@dataclass(frozen=True) class NoteAction(kind: Literal["create", "update", "retire", "record"], guid: str, note_id: int | None, fields: dict[str, str] | None, tags: tuple[str, ...] | None, deck_path: str | None, notetype_slug: str | None)`. The fields use the **original** names, and the adapter rewrites them to local names. `record` means "identical: only record the fingerprint".
    - `@dataclass(frozen=True) class Skipped(guid: str, reason: Literal["modified_locally", "deleted_locally", "foreign_note", "no_base_conflict"], preview: str)`. `preview` holds the first 60 characters of the first local field, without HTML (or of the first received field if the note is missing).
    - `@dataclass(frozen=True) class Plan` with:
      - `blocked: str | None` (message if there is an unsupported structure change; in that case, no actions);
      - `needs_full_sync_confirmation: bool` (true if there is at least one `append_fields`);
      - the lists `notetype_actions`, `note_actions`, `skipped`;
      - `media_to_download: tuple[MediaEntry, ...]`;
      - `new_received: dict[str, Received]` (the complete `received` state after application, conflicts kept at their previous value);
      - `counts: Counts`.
    - `@dataclass(frozen=True) class Counts(created: int, updated: int, retired: int, skipped: int, notetypes_updated: int)`.
  - **Functions.**
    - `make_plan(deck: CompiledDeck, sub: Subscription, local: LocalState) -> Plan` applies **exactly** the tables of design §5.4: the note rule, the tags (previously received tags are replaced, the user's tags are kept, `DeckDock::*` tags are ignored in the comparison) and the notetype rule (matching by position; append at the end → `append_fields`; any other change → `blocked`).
    - Media to download: missing from `sub.media`, or received sha256 different.
    - `to_origin_names(text: str, media: dict[str, MediaRecord]) -> str` and `to_local_names(text: str, media: dict[str, MediaRecord]) -> str` rewrite the references `src="…"`, `src='…'`, `[sound:…]` and `url(…)` (case-insensitive for `src` and `url`, same patterns as `deckdock.format.check`). The compared names are decoded (HTML then percent).
    - The local fingerprint is `fingerprint({k: to_origin_names(v, sub.media) for k, v in local.fields.items()})`.
    - `summary_lines(plan: Plan, name: str, edition: str, lang: str) -> list[str]` produces the summary text (FR/EN), including the full-sync warning sentence from design §5.4.

- [ ] **Step 1: write the failing tests.** One test per row of each table in §5.4, with pure data:
  - notes: `test_create_unknown_guid`, `test_update_unmodified_note`, `test_skip_modified_locally`, `test_do_not_recreate_deleted_locally`, `test_retire_missing_from_deck_adds_tag`, `test_no_base_equal_records_fingerprint`, `test_no_base_different_is_conflict`, `test_foreign_note_other_notetype_is_conflict`, `test_unchanged_note_no_action`;
  - tags: `test_tags_user_tags_kept_and_received_replaced`, `test_deckdock_tags_ignored_in_comparison`;
  - notetypes: `test_notetype_create_and_update_by_position`, `test_append_fields_needs_confirmation`, `test_removed_renamed_reordered_field_blocks`, `test_template_count_change_blocks`, `test_kind_change_blocks`, `test_blocked_plan_has_no_actions`;
  - media: `test_media_to_download_new_or_changed_sha`, `test_local_media_names_do_not_look_modified` (the local field contains `h-ad78.png` and the table maps `h.png` → `h-ad78.png`: no local change), `test_to_local_names_rewrites_src_sound_url`;
  - summary: `test_counts_and_summary_fr_en`.
- [ ] **Step 2: run.** FAIL.
- [ ] **Step 3: implement `engine.py`** (dataclasses and pure functions).
- [ ] **Step 4: verify** (the AST safeguard of Task 1 now covers `engine.py`) **and commit.**

---

### Task 5: Anki adapter: reading and applying

**Files:** Create `addon/src/deckdock_addon/adapter.py`, `addon/tests/conftest.py`, `addon/tests/test_adapter.py`.

**Interfaces:**
- Consumes: Tasks 2 to 4.
- Produces:
  - `read_local_state(col, deck: CompiledDeck, sub: Subscription) -> LocalState` reads the notes in **one SQL query** (`select id, guid, mid, flds, tags from notes where guid in (…)`, split into batches of 500), with the fields named through the notetype.
  - `write_media(col, entries: list[tuple[MediaEntry, bytes]], media: dict[str, MediaRecord]) -> dict[str, MediaRecord]` goes through `col.media.write_data(filename, data)` and records the returned name. It **never** touches an existing file.
  - `apply_plan(col, deck: CompiledDeck, sub: Subscription, plan: Plan, *, undo_label: str) -> Subscription`:
    - a single undo entry (`col.add_custom_undo_entry(undo_label)`, then `col.merge_undo_entries(pos)` after each step);
    - **notetypes**: `create` builds the notetype with the name from the Global Constraints, its fields, its templates, its CSS and `kind` (cloze: `type = 1`). With `anki_id` given and absent, we set `nt["id"]` then `col.models.update(nt, preserve_usn=True)`. Otherwise `col.models.add`. `update` updates the templates' `qfmt`, `afmt` and `name` by position, as well as the CSS. `append_fields` adds the fields with `col.models.add_field` then updates as `update` does;
    - **root deck**: we look up `sub.root_deck_anki_id`, then `deck.anki_id`. If it is missing, we create it (`col.decks.id(deck["name"])`). Subdecks are named `"<current root name>::<deck_path>"`;
    - **notes**: `create` sets `note.guid`, fills in the fields (rewritten to local names), the tags and the deck, then checks that the GUID is free (otherwise it becomes `Skipped` and nothing is created); `update` touches only the fields and the tags; `retire` adds the `DeckDock::Deleted` tag;
    - `record` and the updated actions give `received` = `plan.new_received`;
    - the function returns the updated `Subscription` (`installed_version`, `available_version=None`, `notetype_ids`, `root_deck_anki_id`, `received`).
  - `update_subscription(col, sub: Subscription, *, transport, profile_dir: Path, confirmed_full_sync: bool, undo_label: str) -> tuple[Subscription, Plan]` is the **complete pipeline** for one subscription:
    1. re-read `deck.json` without ETag;
    2. `read_local_state`, then `make_plan`;
    3. if `blocked`, or if a confirmation is needed while `confirmed_full_sync` is `False`, apply nothing and return the plan;
    4. download all the plan's media (a failure raises `SourceError`, and the collection is not touched);
    5. `write_media`;
    6. `apply_plan`;
    7. write the full versions.

- [ ] **Step 1: write the failing tests,** on a real temporary collection.
  - `col` fixture: `anki.collection.Collection(str(tmp_path / "c.anki2"))`, closed at the end of the test. The sample decks are built with the Hello World notetypes (copy `deckdock-template/dist/en/deck.json` into `tests/data/` after a `uv run compile` of the template, with a PNG), and the fake transport serves these files.
  - `test_install_creates_notetypes_deck_notes_media`: 3 notes, GUIDs identical to the deck, the notetype name according to the Global Constraints, and the media file present.
  - `test_update_keeps_review_history`: we review a card (`col.sched.answer_card`), change its field on the deck side and update. The field changes, and `revlog` as well as `card.ivl` stay intact.
  - `test_locally_modified_note_untouched` and `test_user_deleted_note_not_recreated`.
  - `test_retired_note_tagged_not_deleted`.
  - `test_changed_image_gets_new_local_name_and_references`: `h.png` changes content, which gives a name `h-…png`. The fields **and** the templates reference the new name, and the note does not show up as locally modified on the next update.
  - `test_append_field_requires_confirmation_then_applies`, checking that `col.scm` changes only after confirmation.
  - `test_blocked_structure_change_applies_nothing`: `col.mod`, the number of notes and `col.scm` are unchanged.
  - `test_whole_update_is_one_undo_step`: after `col.undo()`, the added notes and the updated fields are gone.
  - `test_existing_guid_from_other_source_is_conflict`: a note inserted by hand with the same GUID and another notetype is not touched.
  - `test_network_failure_during_media_changes_nothing` (Review Focus 1).
  - `test_root_deck_renamed_is_followed_and_deleted_is_recreated` (Review Focus 2).
  - `test_5000_notes_install_and_update_under_30s` (Review Focus 3; deck generated in the test).
  - `test_refetches_deck_before_apply` (Review Focus 5): the transport serves version A at check time and version B at application time, and B is what gets applied.
- [ ] **Step 2: run.** FAIL.
- [ ] **Step 3: implement `adapter.py`.**
- [ ] **Step 4: verify and commit.**

---

### Task 6: interface: window, adding, summary, startup

**Files:** Create `addon/src/deckdock_addon/strings.py`, `addon/src/deckdock_addon/ui.py`, `addon/tests/test_strings.py`. Modify `__init__.py` (`register()`).

**Interfaces:**
- Consumes: Tasks 2 to 5.
- Produces:
  - `register() -> None` hooks into `gui_hooks.main_window_did_init` (menu **Tools → DeckDock**), `profile_did_open` (check at startup, delayed by 1.5 s) and `profile_will_close` (we close the dialogs and increment the epoch).
  - **Window**: a table Deck, Edition, Version, Status, and the buttons **Add**, **Check**, **Apply**, **Open source**, **Remove** (§5.7). Removal asks for confirmation ("the deck stays in Anki").
  - **Add**: a URL field, then `fetch_index` for a GitHub source (list of editions) or `fetch_deck` for a base. We reject a duplicate or another edition of the same deck with the message from §5.2, then go straight on to the check and the summary.
  - **Check**: in the background (`QueryOp` without collection) with `fetch_deck(etag)`. We update `available_version` and the status, without applying anything.
  - **Summary and application**: `make_plan` is computed in the background with a read of the collection. The dialog shows `summary_lines`, the expandable list of skipped notes and an "Open in browser" button (`guid:<guid>`). The buttons are **Apply** and **Later**, or **Confirm and apply** if a full sync is needed. Application goes through `CollectionOp` and `update_subscription`. A blocked plan shows its message and a single **OK** button.
  - **Startup**: we check the subscriptions that are due (24 h). If there are updates, a summary dialog opens with one section per subscription.
  - All `SourceError` errors are shown in the Status column via `strings.error_text(code)`.
- [ ] **Step 1: write the failing tests** (`test_strings.py`):
  - each `SourceError` code and each `Skipped.reason` has a non-empty FR text and EN text;
  - the language choice follows Anki's language (`fr_FR` → FR, `de` → EN), like `anki-deckdock/tests/test_strings.py`.
- [ ] **Step 2: run.** FAIL.
- [ ] **Step 3: implement `strings.py` and `ui.py`** reusing the structure of `anki-deckdock/src/ui.py` (epoch, `_busy`, reading and writing the catalog on the main thread, `QueryOp` / `CollectionOp`).
- [ ] **Step 4: verify** the tests, ruff and basedpyright. The interface behavior is checked by hand in Task 8.
- [ ] **Step 5: commit.**

---

### Task 7: template `dist` publication, index and spec

**Files:**
- Modify `deckdock-template/.github/workflows/deck.yml`, `deckdock-template/README.md`, `deckdock-template/AGENTS.md` (one sentence).
- Create `deckdock-template/scripts/make_index.py` and `deckdock-template/tests/test_make_index.py`.
- Modify `deckdock/spec/deckdock-1.md` ("Publishing layout" section).

**Interfaces:**
- Produces:
  - `make_index(dist: Path) -> dict[str, object]`, which returns `{"format": "deckdock-index/1", "editions": [{edition, name, language, version}, …]}` sorted by edition, from `dist/*/deck.json`.
  - `uv run python scripts/make_index.py dist` writes `dist/index.json`.
  - **Workflow:** after `deckdock check` and the artifact upload, a `publish-dist` job or step runs only if `github.event_name == 'push' && github.ref == 'refs/heads/main'`, with `permissions: contents: write`. It:
    1. generates `index.json`;
    2. creates a temporary repo in `dist/` (`git init`, orphan commit "Publish <DECKDOCK_VERSION>" under the name `github-actions[bot]`);
    3. force-pushes it to `refs/heads/dist` with `${{ github.token }}`.
  - **Spec:** a "Publishing layout (optional)" section: `<base>/index.json` (format `deckdock-index/1`, its fields), `<base>/<edition>/deck.json` and `<base>/<edition>/media/<filename>`. Clients read media by percent-encoded filename.
- [ ] **Step 1: write the failing test** `test_make_index_lists_editions_sorted` (in the template), from the `dist/` produced by `compile` in a temporary folder.
- [ ] **Step 2: implement**, then validate the workflow with `uvx check-jsonschema --builtin-schema vendor.github-workflows .github/workflows/deck.yml`.
- [ ] **Step 3: document.** Template README: "After each push to `main`, the `dist` branch contains the compiled deck: subscribe in DeckDock with the repo URL." Also update the spec.
- [ ] **Step 4: verify.** Template: pytest, ruff and basedpyright. Monorepo: pytest of `cli/`. Commit in both repos, without pushing anything.

---

### Task 8: `.ankiaddon` package, acceptance test in Anki and publication (stopping point)

**Files:** Create `addon/scripts/package.py` and `addon/tests/test_package.py`. Modify `.github/workflows/addon.yml` (`package` job that produces the `deckdock-addon` artifact).

- [ ] **Step 1: failing test** `test_package_contains_addon_files_only`. The produced zip contains `__init__.py`, `manifest.json`, `config.json`, all the modules and `vendor/deckdock/**`, but no `__pycache__`, `tests/` or `.venv`. Its name is `deckdock-<version>.ankiaddon`, where the version comes from `pyproject.toml`.
- [ ] **Step 2: implement `package.py`** and the CI job (artifact only, no release).
- [ ] **Step 3: stopping point.** Ask Nayan for approval to push `deckdock` (branch merged into `main`) and `deckdock-template` (with the `dist` publication), then check that CI is green and that the template's `dist` branch contains `index.json`, `fr/deck.json`, `en/deck.json` and the media.
- [ ] **Step 4: manual acceptance test by Nayan** in Anki Desktop 26.09, according to the criterion in design §6:
  1. install the `.ankiaddon`;
  2. paste `https://github.com/NayanChauveau/deckdock-template`, choose `fr`: 3 cards;
  3. review a card, change another one in Anki, then push a change to both in the template;
  4. **Check** then **Apply**: the reviewed card is updated and keeps its history, the locally modified card is flagged and left untouched.

  The feedback from this acceptance test becomes fixes.
