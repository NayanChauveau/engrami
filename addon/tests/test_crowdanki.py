"""Adoption of a deck installed with CrowdAnki or Brain Brew (`crowdanki_uuid`).

CrowdAnki gives the notetype and the deck a random Anki id in every collection
and keeps a stable `crowdanki_uuid` key in both dicts. The collections below
are built the way CrowdAnki leaves them.
"""

from __future__ import annotations

from pathlib import Path
from typing import cast

from anki.collection import Collection
from anki.decks import DeckId
from anki.models import NotetypeId
from anki.notes import Note as AnkiNote
from engrami.format import CompiledDeck

from engrami_addon.store import Subscription
from tests.conftest import FakeServer, basic_note, build_deck, png_bytes
from tests.test_adapter import must_note, other_deck, other_sub, run, scalar

NT_UUID = "43e2586a-9a65-11e8-a777-a0481cc15658"
DECK_UUID = "43c5ba66-9a65-11e8-90c9-a0481cc15658"


def crowdanki_deck(version: str = "1") -> CompiledDeck:
    """The Hello World deck whose basic notetype and root deck declare their UUID."""
    deck = build_deck(version)
    deck["notetypes"][0]["crowdanki_uuid"] = NT_UUID
    deck["deck"]["crowdanki_uuid"] = DECK_UUID
    return deck


def crowdanki_notetype(
    col: Collection,
    *,
    name: str = "Hello (CrowdAnki)",
    templates: int = 1,
    fields: tuple[str, ...] = ("Front", "Back"),
) -> int:
    """A notetype as CrowdAnki imports it: random id, own name, the UUID key."""
    mm = col.models
    nt = mm.new(name)
    nt["crowdanki_uuid"] = NT_UUID
    for field in fields:
        mm.add_field(nt, mm.new_field(field))
    for i in range(templates):
        template = mm.new_template(f"Card {i + 1}")
        template["qfmt"] = "OLD {{Front}}" + ("" if i == 0 else f" {i}")
        template["afmt"] = "OLD {{Back}}"
        mm.add_template(nt, template)
    return int(mm.add(nt).id)


def crowdanki_root(col: Collection, name: str = "Hello World") -> int:
    did = col.decks.id(name)
    assert did is not None
    deck = col.decks.get(did)
    assert deck is not None
    deck["crowdanki_uuid"] = DECK_UUID
    col.decks.save(deck)
    return int(did)


def add_basic(col: Collection, mid: int, did: int, guid: str) -> AnkiNote:
    """A note of the CrowdAnki install, with the fields the edition publishes."""
    nt = col.models.get(NotetypeId(mid))
    assert nt is not None
    note = col.new_note(nt)
    note.guid = guid
    note["Front"] = "Hello"
    note["Back"] = 'World <img src="h.png">'
    note.tags = ["hello"]
    _ = col.add_note(note, DeckId(did))
    return note


def review(col: Collection, note: AnkiNote) -> tuple[int, int, int]:
    """Answer the note's first card once; return (card id, ivl, reps)."""
    card = note.cards()[0]
    card.start_timer()
    _ = col.sched.answerCard(card, 3)
    card.load()
    return card.id, card.ivl, card.reps


def crowdanki_install(col: Collection) -> tuple[int, int, AnkiNote]:
    """Notetype, root deck and one reviewed note, as left by a CrowdAnki import."""
    _ = col.media.write_data("h.png", png_bytes())
    mid = crowdanki_notetype(col)
    did = crowdanki_root(col)
    note = add_basic(col, mid, did, "hw-basic-1")
    return mid, did, note


def test_crowdanki_install_is_adopted_with_history(
    col: Collection, server: FakeServer, sub: Subscription, profile_dir: Path
) -> None:
    mid, did, note = crowdanki_install(col)
    cid, ivl, reps = review(col, note)
    server.publish(crowdanki_deck())

    new_sub, plan = run(col, server, sub, profile_dir)

    assert new_sub.notetype_ids["basic"] == mid
    assert new_sub.root_deck_anki_id == did
    assert plan.skipped == ()
    assert plan.counts.created == 2  # the reversed and cloze notes only
    assert scalar(col, "select count() from notes where guid = 'hw-basic-1'") == 1
    assert "hw-basic-1" in new_sub.received
    kept = must_note(col, "hw-basic-1")
    assert (kept.id, kept.mid) == (note.id, mid)
    card = kept.cards()[0]
    assert (card.id, card.ivl, card.reps) == (cid, ivl, reps)
    assert scalar(col, "select count() from revlog where cid = ?", cid) == 1
    nt = col.models.get(NotetypeId(mid))
    assert nt is not None
    assert nt["name"] == "Hello (CrowdAnki)"  # the user's name is kept
    assert nt["tmpls"][0]["qfmt"] == "{{Front}}"  # the edition's templates

    deck = crowdanki_deck("2")
    deck["notes"][0]["fields"]["Front"] = "Hello again"
    server.publish(deck)
    updated, plan2 = run(col, server, new_sub, profile_dir)

    assert plan2.counts.updated == 1
    assert must_note(col, "hw-basic-1")["Front"] == "Hello again"
    card.load()
    assert (card.ivl, card.reps) == (ivl, reps)
    assert updated.notetype_ids["basic"] == mid


def test_without_crowdanki_uuid_the_install_stays_foreign(
    col: Collection, server: FakeServer, sub: Subscription, profile_dir: Path
) -> None:
    mid, _, _ = crowdanki_install(col)

    new_sub, plan = run(col, server, sub, profile_dir)  # build_deck: no UUID

    assert new_sub.notetype_ids["basic"] != mid
    assert [(s.guid, s.reason) for s in plan.skipped] == [
        ("hw-basic-1", "foreign_note")
    ]


def test_crowdanki_clone_without_notes_is_ignored(
    col: Collection, server: FakeServer, sub: Subscription, profile_dir: Path
) -> None:
    mid, _, _ = crowdanki_install(col)
    clone_id = crowdanki_notetype(col, name="Hello (CrowdAnki)-copy")
    server.publish(crowdanki_deck())

    new_sub, plan = run(col, server, sub, profile_dir)

    assert new_sub.notetype_ids["basic"] == mid
    assert plan.skipped == ()
    left = col.models.get(NotetypeId(clone_id))
    assert left is not None
    assert left["tmpls"][0]["qfmt"] == "OLD {{Front}}"


def test_crowdanki_single_notetype_without_notes_is_not_adopted(
    col: Collection, server: FakeServer, sub: Subscription, profile_dir: Path
) -> None:
    mid = crowdanki_notetype(col)
    server.publish(crowdanki_deck())

    new_sub, plan = run(col, server, sub, profile_dir)

    assert new_sub.notetype_ids["basic"] != mid
    assert must_note(col, "hw-basic-1").mid == new_sub.notetype_ids["basic"]
    assert plan.counts.created == 3
    left = col.models.get(NotetypeId(mid))
    assert left is not None
    assert left["tmpls"][0]["qfmt"] == "OLD {{Front}}"


def french_crowdanki_deck() -> CompiledDeck:
    """The French edition: same shared UUIDs and root deck, its own note GUIDs.

    As in a multi-language CrowdAnki deck: every language declares the English
    notetype UUID, and the languages never share a GUID.
    """
    deck = crowdanki_deck()
    deck["deck"]["edition"] = "fr"
    deck["deck"]["language"] = ["fr"]
    for note in deck["notes"]:
        note["guid"] = note["guid"] + "-fr"
    deck["notes"][0]["fields"] = {"Front": "Bonjour", "Back": 'Monde <img src="h.png">'}
    return deck


def test_english_install_not_adopted_by_french_edition(
    col: Collection, server: FakeServer, sub: Subscription, profile_dir: Path
) -> None:
    mid, _, note = crowdanki_install(col)
    cid, ivl, reps = review(col, note)
    server.publish(french_crowdanki_deck())

    new_sub, plan = run(col, server, sub, profile_dir)

    assert new_sub.notetype_ids["basic"] != mid
    assert plan.skipped == ()
    assert plan.counts.created == 3
    assert must_note(col, "hw-basic-1-fr").mid == new_sub.notetype_ids["basic"]
    assert scalar(col, "select count() from notes where mid = ?", mid) == 1
    kept = must_note(col, "hw-basic-1")
    assert (kept.id, kept.mid) == (note.id, mid)
    assert (kept["Front"], kept["Back"]) == ("Hello", 'World <img src="h.png">')
    card = kept.cards()[0]
    assert (card.id, card.ivl, card.reps) == (cid, ivl, reps)
    assert "hw-basic-1" not in new_sub.received
    nt = col.models.get(NotetypeId(mid))
    assert nt is not None
    assert nt["name"] == "Hello (CrowdAnki)"
    assert nt["tmpls"][0]["qfmt"] == "OLD {{Front}}"  # not rewritten


def test_english_install_adopted_by_english_edition_with_shared_uuid(
    col: Collection, server: FakeServer, sub: Subscription, profile_dir: Path
) -> None:
    mid, _, note = crowdanki_install(col)
    cid, ivl, reps = review(col, note)
    server.publish(crowdanki_deck())

    new_sub, plan = run(col, server, sub, profile_dir)

    assert new_sub.notetype_ids["basic"] == mid
    assert plan.skipped == ()
    kept = must_note(col, "hw-basic-1")
    assert (kept.id, kept.mid) == (note.id, mid)
    card = kept.cards()[0]
    assert (card.id, card.ivl, card.reps) == (cid, ivl, reps)
    assert "hw-basic-1" in new_sub.received


def test_crowdanki_two_candidates_with_notes_not_adopted(
    col: Collection, server: FakeServer, sub: Subscription, profile_dir: Path
) -> None:
    mid, did, _ = crowdanki_install(col)
    second = crowdanki_notetype(col, name="Hello (CrowdAnki) 2")
    deck = crowdanki_deck()
    deck["notes"].append(basic_note("hw-basic-2", "Hello", 'World <img src="h.png">'))
    _ = add_basic(col, second, did, "hw-basic-2")
    server.publish(deck)

    new_sub, plan = run(col, server, sub, profile_dir)

    assert new_sub.notetype_ids["basic"] not in (mid, second)
    assert sorted((s.guid, s.reason) for s in plan.skipped) == [
        ("hw-basic-1", "foreign_note"),
        ("hw-basic-2", "foreign_note"),
    ]


def test_crowdanki_uuid_of_other_subscription_not_taken(
    col: Collection, server: FakeServer, sub: Subscription, profile_dir: Path
) -> None:
    deck_b = other_deck()
    deck_b["notetypes"][0]["crowdanki_uuid"] = NT_UUID
    server_b = FakeServer()
    server_b.publish(deck_b, png_bytes())
    mid, did, _ = crowdanki_install(col)  # holds hw-basic-1 of this edition
    _ = add_basic(col, mid, did, "other-1")  # and a note of the other deck
    sub_b, _ = run(col, server_b, other_sub(), profile_dir)
    assert sub_b.notetype_ids["basic"] == mid

    server.publish(crowdanki_deck())
    new_sub, plan = run(col, server, sub, profile_dir)

    assert new_sub.notetype_ids["basic"] != mid
    assert [(s.guid, s.reason) for s in plan.skipped] == [
        ("hw-basic-1", "foreign_note")
    ]
    assert must_note(col, "hw-basic-1").mid == mid
    assert must_note(col, "other-1").mid == mid


def test_crowdanki_structure_mismatch_blocks(
    col: Collection, server: FakeServer, sub: Subscription, profile_dir: Path
) -> None:
    mid = crowdanki_notetype(col, templates=2)
    did = crowdanki_root(col)
    _ = add_basic(col, mid, did, "hw-basic-1")
    server.publish(crowdanki_deck())
    count = col.note_count()

    returned, plan = run(col, server, sub, profile_dir)

    assert plan.blocked is not None
    assert "a card template was added or removed" in plan.blocked
    assert returned == sub
    assert col.note_count() == count


def test_crowdanki_root_deck_found_by_uuid(
    col: Collection, server: FakeServer, sub: Subscription, profile_dir: Path
) -> None:
    did = crowdanki_root(col, "My Geography")
    server.publish(crowdanki_deck())

    new_sub, _ = run(col, server, sub, profile_dir)

    assert new_sub.root_deck_anki_id == did
    added = must_note(col, "hw-reversed-1")
    assert {col.decks.name(c.did) for c in added.cards()} == {
        "My Geography::Vocabulary"
    }
    assert col.decks.id_for_name("Hello World") is None


def test_crowdanki_root_deck_ambiguous_uses_name(
    col: Collection, server: FakeServer, sub: Subscription, profile_dir: Path
) -> None:
    _ = crowdanki_root(col, "Copy A")
    _ = crowdanki_root(col, "Copy B")
    server.publish(crowdanki_deck())

    new_sub, _ = run(col, server, sub, profile_dir)

    assert new_sub.root_deck_anki_id is not None
    assert col.decks.name(DeckId(new_sub.root_deck_anki_id)) == "Hello World"


# --- a CrowdAnki import over an Engrami install ---------------------------------


def crowdanki_reimport(
    col: Collection, guids: list[str], fields: tuple[str, ...] = ("Front", "Back")
) -> int:
    """What a CrowdAnki import does to notes Engrami installed.

    It finds no notetype with its `crowdanki_uuid`, creates its own, and moves
    the notes of its deck.json to it with "Change Note Type"
    (`handle_model_update`): same note ids, same cards, review history kept.
    """
    mid = crowdanki_notetype(col, fields=fields)
    new = col.models.get(NotetypeId(mid))
    assert new is not None
    for guid in guids:
        note = must_note(col, guid)
        old = col.models.get(note.mid)
        assert old is not None
        count = len(cast(list[object], old["flds"]))
        fmap: dict[int, int | None] = {i: i for i in range(count)}
        col.models.change(old, [note.id], new, fmap, {0: 0})
    return mid


def two_basic_deck(version: str = "1") -> CompiledDeck:
    deck = crowdanki_deck(version)
    deck["notes"].append(basic_note("hw-basic-2", "Bye", "Moon"))
    return deck


def test_followed_notes_moved_by_crowdanki_are_still_updated(
    col: Collection, server: FakeServer, sub: Subscription, profile_dir: Path
) -> None:
    server.publish(crowdanki_deck(), png_bytes())
    sub1, _ = run(col, server, sub, profile_dir)
    engrami_mid = sub1.notetype_ids["basic"]
    note = must_note(col, "hw-basic-1")
    cid, ivl, reps = review(col, note)
    ca_mid = crowdanki_reimport(col, ["hw-basic-1"])
    assert ca_mid != engrami_mid

    deck = crowdanki_deck("2")
    deck["notes"][0]["fields"]["Front"] = "Hello again"
    deck["notes"].append(basic_note("hw-basic-3", "New", "note"))
    server.publish(deck)
    sub2, plan = run(col, server, sub1, profile_dir)

    assert plan.skipped == ()
    assert plan.counts.updated == 1
    assert sub2.notetype_ids["basic"] == ca_mid
    kept = must_note(col, "hw-basic-1")
    assert (kept.id, kept.mid, kept["Front"]) == (note.id, ca_mid, "Hello again")
    card = kept.cards()[0]
    assert (card.id, card.ivl, card.reps) == (cid, ivl, reps)
    # New notes go to the note type CrowdAnki uses, so its next import moves nothing.
    assert must_note(col, "hw-basic-3").mid == ca_mid
    assert scalar(col, "select count() from notes where guid = 'hw-basic-1'") == 1

    server.publish(deck)
    sub3, plan3 = run(col, server, sub2, profile_dir)
    assert plan3.skipped == ()
    assert (plan3.counts.created, plan3.counts.updated) == (0, 0)
    assert sub3.notetype_ids["basic"] == ca_mid


def test_notes_left_on_the_engrami_notetype_are_still_updated(
    col: Collection, server: FakeServer, sub: Subscription, profile_dir: Path
) -> None:
    server.publish(two_basic_deck(), png_bytes())
    sub1, _ = run(col, server, sub, profile_dir)
    engrami_mid = sub1.notetype_ids["basic"]
    # The CrowdAnki release is older: it lacks hw-basic-2, which stays put.
    ca_mid = crowdanki_reimport(col, ["hw-basic-1"])

    deck = two_basic_deck("2")
    deck["notes"][0]["fields"]["Front"] = "Hello again"
    deck["notes"][3]["fields"]["Front"] = "Bye again"
    server.publish(deck)
    sub2, plan = run(col, server, sub1, profile_dir)

    assert plan.skipped == ()
    assert plan.counts.updated == 2
    assert sub2.notetype_ids["basic"] == ca_mid
    assert must_note(col, "hw-basic-1")["Front"] == "Hello again"
    left = must_note(col, "hw-basic-2")
    assert (left.mid, left["Front"]) == (engrami_mid, "Bye again")


def test_crowdanki_notetype_with_other_fields_is_not_followed(
    col: Collection, server: FakeServer, sub: Subscription, profile_dir: Path
) -> None:
    server.publish(crowdanki_deck(), png_bytes())
    sub1, _ = run(col, server, sub, profile_dir)
    engrami_mid = sub1.notetype_ids["basic"]
    ca_mid = crowdanki_reimport(col, ["hw-basic-1"], fields=("Front", "Back", "Note"))

    server.publish(crowdanki_deck("2"))
    sub2, plan = run(col, server, sub1, profile_dir)

    assert sub2.notetype_ids["basic"] == engrami_mid
    assert [(s.guid, s.reason) for s in plan.skipped] == [
        ("hw-basic-1", "modified_locally")
    ]
    assert must_note(col, "hw-basic-1").mid == ca_mid


def test_without_crowdanki_uuid_a_moved_note_is_not_followed(
    col: Collection, server: FakeServer, sub: Subscription, profile_dir: Path
) -> None:
    server.publish(build_deck(), png_bytes())
    sub1, _ = run(col, server, sub, profile_dir)
    engrami_mid = sub1.notetype_ids["basic"]
    _ = crowdanki_reimport(col, ["hw-basic-1"])

    server.publish(build_deck("2"))
    sub2, plan = run(col, server, sub1, profile_dir)

    assert sub2.notetype_ids["basic"] == engrami_mid
    assert [(s.guid, s.reason) for s in plan.skipped] == [
        ("hw-basic-1", "modified_locally")
    ]


def test_crowdanki_notetype_of_other_subscription_is_not_taken(
    col: Collection, server: FakeServer, sub: Subscription, profile_dir: Path
) -> None:
    server.publish(crowdanki_deck(), png_bytes())
    sub1, _ = run(col, server, sub, profile_dir)
    engrami_mid = sub1.notetype_ids["basic"]
    ca_mid = crowdanki_reimport(col, ["hw-basic-1"])
    deck_b = other_deck()
    deck_b["notetypes"][0]["crowdanki_uuid"] = NT_UUID
    server_b = FakeServer()
    server_b.publish(deck_b, png_bytes())
    did = col.decks.id("Other")
    assert did is not None
    _ = add_basic(col, ca_mid, int(did), "other-1")
    sub_b, _ = run(col, server_b, other_sub(), profile_dir)
    assert sub_b.notetype_ids["basic"] == ca_mid

    server.publish(crowdanki_deck("2"))
    sub2, plan = run(col, server, sub1, profile_dir)

    assert sub2.notetype_ids["basic"] == engrami_mid
    assert [(s.guid, s.reason) for s in plan.skipped] == [
        ("hw-basic-1", "modified_locally")
    ]
