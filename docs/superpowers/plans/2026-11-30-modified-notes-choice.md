# Notes modified on both sides — implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** in the update window, each note modified by the learner **and** by the author gets decided: keep my version, take the new one, or keep and never ask again (protected note).

**Architecture:** the pure engine (`engine.py`) receives the choices and produces displayable conflicts; the subscription (`store.py`) keeps the list of protected notes in the synced catalog; the adapter (`adapter.py`) passes the choices through to the applied plan; the interface (`ui.py`) displays the conflicts and collects the choices.

**Tech Stack:** Python 3.13, aqt/anki 26.9.4 (PyQt6), pytest, ruff, basedpyright (`uv run --locked …` in `addon/`).

**Spec:** `docs/superpowers/specs/2026-11-30-modified-notes-choice-design.md`

## Global Constraints

- Only **real conflicts** are reported: local ≠ received **and** new ≠ received (`fingerprint` hashes).
- Default choice: **keep my version**.
- "Keep my version" and "Never ask me again" move the received base forward (`received[guid] = new fingerprint`).
- "Take the new one" = normal update (`_update`), in the same undoable operation; history intact.
- Protected notes: a list of GUIDs in the subscription, serialized in the catalog (collection config); an old catalog without the key loads with an empty list.
- Notetype conflicts, `foreign_note`, `no_base_conflict`, `deleted_locally`: unchanged.
- FR and EN labels in `strings.py`; never "plugin" in French.
- Relative imports in the package (1.0.1 requires it: AnkiWeb folder `33416300`).

## Review Focus

- Note protected then deleted locally: stays `deleted_locally` (never recreated), the protection recreates nothing.
- "Take the new one" chosen while the note changed between the summary and the application: the plan is rebuilt at application time; if the note is no longer in conflict (same fingerprint as the new one), no surprise overwrite.
- Note modified only by the learner: no line in "Skipped notes", base unchanged (test in task 1).
- Catalog coming from another computer with `protected`: the protection applies here too (loading test, task 2).
- Choice for a GUID that is not in conflict: ignored (test in task 1).

---

### Task 1: The engine decides with the choices

**Files:**
- Modify: `addon/src/engrami_addon/engine.py` (types, `_Builder.note`, `make_plan`, `Plan`, `summary_lines` unchanged except for counts)
- Test: `addon/tests/test_engine.py`

**Interfaces:**
- Produces: `Choice = Literal["mine", "new", "never"]`; `@dataclass(frozen=True) class Conflict: guid: str; preview: str; mine: dict[str, str]; new: dict[str, str]; field_order: tuple[str, ...]`; `Plan.conflicts: tuple[Conflict, ...] = ()`; `Plan.newly_protected: frozenset[str] = frozenset()`; `make_plan(deck, sub, local, latest=None, choices: Mapping[str, Choice] | None = None) -> Plan`; `conflict_rows(c: Conflict) -> list[tuple[str, str, str, bool]]` (field, my version as text, new one as text, different) in `engine.py`.
- Consumes: `Subscription.protected: tuple[str, ...]` (task 2; add the field in this task already with default `()` if needed for the tests, serialization stays in task 2).

- [ ] **Step 1: tests (failing)**
  - `test_modified_only_locally_is_silent`: local ≠ received, new == received → no `skipped`, no conflict, `new_received["g1"] == rec()`.
  - `test_both_modified_is_a_conflict_kept_by_default`: local ≠ received, new ≠ received, no choice → one `Conflict("g1", …, mine=…, new=…)`, still a `Skipped(…, "modified_locally", …)` ("skipped" count), `new_received["g1"] == rec()` (old base), no action.
  - `test_choice_new_updates_the_note`: choice `"new"` → one `NoteAction("update", "g1", …)`, `new_received` = new fingerprint, no conflict.
  - `test_choice_mine_moves_the_base`: choice `"mine"` → no action, `new_received["g1"]` = new fingerprint, no conflict or skipped.
  - `test_choice_never_protects`: choice `"never"` → like `mine` and `plan.newly_protected == {"g1"}`.
  - `test_protected_note_is_never_updated_nor_reported`: `sub.protected == ("g1",)`, real conflict → no action, no conflict/skipped, base = new fingerprint.
  - `test_choice_for_a_note_not_in_conflict_is_ignored`: choice `"new"` on a note not modified locally → normal update identical to the plan without choices.
  - `test_conflict_rows_marks_differing_fields`: `conflict_rows` → `[("Front", "my edit", "Hello", True), ("Back", "a", "a", False)]` (HTML stripped `preview`-style, no truncation).
  - Replace `test_skip_modified_locally` with the tests above (its case becomes "modified only locally").
- [ ] **Step 2:** `uv run --locked pytest -q tests/test_engine.py` → FAIL (names missing).
- [ ] **Step 3:** implement in the `prev is not None` branch of `_Builder.note`, only when `same_notetype`; `not same_notetype` keeps the current skip. Order: protected → silent; new == received → silent (base = prev); choice `new`/`mine`/`never`; otherwise conflict + skip.
- [ ] **Step 4:** `uv run --locked pytest -q` → all green; `ruff check`, `ruff format --check`, `basedpyright` → 0.
- [ ] **Step 5:** commit `feat(addon): only real conflicts are reported; choices decide them`.

### Task 2: The subscription keeps the protected notes

**Files:**
- Modify: `addon/src/engrami_addon/store.py` (`Subscription.protected`, `_dump_subscription`, loading)
- Test: `addon/tests/test_store.py`

**Interfaces:**
- Produces: `Subscription.protected: tuple[str, ...] = ()`, serialized as a sorted list under `"protected"`; loaded from a list of strings (rejected with `ValueError("protected")` otherwise); missing key → `()`.

- [ ] **Step 1: tests** `test_protected_round_trip` (dump then load = same sorted tuple); `test_old_catalog_without_protected_loads`; `test_protected_must_be_strings` (`[1]` → `ValueError`).
- [ ] **Step 2:** FAIL. **Step 3:** implement. **Step 4:** suite green + ruff + basedpyright.
- [ ] **Step 5:** commit `feat(addon): protected notes are part of the synced catalog`.

### Task 3: The choices go all the way to the application

**Files:**
- Modify: `addon/src/engrami_addon/adapter.py` (`_plan`, `preview_plan`, `apply_download`, `update_subscription`)
- Test: `addon/tests/test_adapter.py` (temporary collection, like the existing tests)

**Interfaces:**
- Produces: `apply_download(..., choices: Mapping[str, Choice] | None = None)` and `preview_plan(col, deck, sub, choices=None)`; the returned subscription has `protected = tuple(sorted(set(sub.protected) | plan.newly_protected))`.

- [ ] **Step 1: tests** `test_apply_take_new_updates_a_locally_edited_note_and_keeps_reviews` (note reviewed then modified locally, new version, choice `new` → fields = new version, reviews intact); `test_apply_never_protects_and_next_update_is_silent` (choice `never` → `protected == ("g…",)`, a 3rd version from the author does not modify the note and the plan has neither conflict nor skipped).
- [ ] **Step 2:** FAIL. **Step 3:** implement (pass `choices` to `make_plan`; set `protected` on `staged`). **Step 4:** green.
- [ ] **Step 5:** commit `feat(addon): apply the choices made in the summary`.

### Task 4: The update window and releasing protection

**Files:**
- Modify: `addon/src/engrami_addon/ui.py` (`Review.choices`, conflicts section, `_apply_next`, manager), `addon/src/engrami_addon/strings.py`
- Test: `addon/tests/test_ui_logic.py`, `addon/tests/test_strings.py`

**Interfaces:**
- Produces: `Review.choices: dict[str, Choice]` (empty default = keep); labels `CONFLICTS_TOGGLE` (« Modifiées par vous et par l'auteur ({count}) » / "Changed by you and by the author ({count})"), `CHOICE_MINE` (« Garder ma version » / "Keep my version"), `CHOICE_NEW` (« Prendre la nouvelle » / "Take the new one"), `CHOICE_NEVER` (« Garder ma version et ne plus me demander » / "Keep mine and never ask again"), `MINE_COLUMN` (« Ma version » / "My version"), `NEW_COLUMN` (« Nouvelle version » / "New version"), `FIELD_COLUMN` (« Champ » / "Field"), `PROTECTED_RELEASE` (« Ne plus protéger {count} note(s) » / "Stop protecting {count} note(s)").
- Consumes: `Plan.conflicts`, `conflict_rows`, `apply_download(choices=…)`, `Subscription.protected`.

- [ ] **Step 1: tests** `test_review_choices_default_to_mine` (a fresh `Review` → `choices == {}`); `test_strings_have_conflict_labels_in_both_languages` (each key above in FR and EN, no "plugin").
- [ ] **Step 2:** FAIL. **Step 3:** collapsed section under the summary: for each conflict, the preview, a "Compare" button that shows a 3-column table (differing fields in bold), and a drop-down list of the three choices that writes into `review.choices`; `_apply_next` passes `choices=review.choices`; in the manager, one button per protected subscription that empties `protected` (`_update_subscription`).
- [ ] **Step 4:** suite green, ruff, basedpyright; real Anki e2e if present in CI.
- [ ] **Step 5:** commit `feat(addon): decide changed notes in the update window`.

### Task 5: Version, release

- [ ] Version `1.1.0` (`pyproject.toml`, `uv lock`, package version test); commit `chore(addon): 1.1.0`.
- [ ] PR, green CI, merge, tag `addon-v1.1.0` (release); upload of the package to the AnkiWeb listing 33416300; update of the owner's Anki (Anki closed, folder `33416300`, `meta.json` kept).
