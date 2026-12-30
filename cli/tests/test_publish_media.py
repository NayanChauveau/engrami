"""Media sent once: `missing`, media chunks and light editions, against a fake hub."""

import hashlib
import io
import json
import tarfile
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import cast, override

import pytest

from engrami import publish
from engrami.publish import JsonReporter, TextReporter, publish_dist

TOKEN = "s3cr3t-token-value"
MISSING = "/api/publish-missing"
MEDIA = "/api/publish-media"

type Reply = tuple[int, dict[str, object], dict[str, str]]


class Hub:
    """A fake hub that holds media by sha256, like the real one.

    `queued[path]` gives replies to send before the normal behaviour, one per request.
    """

    def __init__(self, *, has_endpoints: bool = True) -> None:
        self.held: set[str] = set()
        self.queued: dict[str, list[Reply]] = {}
        self.requests: list[tuple[str, bytes, str]] = []
        self.has_endpoints: bool = has_endpoints
        hub = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(length)
                hub.requests.append(
                    (self.path, body, self.headers.get("Content-Type") or "")
                )
                assert self.headers.get("Authorization") == f"Bearer {TOKEN}"
                status, answer, headers = hub.answer(self.path, body)
                data = json.dumps(answer).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                for name, value in headers.items():
                    self.send_header(name, value)
                self.end_headers()
                _ = self.wfile.write(data)

            @override
            def log_message(self, format: str, *args: object) -> None:
                pass

        self.server: HTTPServer = HTTPServer(("127.0.0.1", 0), Handler)
        self.url: str = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def answer(self, path: str, body: bytes) -> Reply:
        queued = self.queued.get(path)
        if queued:
            return queued.pop(0)
        if path in (MISSING, MEDIA) and not self.has_endpoints:
            return 404, {"errors": []}, {}
        if path == MISSING:
            asked = cast(list[dict[str, object]], json.loads(body)["media"])
            missing: list[str] = []
            for entry in asked:
                sha = cast(str, entry["sha256"])
                if sha not in self.held and sha not in missing:
                    missing.append(sha)
            return 200, {"missing": missing}, {}
        if path == MEDIA:
            names = members(body)
            for name, data in names.items():
                assert hashlib.sha256(data).hexdigest() == name
            self.held.update(names)
            return 200, {"status": "stored", "received": len(names), "errors": []}, {}
        return 200, {"status": "published", "version": "v1", "notes": 1}, {}

    def paths(self) -> list[str]:
        return [path for path, _, _ in self.requests]

    def publishes(self) -> dict[str, list[str]]:
        """Member names of each edition's archive, by edition."""
        return {
            path.rsplit("/", 1)[1]: sorted(members(body))
            for path, body, _ in self.requests
            if path.startswith("/api/publish/")
        }

    def chunks(self) -> list[tuple[bytes, dict[str, bytes]]]:
        return [
            (body, members(body)) for path, body, _ in self.requests if path == MEDIA
        ]

    def asked(self) -> list[list[dict[str, object]]]:
        return [
            cast(list[dict[str, object]], json.loads(body)["media"])
            for path, body, _ in self.requests
            if path == MISSING
        ]

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


def members(archive: bytes) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        for info in tar.getmembers():
            assert info.isfile(), info.name
            extracted = tar.extractfile(info)
            assert extracted is not None
            out[info.name] = extracted.read()
    return out


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_edition(dist: Path, edition: str, files: dict[str, bytes]) -> None:
    """An edition whose deck.json lists `files` in media[]."""
    (dist / edition / "media").mkdir(parents=True)
    for name, data in files.items():
        _ = (dist / edition / "media" / name).write_bytes(data)
    deck = {
        "format": "engrami/1",
        "deck": {"edition": edition},
        "media": [
            {"filename": name, "sha256": sha(data), "size": len(data)}
            for name, data in files.items()
        ],
    }
    _ = (dist / edition / "deck.json").write_text(json.dumps(deck))


@pytest.fixture
def hub() -> Iterator[Hub]:
    h = Hub()
    yield h
    h.close()


@pytest.fixture
def waits(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Seconds the client slept, instead of sleeping."""
    slept: list[float] = []
    monkeypatch.setattr(publish, "SLEEP", slept.append)
    return slept


def run(
    dist: Path, hub: Hub, max_bytes: int = publish.DEFAULT_MAX_BYTES
) -> tuple[int, JsonReporter]:
    reporter = JsonReporter()
    code = publish_dist(
        dist, hub.url, TOKEN, reporter=reporter, max_bytes=max_bytes, env={}
    )
    return code, reporter


def test_media_union_is_asked_once_and_each_file_sent_once(hub: Hub, tmp_path: Path):
    shared = b"shared picture"
    write_edition(tmp_path, "en", {"a.png": shared, "en.mp3": b"english"})
    write_edition(tmp_path, "fr", {"b.png": shared, "fr.mp3": b"french"})

    code, reporter = run(tmp_path, hub)

    assert code == 0, reporter.report()
    assert hub.paths()[:2] == [MISSING, MEDIA]
    [asked] = hub.asked()
    assert sorted(cast(str, e["sha256"]) for e in asked) == sorted(
        {sha(shared), sha(b"english"), sha(b"french")}
    )
    assert all(isinstance(e["size"], int) for e in asked)
    [(_, sent)] = hub.chunks()
    assert sorted(sent) == sorted({sha(shared), sha(b"english"), sha(b"french")})
    assert hub.publishes() == {"en": ["deck.json"], "fr": ["deck.json"]}
    assert reporter.report()["media"] == {"listed": 3, "uploaded": 3, "chunks": 1}


def test_only_the_missing_files_are_uploaded(hub: Hub, tmp_path: Path):
    hub.held.add(sha(b"old"))
    write_edition(tmp_path, "en", {"old.png": b"old", "new.png": b"new"})

    code, _ = run(tmp_path, hub)

    assert code == 0
    [(_, sent)] = hub.chunks()
    assert list(sent) == [sha(b"new")]
    assert hub.publishes() == {"en": ["deck.json"]}


def test_nothing_is_uploaded_when_every_file_is_held(hub: Hub, tmp_path: Path):
    hub.held.add(sha(b"old"))
    write_edition(tmp_path, "en", {"old.png": b"old"})

    code, reporter = run(tmp_path, hub)

    assert code == 0
    assert hub.paths() == [MISSING, "/api/publish/en"]
    assert hub.publishes() == {"en": ["deck.json"]}
    assert reporter.report()["media"] == {"listed": 1, "uploaded": 0, "chunks": 0}


def test_an_edition_without_media_asks_nothing(hub: Hub, tmp_path: Path):
    write_edition(tmp_path, "en", {})

    assert run(tmp_path, hub)[0] == 0
    assert hub.paths() == ["/api/publish/en"]


def test_a_file_that_does_not_match_deck_json_stays_in_the_archive(
    hub: Hub, tmp_path: Path
):
    """The hub's checker then reports it, as it always has."""
    write_edition(tmp_path, "en", {"good.png": b"good", "bad.png": b"bad"})
    _ = (tmp_path / "en" / "media" / "bad.png").write_bytes(b"BAD")
    _ = (tmp_path / "en" / "media" / "unlisted.png").write_bytes(b"x")

    assert run(tmp_path, hub)[0] == 0
    [asked] = hub.asked()
    assert [e["sha256"] for e in asked] == [sha(b"good")]
    assert hub.publishes() == {
        "en": ["deck.json", "media/bad.png", "media/unlisted.png"]
    }


def test_chunks_stay_within_the_byte_and_file_limits(
    hub: Hub, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(publish, "MEDIA_CHUNK_BYTES", 3000)
    monkeypatch.setattr(publish, "MEDIA_CHUNK_FILES", 4)
    files = {f"{i}.bin": bytes([i]) * 500 for i in range(10)}
    write_edition(tmp_path, "en", files)

    assert run(tmp_path, hub)[0] == 0
    chunks = hub.chunks()
    assert len(chunks) > 2
    sent: dict[str, bytes] = {}
    for _, names in chunks:
        assert len(names) <= 4
        assert sum(len(data) for data in names.values()) <= 3000
        sent.update(names)
    assert sent == {sha(data): data for data in files.values()}
    assert hub.publishes() == {"en": ["deck.json"]}


def test_default_chunk_limits_match_the_hub():
    assert publish.MEDIA_CHUNK_BYTES == 90_000_000
    assert publish.MEDIA_CHUNK_FILES == 20_000
    assert publish.MISSING_BATCH == 50_000


def test_a_chunk_over_max_bytes_fails_before_sending(hub: Hub, tmp_path: Path):
    noise = b"".join(hashlib.sha256(bytes([i])).digest() for i in range(256))
    write_edition(tmp_path, "en", {"big.bin": noise})  # 8 KiB that gzip cannot shrink

    code, reporter = run(tmp_path, hub, max_bytes=1000)

    assert code == 1
    assert MEDIA not in hub.paths()
    assert "max-bytes" in reporter.problems[0]


def test_missing_is_split_into_batches(
    hub: Hub, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(publish, "MISSING_BATCH", 2)
    write_edition(tmp_path, "en", {f"{i}.bin": bytes([i]) for i in range(5)})

    assert run(tmp_path, hub)[0] == 0
    assert [len(batch) for batch in hub.asked()] == [2, 2, 1]


def test_old_hub_without_the_endpoints_gets_full_archives(tmp_path: Path):
    old = Hub(has_endpoints=False)
    try:
        write_edition(tmp_path, "en", {"a.png": b"a"})
        code, reporter = run(tmp_path, old)
    finally:
        old.close()

    assert code == 0
    assert old.paths() == [MISSING, "/api/publish/en"]
    assert old.publishes() == {"en": ["deck.json", "media/a.png"]}
    assert "media" not in reporter.report()


def test_rate_limits_honour_retry_after(hub: Hub, tmp_path: Path, waits: list[float]):
    busy: Reply = (
        429,
        {"errors": [{"where": "rate", "message": "slow"}]},
        {"Retry-After": "7"},
    )
    full: Reply = (
        503,
        {"errors": [{"where": "server", "message": "busy"}]},
        {"Retry-After": "30"},
    )
    hub.queued = {MISSING: [busy], MEDIA: [full], "/api/publish/en": [busy]}
    write_edition(tmp_path, "en", {"a.png": b"a"})

    assert run(tmp_path, hub)[0] == 0
    assert waits == [7, 30, 7]
    assert hub.publishes() == {"en": ["deck.json"]}


def test_retries_stop_after_five_attempts(hub: Hub, tmp_path: Path, waits: list[float]):
    busy: Reply = (
        429,
        {"errors": [{"where": "rate", "message": "slow"}]},
        {"Retry-After": "1"},
    )
    hub.queued = {MISSING: [busy] * 6}
    write_edition(tmp_path, "en", {"a.png": b"a"})

    code, reporter = run(tmp_path, hub)

    assert code == 1
    assert hub.paths() == [MISSING] * 5
    assert waits == [1, 1, 1, 1]
    assert reporter.problems == ["rate: slow"]


def test_retries_stop_at_fifteen_minutes_of_waiting(
    hub: Hub, tmp_path: Path, waits: list[float]
):
    busy: Reply = (
        429,
        {"errors": [{"where": "rate", "message": "slow"}]},
        {"Retry-After": "400"},
    )
    hub.queued = {MISSING: [busy] * 5}
    write_edition(tmp_path, "en", {"a.png": b"a"})

    code, _ = run(tmp_path, hub)

    assert code == 1
    assert waits == [400, 400]
    assert hub.paths() == [MISSING] * 3


def test_media_expired_while_publishing_reruns_the_cycle_once(hub: Hub, tmp_path: Path):
    gone: Reply = (409, {"errors": [{"where": "media", "message": "expired"}]}, {})
    hub.queued = {"/api/publish/fr": [gone]}
    write_edition(tmp_path, "en", {"a.png": b"a"})
    write_edition(tmp_path, "fr", {"b.png": b"b"})

    code, reporter = run(tmp_path, hub)

    assert code == 0, reporter.problems
    assert hub.paths() == [
        MISSING, MEDIA, "/api/publish/en", "/api/publish/fr",
        MISSING, "/api/publish/fr",
    ]  # fmt: skip
    assert reporter.problems == []


def test_media_expired_twice_is_reported(hub: Hub, tmp_path: Path):
    gone: Reply = (409, {"errors": [{"where": "media", "message": "expired"}]}, {})
    hub.queued = {"/api/publish/en": [gone, gone]}
    write_edition(tmp_path, "en", {"a.png": b"a"})

    code, reporter = run(tmp_path, hub)

    assert code == 1
    assert hub.paths().count(MISSING) == 2
    assert reporter.problems == ["media: expired"]


@pytest.mark.parametrize(
    ("path", "status", "where"),
    [
        (MEDIA, 403, "quota"),
        (MEDIA, 422, "a" * 64),
        (MISSING, 401, "token"),
        (MISSING, 410, "deck"),
    ],
)
def test_refusals_are_reported_without_retry(
    hub: Hub, tmp_path: Path, waits: list[float], path: str, status: int, where: str
):
    hub.queued = {path: [(status, {"errors": [{"where": where, "message": "no"}]}, {})]}
    write_edition(tmp_path, "en", {"a.png": b"a"})

    code, reporter = run(tmp_path, hub)

    assert code == 1
    assert reporter.problems == [f"{where}: no"]
    assert hub.paths().count(path) == 1
    assert not any(p.startswith("/api/publish/") for p in hub.paths())
    assert waits == []


def test_text_reporter_prints_the_media_line(
    hub: Hub, tmp_path: Path, capsys: pytest.CaptureFixture[str]
):
    write_edition(tmp_path, "en", {"a.png": b"a", "b.png": b"b"})

    assert publish_dist(tmp_path, hub.url, TOKEN, reporter=TextReporter()) == 0
    assert capsys.readouterr().out.splitlines()[0] == (
        "media: 2 files listed, 2 uploaded in 1 chunk"
    )


def test_48_editions_sharing_557_files(hub: Hub, tmp_path: Path):
    """A 16-language deck: 3 variants each, all sharing the same maps and flags."""
    files = {f"map-{i}.svg": f"map {i}".encode() for i in range(557)}
    editions = [f"{lang}-{variant}" for lang in range(16) for variant in "abc"]
    for edition in editions:
        write_edition(tmp_path, edition, files)

    code, reporter = run(tmp_path, hub)

    assert code == 0, reporter.problems
    assert hub.paths().count(MISSING) == 1
    [(_, sent)] = hub.chunks()
    assert len(sent) == 557
    publishes = hub.publishes()
    assert len(publishes) == 48
    assert all(names == ["deck.json"] for names in publishes.values())
