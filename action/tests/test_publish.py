"""Tests for action/publish.py, against a fake hub on 127.0.0.1."""

import hashlib
import io
import json
import subprocess
import sys
import tarfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs

import pytest

PUBLISH = Path(__file__).resolve().parent.parent / "publish.py"
TOKEN = "s3cr3t-token-value"


class Hub:
    def __init__(self, status=200, body=None):
        self.status = status
        self.body = body if body is not None else {
            "status": "published", "version": "v1", "notes": 3,
            "warnings": [], "errors": [],
        }
        self.requests = []
        self.redirect_to = None
        self.routes = {}  # path -> (status, body), instead of the defaults
        hub = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.do_POST()

            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                path, _, query = self.path.partition("?")
                hub.requests.append({
                    "method": self.command,
                    "path": path,
                    "query": query,
                    "auth": self.headers.get("Authorization"),
                    "ctype": self.headers.get("Content-Type"),
                    "body": self.rfile.read(length),
                })
                if hub.redirect_to:
                    self.send_response(302)
                    self.send_header("Location", hub.redirect_to)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                # A route is (status, body[, headers]), or a list of them answered in turn.
                route = hub.routes.get(path, (hub.status, hub.body))
                if isinstance(route, list):
                    route = route.pop(0) if len(route) > 1 else route[0]
                status, body, headers = (tuple(route) + ({},))[:3]
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                for name, value in headers.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def hub():
    h = Hub()
    yield h
    h.close()


@pytest.fixture
def dist(tmp_path):
    for edition in ("en", "fr"):
        (tmp_path / edition / "media").mkdir(parents=True)
        (tmp_path / edition / "deck.json").write_text('{"edition": "%s"}' % edition)
        (tmp_path / edition / "media" / "x.png").write_bytes(b"png")
    (tmp_path / "index.json").write_text("{}")  # not an edition
    return tmp_path


def run(dist, hub_url, token=TOKEN, **extra):
    env = {"ENGRAMI_PATH": str(dist), **extra}
    if hub_url is not None:
        env["ENGRAMI_HUB_URL"] = hub_url
    if token is not None:
        env["ENGRAMI_TOKEN"] = token
    return subprocess.run(
        [sys.executable, str(PUBLISH)], env=env, capture_output=True, text=True
    )


def test_publish_posts_each_edition(hub, dist):
    result = run(dist, hub.url + "/")
    assert result.returncode == 0, result.stdout + result.stderr
    assert sorted(r["path"] for r in hub.requests) == ["/api/publish/en", "/api/publish/fr"]
    for r in hub.requests:
        assert r["auth"] == f"Bearer {TOKEN}"
        assert r["ctype"] == "application/gzip"
        with tarfile.open(fileobj=io.BytesIO(r["body"]), mode="r:gz") as tar:
            assert sorted(tar.getnames()) == ["deck.json", "media/x.png"]


def test_publish_fails_with_hub_errors(dist):
    h = Hub(422, {"errors": [
        {"where": "cards[0]", "message": "bad one"},
        {"where": "cards[1]", "message": "bad two"},
    ]})
    try:
        result = run(dist, h.url)
    finally:
        h.close()
    assert result.returncode != 0
    lines = [l for l in result.stdout.splitlines() if l.startswith("::error::")]
    assert lines == ["::error::cards[0]: bad one", "::error::cards[1]: bad two"]
    assert len(h.requests) == 1  # stops at the first failed edition


def test_publish_requires_token_and_hub_url(hub, dist):
    no_token = run(dist, hub.url, token=None)
    assert no_token.returncode != 0
    assert "::error::" in no_token.stdout and "ENGRAMI_TOKEN" in no_token.stdout
    no_url = run(dist, None)
    assert no_url.returncode != 0
    assert "::error::" in no_url.stdout and "hub-url" in no_url.stdout
    assert hub.requests == []


def test_publish_never_prints_token(dist):
    h = Hub(500, {"detail": "boom"})
    try:
        failed = run(dist, h.url)
        h.status, h.body = 200, {"status": "published", "version": "v", "notes": 1}
        fine = run(dist, h.url)
    finally:
        h.close()
    refused = run(dist, "http://example.com")
    unreachable = run(dist, "http://127.0.0.1:1")
    for r in (failed, fine, refused, unreachable):
        assert TOKEN not in r.stdout + r.stderr
    assert failed.returncode != 0 and "500" in failed.stdout
    assert unreachable.returncode != 0 and "::error::" in unreachable.stdout


def test_publish_refuses_plain_http_for_remote_host(hub, dist):
    result = run(dist, "http://hub.example.com")
    assert result.returncode != 0
    assert "https" in result.stdout
    assert hub.requests == []


def test_publish_refuses_redirects(dist):
    h = Hub()
    h.redirect_to = "/elsewhere"
    try:
        result = run(dist, h.url)
    finally:
        h.close()
    assert result.returncode != 0
    assert "302" in result.stdout and "::error::" in result.stdout
    assert "elsewhere" not in result.stdout
    assert len(h.requests) == 1  # the redirect target was never requested
    assert TOKEN not in result.stdout + result.stderr


def test_publish_escapes_hub_messages(dist):
    evil = "x\r\n::set-output name=pwn::1 100%"
    h = Hub(422, {"errors": [{"where": evil, "message": evil}]})
    h2 = Hub(200, {"status": "published", "version": evil, "notes": 1, "warnings": [evil]})
    try:
        bad = run(dist, h.url)
        good = run(dist, h2.url)
    finally:
        h.close()
        h2.close()
    esc = "x%0D%0A::set-output name=pwn::1 100%25"
    assert bad.stdout.splitlines()[0] == f"::error::{esc}: {esc}"
    for out in (bad.stdout, good.stdout):
        assert "\r" not in out
        assert not any(l.lstrip().startswith("::set-output") for l in out.splitlines())
    assert f"::warning::en: {esc}" in good.stdout


@pytest.mark.parametrize("body", [
    {"errors": "oops"},
    {"errors": ["a string", 3]},
    {"errors": None},
    {"errors": {"where": "w"}},
])
def test_publish_tolerates_malformed_errors(dist, body):
    h = Hub(422, body)
    try:
        result = run(dist, h.url)
    finally:
        h.close()
    assert result.returncode == 1
    assert "Traceback" not in result.stderr
    assert "::error::en: hub responded with HTTP 422" in result.stdout


def test_publish_tolerates_malformed_warnings(dist):
    h = Hub(200, {"status": "published", "version": "v", "notes": 1, "warnings": "careful"})
    try:
        result = run(dist, h.url)
    finally:
        h.close()
    assert result.returncode == 0 and "Traceback" not in result.stderr


def test_publish_refuses_an_archive_over_max_bytes(hub, dist):
    (dist / "en" / "media" / "big.bin").write_bytes(__import__("os").urandom(4096))
    env_extra = {"ENGRAMI_MAX_BYTES": "1000"}
    env = {"ENGRAMI_PATH": str(dist), "ENGRAMI_HUB_URL": hub.url, "ENGRAMI_TOKEN": TOKEN, **env_extra}
    result = subprocess.run([sys.executable, str(PUBLISH)], env=env, capture_output=True, text=True)
    assert result.returncode != 0
    errors = [l for l in result.stdout.splitlines() if l.startswith("::error::")]
    assert len(errors) == 1
    assert errors[0].startswith("::error::en: the archive is ")
    assert "max-bytes (1000)" in errors[0]
    assert hub.requests == []  # nothing sent


def test_publish_max_bytes_defaults_to_100_mb_and_is_validated(hub, dist):
    sys.path.insert(0, str(PUBLISH.parent))
    try:
        import publish
    finally:
        sys.path.pop(0)
    assert publish.DEFAULT_MAX_BYTES == 104857600
    assert publish.POST_TIMEOUT == 330
    assert run(dist, hub.url).returncode == 0  # default limit: small archives pass
    for bad in ("abc", "0", "-5"):
        env = {"ENGRAMI_PATH": str(dist), "ENGRAMI_HUB_URL": hub.url, "ENGRAMI_TOKEN": TOKEN, "ENGRAMI_MAX_BYTES": bad}
        result = subprocess.run([sys.executable, str(PUBLISH)], env=env, capture_output=True, text=True)
        assert result.returncode != 0
        assert "::error::max-bytes" in result.stdout


def media_dist(tmp_path):
    png = b"png"
    entry = {"filename": "x.png", "sha256": hashlib.sha256(png).hexdigest(), "size": 3}
    for edition in ("en", "fr"):
        (tmp_path / edition / "media").mkdir(parents=True)
        (tmp_path / edition / "deck.json").write_text(json.dumps({"media": [entry]}))
        (tmp_path / edition / "media" / "x.png").write_bytes(png)
    return tmp_path, entry["sha256"]


def archive_names(body):
    with tarfile.open(fileobj=io.BytesIO(body), mode="r:gz") as tar:
        return sorted(tar.getnames())


def test_publish_sends_shared_media_once_then_light_editions(hub, tmp_path):
    dist, digest = media_dist(tmp_path)
    hub.routes = {
        "/api/publish-missing": (200, {"missing": [digest]}),
        "/api/publish-media": (200, {"status": "stored", "received": 1, "errors": []}),
    }
    result = run(dist, hub.url)
    assert result.returncode == 0, result.stdout + result.stderr
    paths = [r["path"] for r in hub.requests]
    assert paths == [
        "/api/publish-missing", "/api/publish-media", "/api/publish/en", "/api/publish/fr",
    ]
    assert json.loads(hub.requests[0]["body"]) == {"media": [{"sha256": digest, "size": 3}]}
    assert hub.requests[0]["ctype"] == "application/json"
    assert archive_names(hub.requests[1]["body"]) == [digest]
    assert [archive_names(r["body"]) for r in hub.requests[2:]] == [["deck.json"]] * 2
    assert "media: 1 files listed, 1 uploaded in 1 chunk" in result.stdout


def test_publish_falls_back_to_full_archives_on_an_old_hub(hub, tmp_path):
    dist, _ = media_dist(tmp_path)
    hub.routes = {"/api/publish-missing": (404, {"errors": []})}
    result = run(dist, hub.url)
    assert result.returncode == 0, result.stdout + result.stderr
    assert [r["path"] for r in hub.requests] == [
        "/api/publish-missing", "/api/publish/en", "/api/publish/fr",
    ]
    for r in hub.requests[1:]:
        assert archive_names(r["body"]) == ["deck.json", "media/x.png"]
    assert "media:" not in result.stdout


# --- Trusted publishing: a GitHub OIDC token exchanged for a short-lived ens_ token -------------

JWT = "eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiJyZXBvOm9jdG8tYXV0aG9yL3ZlcmJzLWRlY2sifQ.c2lnbmF0dXJl"
REQUEST_TOKEN = "oidc-request-token-value"
ENS = "ens_" + "A" * 43
GUIDANCE = (
    "No credentials to publish: link this repository on Engrami and grant the publish job "
    "id-token: write, or set ENGRAMI_TOKEN."
)
NOT_LINKED = {"status": "rejected", "errors": [{
    "where": "deck",
    "message": "This repository is not linked to the deck demo-deck on Engrami: "
    "link it from your author space.",
}]}


def deck_dist(tmp_path, ids=("demo-deck", "demo-deck")):
    for edition, deck_id in zip(("en", "fr"), ids):
        (tmp_path / edition).mkdir(parents=True)
        (tmp_path / edition / "deck.json").write_text(
            json.dumps({"format": "engrami/1", "deck": {"id": deck_id, "edition": edition}})
        )
    return tmp_path


def oidc_env(hub):
    return {
        "ACTIONS_ID_TOKEN_REQUEST_URL": f"{hub.url}/oidc?api-version=2.0",
        "ACTIONS_ID_TOKEN_REQUEST_TOKEN": REQUEST_TOKEN,
        "GITHUB_ACTIONS": "true",
    }


def trusted_hub(hub, exchange=None):
    hub.routes = {
        "/oidc": (200, {"value": JWT}),
        "/api/publish-token": exchange if exchange is not None else (200, {
            "token": ENS,
            "expiresAt": "2026-12-29T12:00:00.000Z",
            "deck": "octo-author/demo-deck",
            "repository": "octo-author/verbs-deck",
        }),
    }
    return hub


def paths(hub):
    return [r["path"] for r in hub.requests]


def test_oidc_exchange_then_publish_with_ens_token(hub, tmp_path):
    dist = deck_dist(tmp_path)
    trusted_hub(hub)
    result = run(dist, hub.url + "/", **oidc_env(hub))  # ENGRAMI_TOKEN set too: OIDC wins
    assert result.returncode == 0, result.stdout + result.stderr
    assert paths(hub) == ["/oidc", "/api/publish-token", "/api/publish/en", "/api/publish/fr"]
    oidc, exchange, *publishes = hub.requests
    assert oidc["method"] == "GET"
    assert oidc["auth"] == f"Bearer {REQUEST_TOKEN}"
    assert parse_qs(oidc["query"]) == {"api-version": ["2.0"], "audience": [hub.url]}
    assert exchange["method"] == "POST"
    assert exchange["auth"] is None
    assert exchange["ctype"] == "application/json"
    assert json.loads(exchange["body"]) == {"oidc": JWT, "deck": "demo-deck"}
    assert all(r["auth"] == f"Bearer {ENS}" for r in publishes)
    lines = result.stdout.splitlines()
    assert lines[0] == f"::add-mask::{ENS}"
    assert "Publishing octo-author/demo-deck as verified from octo-author/verbs-deck" in lines
    assert "::warning::" not in result.stdout and "::notice::" not in result.stdout


def test_exchange_refused_falls_back_to_engrami_token_with_warning(hub, tmp_path):
    dist = deck_dist(tmp_path)
    trusted_hub(hub, (403, NOT_LINKED))
    result = run(dist, hub.url, **oidc_env(hub))
    assert result.returncode == 0, result.stdout + result.stderr
    assert paths(hub) == ["/oidc", "/api/publish-token", "/api/publish/en", "/api/publish/fr"]
    assert all(r["auth"] == f"Bearer {TOKEN}" for r in hub.requests[2:])
    assert (
        "::warning::Publishing with ENGRAMI_TOKEN: This repository is not linked to the deck "
        "demo-deck on Engrami: link it from your author space."
    ) in result.stdout.splitlines()
    assert "::add-mask::" not in result.stdout


def test_exchange_refused_without_token_fails_with_hub_errors(hub, tmp_path):
    dist = deck_dist(tmp_path)
    trusted_hub(hub, (403, NOT_LINKED))
    result = run(dist, hub.url, token=None, **oidc_env(hub))
    assert result.returncode == 1
    assert paths(hub) == ["/oidc", "/api/publish-token"]
    errors = [l for l in result.stdout.splitlines() if l.startswith("::error::")]
    assert errors == [
        "::error::deck: This repository is not linked to the deck demo-deck on Engrami: "
        "link it from your author space."
    ]


def test_oidc_request_failing_falls_back_or_fails(hub, tmp_path):
    dist = deck_dist(tmp_path)
    trusted_hub(hub)
    hub.routes["/oidc"] = (403, {"message": "no permission"})
    fallback = run(dist, hub.url, **oidc_env(hub))
    assert fallback.returncode == 0, fallback.stdout + fallback.stderr
    assert "/api/publish-token" not in paths(hub)
    assert any(
        l.startswith("::warning::Publishing with ENGRAMI_TOKEN: ") and "OIDC" in l
        for l in fallback.stdout.splitlines()
    )
    hub.requests.clear()
    failed = run(dist, hub.url, token=None, **oidc_env(hub))
    assert failed.returncode == 1
    assert paths(hub) == ["/oidc"]
    assert any(l.startswith("::error::oidc: ") for l in failed.stdout.splitlines())


def test_no_oidc_uses_token_with_notice_in_actions(hub, tmp_path):
    dist = deck_dist(tmp_path)
    notice = (
        "::notice::Link this repository on Engrami and grant id-token: write to publish "
        "without a token."
    )
    in_actions = run(dist, hub.url, GITHUB_ACTIONS="true")
    assert in_actions.returncode == 0, in_actions.stdout + in_actions.stderr
    assert notice in in_actions.stdout.splitlines()
    assert paths(hub) == ["/api/publish/en", "/api/publish/fr"]
    assert all(r["auth"] == f"Bearer {TOKEN}" for r in hub.requests)
    elsewhere = run(dist, hub.url)
    assert elsewhere.returncode == 0
    assert "::notice::" not in elsewhere.stdout


def test_no_credentials_fails_with_guidance(hub, tmp_path):
    dist = deck_dist(tmp_path)
    result = run(dist, hub.url, token=None, GITHUB_ACTIONS="true")
    assert result.returncode == 1
    assert [l for l in result.stdout.splitlines() if l.startswith("::error::")] == [
        f"::error::{GUIDANCE}"
    ]
    assert hub.requests == []


def test_deck_input_is_sent_as_is(hub, tmp_path):
    dist = deck_dist(tmp_path, ids=("demo-deck", "other-deck"))  # the input wins over deck.id
    trusted_hub(hub)
    result = run(dist, hub.url, token=None, ENGRAMI_DECK="octo-author/demo-deck", **oidc_env(hub))
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(hub.requests[1]["body"]) == {"oidc": JWT, "deck": "octo-author/demo-deck"}


def test_editions_with_different_deck_ids_fail_before_exchange(hub, tmp_path):
    dist = deck_dist(tmp_path, ids=("demo-deck", "other-deck"))
    trusted_hub(hub)
    failed = run(dist, hub.url, token=None, **oidc_env(hub))
    assert failed.returncode == 1
    assert hub.requests == []  # neither the OIDC token nor the exchange was asked for
    errors = [l for l in failed.stdout.splitlines() if l.startswith("::error::")]
    assert len(errors) == 1 and errors[0].startswith("::error::deck: ")
    assert "deck.id" in errors[0]
    fallback = run(dist, hub.url, **oidc_env(hub))
    assert fallback.returncode == 0, fallback.stdout + fallback.stderr
    assert "/api/publish-token" not in paths(hub)
    assert any(
        l.startswith("::warning::Publishing with ENGRAMI_TOKEN: ") and "deck.id" in l
        for l in fallback.stdout.splitlines()
    )
    assert all(r["auth"] == f"Bearer {TOKEN}" for r in hub.requests)


def test_editions_with_unreadable_deck_json_fail_before_exchange(hub, tmp_path):
    dist = deck_dist(tmp_path)
    (dist / "fr" / "deck.json").write_text("{not json")
    trusted_hub(hub)
    result = run(dist, hub.url, token=None, **oidc_env(hub))
    assert result.returncode == 1
    assert hub.requests == []


def test_exchange_retries_429_after_retry_after(hub, tmp_path):
    dist = deck_dist(tmp_path)
    busy = {"status": "rejected", "errors": [{"where": "rate", "message": "Too many exchanges."}]}
    trusted_hub(hub)
    ok = hub.routes["/api/publish-token"]
    hub.routes["/api/publish-token"] = [(429, busy, {"Retry-After": "0"}), ok]
    result = run(dist, hub.url, token=None, **oidc_env(hub))
    assert result.returncode == 0, result.stdout + result.stderr
    assert paths(hub) == [
        "/oidc", "/api/publish-token", "/api/publish-token", "/api/publish/en", "/api/publish/fr",
    ]
    assert hub.requests[1]["body"] == hub.requests[2]["body"]


def test_no_secret_in_output(hub, tmp_path):
    dist = deck_dist(tmp_path)
    outputs = []
    trusted_hub(hub)
    outputs.append(run(dist, hub.url, **oidc_env(hub)))  # verified
    trusted_hub(hub, (401, {"status": "rejected", "errors": [{"where": "oidc", "message": "bad"}]}))
    outputs.append(run(dist, hub.url, **oidc_env(hub)))  # fallback
    outputs.append(run(dist, hub.url, token=None, **oidc_env(hub)))  # refused
    trusted_hub(hub)
    hub.routes["/oidc"] = (500, {"value": JWT})
    outputs.append(run(dist, hub.url, **oidc_env(hub)))  # OIDC request failing
    outputs.append(run(dist, hub.url, GITHUB_ACTIONS="true"))  # no OIDC
    for r in outputs:
        text = "\n".join(
            l for l in (r.stdout + "\n" + r.stderr).splitlines()
            if l != f"::add-mask::{ENS}"
        )
        for secret in (JWT, REQUEST_TOKEN, TOKEN, ENS):
            assert secret not in text
    assert outputs[0].stdout.splitlines()[0] == f"::add-mask::{ENS}"
