"""The pure (non-Qt) helpers of ui.py."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from engrami.format import CompiledDeck

from engrami_addon import engine, ui
from engrami_addon.follow_sync import RemoteFollow
from engrami_addon.sources import FetchedDeck, Response, SourceError, parse_source
from engrami_addon.store import Subscription
from tests.conftest import build_deck

NOW = datetime(2026, 11, 24, 12, 0, tzinfo=UTC)


def _sub(**overrides: object) -> Subscription:
    data: dict[str, object] = {
        "id": "s1",
        "source_url": "https://github.com/o/r",
        "base_url": "https://example.test/en/",
        "deck_id": "hello-world",
        "edition": "en",
        "name": "Hello World",
    }
    data.update(overrides)
    return Subscription(**data)  # pyright: ignore[reportArgumentType]


def _plan(deck: CompiledDeck, sub: Subscription) -> engine.Plan:
    return engine.make_plan(deck, sub, engine.LocalState({}, {}, False))


def test_due_subscriptions() -> None:
    fresh = _sub(id="a", last_checked_at=(NOW - timedelta(hours=1)).isoformat())
    stale = _sub(id="b", last_checked_at=(NOW - timedelta(hours=25)).isoformat())
    never = _sub(id="c")
    corrupt = _sub(id="d", last_checked_at="not a date")
    due = ui.due_subscriptions([fresh, stale, never, corrupt], NOW, 24)
    assert [s.id for s in due] == ["b", "c", "d"]


def test_check_interval_reads_the_config_with_a_default() -> None:
    assert ui.check_interval_hours({"check_interval_hours": 6}) == 6
    assert ui.check_interval_hours(None) == 24
    assert ui.check_interval_hours({"check_interval_hours": "x"}) == 24
    assert ui.check_interval_hours({"check_interval_hours": 0}) == 24
    assert ui.check_interval_hours({"check_interval_hours": True}) == 24


def test_apply_check_success_records_the_available_version() -> None:
    deck = build_deck()
    version = deck["deck"]["version"]
    out = ui.apply_check(
        _sub(installed_version="old", last_error="http_error"),
        FetchedDeck(deck, "etag-1"),
        "T",
    )
    assert (out.available_version, out.etag, out.last_error) == (
        version,
        "etag-1",
        None,
    )
    assert out.last_checked_at == "T"
    same = ui.apply_check(_sub(installed_version=version), FetchedDeck(deck, None), "T")
    # The version seen on the server is kept even when it is the installed one,
    # so an undo of the apply shows the update again.
    assert same.available_version == version


def test_apply_check_unchanged_keeps_the_known_version() -> None:
    out = ui.apply_check(
        _sub(installed_version="v1", available_version="v2", last_error="not_found"),
        None,
        "T",
    )
    assert (out.available_version, out.last_error, out.last_checked_at) == (
        "v2",
        None,
        "T",
    )


def test_apply_check_error_is_recorded_without_touching_the_rest() -> None:
    before = _sub(installed_version="v1", available_version="v2", last_checked_at="X")
    out = ui.apply_check(before, SourceError("http_error"), "T")
    assert out.last_error == "http_error"
    assert out.last_checked_at == "X"
    assert out.available_version == "v2"


def test_pending_updates_ignores_not_installed_and_current() -> None:
    subs = [
        _sub(id="a", installed_version="v1", available_version="v2"),
        _sub(id="b", installed_version="v1", available_version="v1"),
        _sub(id="c", available_version="v1"),
        _sub(id="d", installed_version="v1"),
    ]
    assert [s.id for s in ui.pending_updates(subs)] == ["a"]


def test_browsable_guids_skip_notes_deleted_by_the_user() -> None:
    skipped = [
        engine.Skipped("a", "modified_locally", "A"),
        engine.Skipped("b", "deleted_locally", "B"),
        engine.Skipped("c", "foreign_note", "C"),
    ]
    assert ui.browsable_guid(skipped[0]) == "a"
    assert ui.browsable_guid(skipped[1]) is None
    assert ui.browsable_guid(skipped[2]) == "c"


def test_clears_undo_only_when_a_declared_anki_id_notetype_is_created() -> None:
    deck = build_deck()
    assert not ui.clears_undo(_plan(deck, _sub()))
    declared = build_deck()
    declared["notetypes"][0]["anki_id"] = 1234567890123
    assert ui.clears_undo(_plan(declared, _sub()))


def test_section_lines_include_summary_and_undo_warning() -> None:
    declared = build_deck()
    declared["notetypes"][0]["anki_id"] = 1234567890123
    review = ui.Review(_sub(), _plan(declared, _sub()), None)
    lines = ui.section_lines(review, "en")
    assert lines[0].startswith("Hello World (en) — ")
    assert "Undo history will be cleared" in lines[-1]
    assert "historique d'annulation" in ui.section_lines(review, "fr")[-1]
    plain = ui.Review(_sub(), _plan(build_deck(), _sub()), None)
    assert not any("Undo" in line for line in ui.section_lines(plain, "en"))


def test_section_lines_for_blocked_plan_and_error() -> None:
    blocked = replace(_plan(build_deck(), _sub()), blocked="Because.")
    lines = ui.section_lines(ui.Review(_sub(), blocked, None), "en")
    assert lines[-1] == "Because."
    err = ui.section_lines(ui.Review(_sub(), None, "http_error"), "en")
    assert any("Offline" in line for line in err)


def test_new_subscription_from_a_fetched_deck() -> None:
    deck = build_deck()
    source = parse_source("https://github.com/o/r")
    sub = ui.new_subscription(
        source, "https://base.test/en/", FetchedDeck(deck, "e"), "id1"
    )
    info = deck["deck"]
    assert (sub.id, sub.source_url, sub.base_url) == (
        "id1",
        "https://github.com/o/r",
        "https://base.test/en/",
    )
    assert (sub.deck_id, sub.edition, sub.name) == (
        info["id"],
        info["edition"],
        info["name"],
    )
    assert sub.installed_version is None
    assert sub.available_version == info["version"]


def test_exception_message_known_codes_and_unexpected_errors() -> None:
    assert "Offline" in ui.exception_message(SourceError("http_error"), "en")
    detail = ui.exception_message(KeyError("boom"), "en")
    assert "KeyError" in detail
    assert "boom" in detail
    assert "Offline" not in detail


def test_held_message() -> None:
    plan = _plan(build_deck(), _sub())
    assert ui.held_message(_sub(), plan, False, "en") is None
    needs = replace(plan, needs_full_sync_confirmation=True)
    assert ui.held_message(_sub(), needs, True, "en") is None
    changed = ui.held_message(_sub(), needs, False, "en")
    assert changed is not None
    assert changed.startswith("Hello World (en) — ")
    assert "nothing was applied" in changed
    blocked = ui.held_message(_sub(), replace(plan, blocked="Because."), True, "fr")
    assert blocked is not None
    assert blocked.endswith("Because.")
    assert "Mise à jour refusée" in blocked


def test_record_apply_keeps_the_check_state_of_the_applied_version() -> None:
    before = _sub(installed_version="v1", available_version="v2", last_error="x")
    applied = replace(before, installed_version="v3", etag="e3", last_error=None)
    out = ui.record_apply(before, applied, "T")
    assert (out.etag, out.available_version, out.last_error, out.last_checked_at) == (
        "e3",
        "v3",
        None,
        "T",
    )
    assert out.installed_version == "v1"  # the synced part comes from the config


def test_received_write_failure_stays_visible_until_an_apply_succeeds() -> None:
    before = _sub(installed_version="v1")
    failed = replace(before, installed_version="v2", last_error="received_write_failed")
    recorded = ui.record_apply(before, failed, "T")
    assert recorded.last_error == "received_write_failed"
    deck = build_deck()
    checked = ui.apply_check(recorded, FetchedDeck(deck, "e"), "T2")
    assert checked.last_error == "received_write_failed"
    assert ui.apply_check(recorded, None, "T2").last_error == "received_write_failed"
    # It matters more than a network error: that one only delays a check.
    failed_check = ui.apply_check(recorded, SourceError("http_error"), "T2")
    assert failed_check.last_error == "received_write_failed"
    fixed = ui.record_apply(recorded, replace(failed, last_error=None), "T3")
    assert fixed.last_error is None


def test_failure_message_names_the_subscription() -> None:
    text = ui.failure_message(_sub(), SourceError("not_found"), "en")
    assert text == "Hello World (en) — Not found (404)"
    unexpected = ui.failure_message(_sub(), KeyError("boom"), "fr")
    assert unexpected.startswith("Hello World (en) — Erreur : KeyError")


def test_apply_changes_cover_tags_and_config() -> None:
    changes = ui.apply_changes()
    for name in ("card", "note", "deck", "notetype", "tag", "config"):
        assert getattr(changes, name), name
    assert changes.browser_table and changes.study_queues


# The account flow is pure too: no QApplication, real profile or network is needed.
def test_account_banner_hidden_until_hub_is_configured() -> None:
    from engrami_addon.account import account_banner
    from engrami_addon.token_store import StoredToken

    assert account_banner("", None, "fr") is None
    assert account_banner("https://hub.test", None, "fr") == (
        "Pas connecté à Engrami",
        "Se connecter…",
    )
    stored = StoredToken("ena_" + "a" * 43, "https://hub.test", "demo")
    assert account_banner("https://hub.test", stored, "fr") == (
        "Connecté : demo",
        "Se déconnecter",
    )
    assert account_banner("https://hub.test", stored, "en") == (
        "Connected: demo",
        "Disconnect",
    )


def test_connect_flow_slows_down_and_never_saves_after_cancel_or_profile_change() -> (
    None
):
    from pathlib import Path

    from engrami_addon.account import (
        ConnectFlow,
        PollResult,
        next_interval,
        should_save,
    )

    assert next_interval(5, PollResult("pending")) == 5
    assert next_interval(5, PollResult("slow_down")) == 10
    assert next_interval(10, PollResult("slow_down")) == 15
    assert should_save(Path("A"), Path("A"), False)
    assert not should_save(Path("A"), Path("B"), False)
    assert not should_save(Path("A"), Path("A"), True)
    flow = ConnectFlow(Path("A"), deadline=600, interval=5)
    assert flow.active(Path("A"), now=10)
    assert not flow.active(Path("A"), now=601)
    assert not flow.active(Path("B"), now=10)
    assert not flow.network_failure()
    assert not flow.network_failure()
    assert flow.network_failure()
    flow.received(PollResult("pending"))
    assert not flow.network_failure()
    flow.cancelled = True
    assert not flow.active(Path("A"), now=10)


def test_startup_identity_decision_clears_only_an_invalid_token_without_message() -> (
    None
):
    from engrami_addon.account import identity_decision

    assert identity_decision(None, network_error=False) == "clear"
    assert identity_decision(None, network_error=True) == "keep"
    assert identity_decision("demo", network_error=False) == "update"


def _conflict_review() -> ui.Review:
    from tests.test_engine import (
        local_note,
        local_state,
        make_deck,
        make_sub,
        note,
        rec,
    )

    plan = engine.make_plan(
        make_deck([note("g1", back="new"), note("g2", back="new")]),
        make_sub({"g1": rec(), "g2": rec()}),
        local_state([local_note("g1", front="mine", note_id=1)]),
    )
    return ui.Review(make_sub(), plan, None)


def test_only_explicit_choices_are_applied() -> None:
    review = _conflict_review()
    assert review.plan is not None
    (conflict,) = review.plan.conflicts
    # Applying without choosing changes nothing: the note is asked about again.
    assert review.choices == {}
    assert ui.decisions(review) == {}
    review.choices["g1"] = "new"
    assert ui.decisions(review) == {"g1": engine.decide(conflict, "new")}


def test_conflicts_are_not_listed_again_among_skipped_notes() -> None:
    review = _conflict_review()
    assert review.plan is not None
    # g1 is a conflict, g2 was deleted by the user.
    assert [s.guid for s in review.plan.skipped] == ["g1", "g2"]
    assert [s.guid for s in ui.other_skipped(review.plan)] == ["g2"]


def _recording() -> tuple[
    list[dict[str, str]], Callable[[str, dict[str, str], int], Response]
]:
    sent: list[dict[str, str]] = []

    def transport(url: str, headers: dict[str, str], max_bytes: int) -> Response:
        del url, max_bytes
        sent.append(headers)
        return Response(304, {}, b"")

    return sent, transport


def test_check_one_sends_check_with_etag() -> None:
    sent, transport = _recording()
    assert ui._check_one(_sub(etag='"e"'), transport) is None  # pyright: ignore[reportPrivateUsage]
    assert sent[0]["X-Engrami-Fetch"] == "check"
    assert sent[0]["If-None-Match"] == '"e"'


def test_fetch_for_review_sends_update() -> None:
    sent, transport = _recording()
    sub = _sub(installed_version="v1", available_version="v2")
    _ = ui._fetch_for_review(sub, transport)  # pyright: ignore[reportPrivateUsage]
    assert sent[0]["X-Engrami-Fetch"] == "update"
    assert "If-None-Match" not in sent[0]


def test_fetch_for_review_of_an_install_sends_apply() -> None:
    sent, transport = _recording()
    _ = ui._fetch_for_review(_sub(), transport, install=True)  # pyright: ignore[reportPrivateUsage]
    assert sent[0]["X-Engrami-Fetch"] == "apply"


def test_review_purpose_counts_a_version_once() -> None:
    purpose = ui._review_purpose  # pyright: ignore[reportPrivateUsage]
    first = _sub(installed_version="v1", available_version="v2")
    assert purpose(first, install=False) == "update"
    # Offered already (e.g. deferred, then Anki restarted): not an update again.
    again = replace(first, offered_version="v2")
    assert purpose(again, install=False) == "apply"
    # A newer version on the server is a new update.
    newer = replace(again, available_version="v3")
    assert purpose(newer, install=False) == "update"
    # An install is counted by its install fetch; so is a never-installed apply.
    assert purpose(first, install=True) == "apply"
    assert purpose(_sub(available_version="v2"), install=False) == "apply"
    # Never checked: the first review counts, the next one of it does not.
    unchecked = _sub(installed_version="v1")
    assert purpose(unchecked, install=False) == "update"
    assert purpose(replace(unchecked, offered_version="v2"), install=False) == "apply"


def test_start_review_of_an_install_never_counts_an_update(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sent, transport = _recording()

    class SyncQuery:
        def __init__(
            self,
            *,
            parent: object,
            op: Callable[[object], object],
            success: Callable[[object], None],
        ) -> None:
            del parent
            self.op: Callable[[object], object] = op
            self.success: Callable[[object], None] = success

        def failure(self, _f: object) -> SyncQuery:
            return self

        def without_collection(self) -> SyncQuery:
            return self

        def with_progress(self) -> SyncQuery:
            return self

        def run_in_background(self) -> None:
            self.success(self.op(None))

    monkeypatch.setattr(ui, "QueryOp", SyncQuery)

    def set_busy(busy: bool) -> None:
        del busy

    def make_transport(epoch: int) -> Callable[[str, dict[str, str], int], Response]:
        del epoch
        return transport

    def stale(epoch: int, collection: object) -> bool:
        del epoch, collection
        return True  # stop after the fetch

    monkeypatch.setattr(ui, "_collection", lambda: object())
    monkeypatch.setattr(ui, "_busy", False)
    monkeypatch.setattr(ui, "_set_busy", set_busy)
    monkeypatch.setattr(ui, "_transport", make_transport)
    monkeypatch.setattr(ui, "_parent", lambda: None)
    monkeypatch.setattr(ui, "_stale", stale)
    sub = _sub(installed_version="v1", available_version="v2")
    ui._start_review([sub], progress=False, install=True)  # pyright: ignore[reportPrivateUsage]
    assert [h["X-Engrami-Fetch"] for h in sent] == ["apply"]


def test_review_remembers_the_version_its_purpose_was_based_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """v2 offered and deferred, v3 published, no check due: v3 still counts once."""
    seen: list[str] = []
    stored: list[Subscription] = []
    queries: list[object] = []

    class OneShotQuery:
        def __init__(
            self,
            *,
            parent: object,
            op: Callable[[object], object],
            success: Callable[[object], None],
        ) -> None:
            del parent
            self.op: Callable[[object], object] = op
            self.success: Callable[[object], None] = success

        def failure(self, _f: object) -> OneShotQuery:
            return self

        def without_collection(self) -> OneShotQuery:
            return self

        def run_in_background(self) -> None:
            queries.append(self)
            if len(queries) == 1:  # the fetch; the plan query never runs
                self.success(self.op(None))

    def fake_fetch(
        base_url: str, *, etag: str | None, purpose: str, transport: object
    ) -> FetchedDeck:
        del base_url, etag, transport
        seen.append(purpose)
        deck = build_deck()
        deck["deck"]["version"] = "v3"
        return FetchedDeck(deck, None)

    def update(sub_id: str, change: Callable[[Subscription], Subscription]) -> None:
        del sub_id
        stored.append(change(sub))

    def stale(epoch: int, collection: object) -> bool:
        del epoch, collection
        return False

    def set_busy(busy: bool) -> None:
        del busy

    def make_transport(epoch: int) -> Callable[[str, dict[str, str], int], Response]:
        del epoch
        return _recording()[1]

    sub = _sub(installed_version="v1", available_version="v2", offered_version="v2")
    monkeypatch.setattr(ui, "QueryOp", OneShotQuery)
    monkeypatch.setattr(ui, "fetch_deck", fake_fetch)
    monkeypatch.setattr(ui, "_update_subscription", update)
    monkeypatch.setattr(ui, "_collection", lambda: object())
    monkeypatch.setattr(ui, "_busy", False)
    monkeypatch.setattr(ui, "_set_busy", set_busy)
    monkeypatch.setattr(ui, "_transport", make_transport)
    monkeypatch.setattr(ui, "_parent", lambda: None)
    monkeypatch.setattr(ui, "_stale", stale)
    ui._start_review([sub], progress=False)  # pyright: ignore[reportPrivateUsage]
    assert seen == ["apply"]  # v2 was offered already
    assert stored == []  # nothing to change
    # A first offer: sent as update, and planned() keeps v2 (not the fetched v3).
    monkeypatch.setattr(ui, "_busy", False)
    queries.clear()
    first = _sub(installed_version="v1", available_version="v2")
    ui._start_review([first], progress=False)  # pyright: ignore[reportPrivateUsage]
    assert seen == ["apply", "update"]
    assert [s.offered_version for s in stored] == ["v2"]
    # planned() ran _remember_offer: the version the purpose was based on is kept.
    # The next check sees v3: it is a new version, counted once as an update.
    after = replace(sub, available_version="v3")
    assert ui._review_purpose(after, install=False) == "update"  # pyright: ignore[reportPrivateUsage]


def test_fetch_follow_sends_install() -> None:
    sent, transport = _recording()
    follow = RemoteFollow(
        address="https://example.test/en/",
        deck_id="d",
        edition="en",
        name="D",
        state="available",
    )
    _ = ui._fetch_follow(follow, transport)  # pyright: ignore[reportPrivateUsage]
    assert sent[0]["X-Engrami-Fetch"] == "install"


def test_remember_offer_of_a_never_checked_subscription_keeps_the_fetched_version(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stored: list[Subscription] = []

    def update(sub_id: str, change: Callable[[Subscription], Subscription]) -> None:
        del sub_id
        stored.append(change(unchecked))

    unchecked = _sub(installed_version="v1")
    monkeypatch.setattr(ui, "_update_subscription", update)
    ui._remember_offer(unchecked, "v2")  # pyright: ignore[reportPrivateUsage]
    assert [s.offered_version for s in stored] == ["v2"]
    # A known available version wins over the fetched one.
    stored.clear()
    known = replace(unchecked, available_version="v2")
    ui._remember_offer(known, "v3")  # pyright: ignore[reportPrivateUsage]
    assert [s.offered_version for s in stored] == ["v2"]
