# Adopting CrowdAnki and Brain Brew installations (`crowdanki_uuid`)

Approved by Nayan on December 26, 2026.

## Why

CrowdAnki gives the note model and the deck a random Anki id in each collection. The add-on only recognizes an existing model by `anki_id` or by its own marker, so a learner who installed a deck through CrowdAnki and subscribes to it sees all their notes skipped (`foreign_note`). Yet CrowdAnki keeps a stable key, `crowdanki_uuid`, at the top level of the model and deck dict (`crowd_anki/utils/uuid.py`, `json_serializable.py`, CrowdAnki `861eb91`).

## Goals and non-goals

- A subscription takes over the CrowdAnki model, and so the existing notes with their history; the following editions apply normally.
- Non-goal: writing `crowdanki_uuid` into what Engrami creates; changing how notes that already differ from the edition are handled at the first subscription (`no_base_conflict`, unchanged).
- Anti-goal: taking a model from another subscription, or guessing between several candidates.

## Approaches

- **A (chosen)**: `notetypes[].crowdanki_uuid` and `deck.crowdanki_uuid`, optional strings, same name as in CrowdAnki, modeled on `anki_id`.
- B: a generic `match: {…}` object, oversized for one case.
- C: recognition by name, without changing the format; fragile (renames, duplicates).

## Format

- `crowdanki_uuid`: non-empty string, at most 64 characters, compared as is (no shape check: the UUID of some CrowdAnki decks is not RFC-valid). Added in engrami 0.5.0; a reader that ignores it loses nothing (non-strict readers: add-on, hub).
- Spec, JSON schema, validator, types, `full.json`, invalid examples.

## Add-on

- Model: remembered id, then `anki_id`, then Engrami marker, then `crowdanki_uuid`. The ids of other subscriptions are excluded. Several candidates: the one that already contains notes of the edition if it is the only one, otherwise no adoption.
- Incompatible structure after adoption: plan blocked with the usual message (as with `anki_id`).
- Root deck: remembered id, `anki_id`, `crowdanki_uuid` (a single non-filtered deck), then name.

## Tests

A collection that simulates a CrowdAnki installation (UUID present, random id, reviews): adoption without duplicates, history kept, next update applied. Ambiguities, model from another subscription, renamed deck, validator and schema.
