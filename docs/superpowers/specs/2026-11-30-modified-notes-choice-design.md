# Notes modified on both sides: keep, take, stop asking (2026-11-30)

Short design, approved by the owner on 2026-11-30 (« ok »). Add-on roadmap, item 1.

## Intent

When the learner has modified a note in Anki and the author changes it too, the learner chooses:
**Keep my version**, **Take the new one**, or **Keep my version and stop asking me**
(the note is protected). Today a modified note is never updated and reappears in
"Skipped notes" at every update, even when the author has not touched it.

## What is decided

1. **Only real conflicts are flagged**: the local note differs from the received version **and**
   the author's new version also differs from the received version. A note modified only
   by the learner stays theirs, with nothing flagged (its received base does not move).
2. **In the update window**, each conflict shows the learner's version and the
   new one, side by side, field by field (the differing fields highlighted), with the three
   choices. Without an explicit choice, the note is not touched and will be offered again at the next
   update (today's behavior); a choice only holds for the two versions shown
   (if the author republishes or the learner modifies the note again in the meantime, it is offered again).
   The same change made on both sides is not a conflict.
3. **Take the new one**: the note is updated when applying, like a normal update
   (the deck's fields and tags, review history intact), in the same undoable operation.
4. **Keep my version**: the note is not touched; the received version moves forward (the new one becomes
   the base), so the note is asked about again only if the author changes it again.
5. **Stop asking me**: the note is protected in this subscription (list of GUIDs in the
   catalog, hence synced between computers through the collection configuration). It is
   never again updated or flagged; its received base moves forward. **Release protected notes** in
   Tools › Engrami (per subscription) returns them to the normal rule.
6. Same rule for decks followed through the account (same engine, same window).

## Approaches

- **Chosen: two columns (my version / the new one).** The add-on only keeps a fingerprint of
  the received version, not its text: we compare what we have.
- Rejected for now: the real three-way comparison (with the author's old version). It
  would require storing the text of each received note (the received file grows accordingly, ~a few MB
  for 3,500 notes). To revisit if the need shows up.
- Rejected: a separate "notes to decide" window. The natural moment is the update, which
  already shows the skipped notes.

## Non-goals

Field-by-field merging, editing in the window, comparing tags, notetype conflicts
("note already present elsewhere", "without base": unchanged, still flagged).

## Anti-goals

Overwriting a local change without an explicit choice; touching the review history.

## Left to the builder

The exact shape of the widgets (Qt), the label texts in `strings.py` (FR/EN), the storage
format of the protected list, the rendering of the text (HTML stripped, media named).
