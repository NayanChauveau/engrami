# CrowdAnki UUID adoption Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** an edition may declare `crowdanki_uuid` on its notetypes and root deck, and the add-on adopts the matching CrowdAnki notetype and deck of the collection.

**Architecture:** the format gains one optional string key in two places (spec, schema, checker, types, vendored copy). The add-on resolves it in `adapter.py` only: `adopt_notetypes` maps a deck notetype to the collection notetype carrying the UUID, `_resolve_root` and `read_local_state` find the root deck by it. The engine is unchanged: once mapped, the notetype is handled like an `anki_id` one.

**Tech Stack:** Python 3, Anki 26.9 (`anki` package), pytest, ruff, basedpyright, uv.

**Spec:** `docs/superpowers/specs/2026-12-26-crowdanki-uuid-design.md`

## Global Constraints

- `crowdanki_uuid`: string, non-empty, at most 64 characters, compared exactly; no UUID pattern.
- Library version 0.5.0 ("Added in engrami 0.5.0; readers that ignore it lose nothing").
- Notetype lookup order: remembered id, `anki_id`, Engrami marker, `crowdanki_uuid`. Root deck: remembered id, `anki_id`, `crowdanki_uuid`, name.
- Never take a notetype mapped by another subscription; never guess between candidates.
- Commits only after Nayan's yes, as `Nayan Chauveau <47757645+NayanChauveau@users.noreply.github.com>`, no Claude trailer.

## Review Focus

- A notetype cloned in Anki (same UUID, no notes of the deck) next to the real one: the real one is adopted. Test `test_crowdanki_clone_without_notes_is_ignored`.
- Two candidates both holding deck notes: nothing adopted, notes stay `foreign_note`. Test `test_crowdanki_two_candidates_with_notes_not_adopted`.
- UUID matching a notetype of another subscription: not taken. Test `test_crowdanki_uuid_of_other_subscription_not_taken`.
- UUID notetype with one template fewer than the edition: blocked plan, nothing written. Test `test_crowdanki_structure_mismatch_blocks`.
- Root deck renamed by the user, or two decks with the deck UUID: renamed one used; ambiguous falls back to the name. Tests `test_crowdanki_root_deck_found_by_uuid`, `test_crowdanki_root_deck_ambiguous_uses_name`.

---

### Task 1: Format

**Files:** `spec/engrami-1.md`, `spec/engrami-1.schema.json`, `spec/examples/valid/full.json`, `spec/examples/invalid/{notetype-crowdanki-uuid-empty,deck-crowdanki-uuid-too-long}.json`, `cli/src/engrami/format/{check,types}.py`, `cli/pyproject.toml` (0.5.0), `cli/tests/test_format_check.py`, vendored copy via `addon/scripts/vendor.py`.

- [ ] Failing tests: empty / non-string / 65-char UUID rejected on deck and notetype; 64-char accepted; the key accepted in strict mode.
- [ ] Implement `_DECK_OPTIONAL` / notetype optional key + `_Checker.crowdanki_uuid(obj, where)`; types `crowdanki_uuid: NotRequired[str]`; schema `$defs/crowdankiUuid` (`minLength 1`, `maxLength 64`).
- [ ] Spec section "Attaching to an existing deck" extended; run `uv run pytest` in `cli/`, re-vendor.

### Task 2: Add-on notetype adoption

**Files:** `addon/src/engrami_addon/adapter.py`, `addon/tests/test_adapter.py`.

- [ ] Helper `crowdanki_install(col, deck) -> dict[str, int]` in the test: notetype with random id and `crowdanki_uuid`, the deck's notes added with it, a review answered.
- [ ] Failing test `test_crowdanki_install_is_adopted_with_history`: after `run`, `notetype_ids["basic"]` is the CrowdAnki id, note count unchanged, card ivl/reps/revlog unchanged, `plan.counts.created == 0`, no `foreign_note`; an edition "2" changing a field updates the note.
- [ ] Implement `_find_by_crowdanki_uuid(col, deck, nt, exclude) -> int | None` (candidates filtered by `exclude`; one → it; several → the only one holding notes whose GUID is in the edition, else None) and call it last in `adopt_notetypes`.
- [ ] Review Focus tests above (clone, two candidates, other subscription, structure mismatch).

### Task 3: Add-on root deck

- [ ] Failing tests `test_crowdanki_root_deck_found_by_uuid`, `test_crowdanki_root_deck_ambiguous_uses_name`.
- [ ] Implement `_deck_by_crowdanki_uuid(col, uuid) -> int | None` (single non-filtered deck) in `_resolve_root` and `read_local_state`.

### Task 4: Verification

- [ ] `uv run pytest`, `uv run ruff check`, `uv run ruff format --check`, `uv run basedpyright` in `cli/` and `addon/`.
