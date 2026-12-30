"""Publish compiled Engrami editions to a hub. Standard library only.

The single implementation behind `engrami publish` and the Action's `publish` command
(action/publish.py imports this module from the Action's checkout, without installing anything).

For each <dist>/<edition>/ containing deck.json, the edition directory is archived as tar.gz
(members relative to the edition directory: deck.json, media/...) and POSTed to
<hub>/api/publish/<edition> with the deck's bearer token. Stops at the first failed edition.

Media are sent once. Before the editions, the client asks the hub which of the files listed in the
editions' `media[]` it does not hold yet (POST /api/publish-missing, the union of all editions,
deduplicated by sha256), uploads only those (POST /api/publish-media, tar.gz chunks whose members
are named by sha256), then publishes light editions: deck.json without the media the hub holds.
A hub without these endpoints (404) gets full archives, as before.

The bearer token comes from `acquire_token`: inside GitHub Actions with `id-token: write`, a GitHub
OIDC token exchanged at <hub>/api/publish-token for a short-lived `ens_` token (verified
publishing); otherwise, or when the hub refuses the exchange, ENGRAMI_TOKEN.
"""

from __future__ import annotations  # the Action may run this with a runner's Python 3.9

import hashlib
import io
import json
import os
import re
import sys
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.response
from collections.abc import Mapping
from http.client import HTTPMessage
from pathlib import Path
from typing import IO, NamedTuple, Protocol, cast

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}

# The hub's default upload limit (100 MB): a larger archive is refused before it is sent.
DEFAULT_MAX_BYTES = 104_857_600

# Seconds to wait for the hub's answer. The hub may queue an upload for a publish slot (30 s), then
# run the checker (up to 120 s) and the notetype comparison (up to 120 s): 330 s covers the worst case.
POST_TIMEOUT = 330

# Media sent once (the hub's limits, with a margin under its 100 MB per upload).
MEDIA_FILE_MAX = 10_485_760
MEDIA_CHUNK_BYTES = 90_000_000
MEDIA_CHUNK_FILES = 20_000
MISSING_BATCH = 50_000
# Bytes counted per chunk member on top of its data: its tar header and padding.
_TAR_ENTRY = 1024

# 429 and 503 are retried after the hub's Retry-After: at most 5 attempts per request, and at most
# 15 minutes of waiting per request.
RETRY_ATTEMPTS = 5
RETRY_WAIT_MAX = 900
RETRY_DEFAULT = 30
SLEEP = time.sleep

_SHA256 = re.compile(r"[0-9a-f]{64}")
_MEDIA_GONE = 2
_NOTHING: frozenset[str] = frozenset()


def esc(value: object) -> str:
    """Escape a value for a GitHub workflow command line (anti-injection)."""
    return str(value).replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _plain(value: object) -> str:
    """A hub-provided value on one terminal line."""
    return str(value).replace("\r", " ").replace("\n", " ")


class Reporter(Protocol):
    def error(self, message: str) -> None: ...
    def warning(self, edition: str, message: str) -> None: ...
    def warn(self, message: str) -> None: ...
    def notice(self, message: str) -> None: ...
    def info(self, message: str) -> None: ...
    def mask(self, secret: str) -> None: ...
    def published(
        self, edition: str, status: str, version: str, notes: str
    ) -> None: ...
    def media(self, listed: int, uploaded: int, chunks: int) -> None: ...


def _media_line(listed: int, uploaded: int, chunks: int) -> str:
    return f"media: {listed} files listed, {uploaded} uploaded in {chunks} " + (
        "chunk" if chunks == 1 else "chunks"
    )


class GithubReporter:
    """GitHub workflow annotations, as the Action has always printed them."""

    def error(self, message: str) -> None:
        print(f"::error::{esc(message)}")

    def warning(self, edition: str, message: str) -> None:
        print(f"::warning::{esc(edition)}: {esc(message)}")

    def warn(self, message: str) -> None:
        print(f"::warning::{esc(message)}")

    def notice(self, message: str) -> None:
        print(f"::notice::{esc(message)}")

    def info(self, message: str) -> None:
        print(esc(message))

    def mask(self, secret: str) -> None:
        print(f"::add-mask::{esc(secret)}")

    def published(self, edition: str, status: str, version: str, notes: str) -> None:
        print(f"{edition}: {esc(status)} (version {esc(version)}, {esc(notes)} notes)")

    def media(self, listed: int, uploaded: int, chunks: int) -> None:
        print(_media_line(listed, uploaded, chunks))


class TextReporter:
    """Plain text for a terminal: results on stdout, problems on stderr."""

    def error(self, message: str) -> None:
        print(f"error: {_plain(message)}", file=sys.stderr)

    def warning(self, edition: str, message: str) -> None:
        print(f"warning: {edition}: {_plain(message)}", file=sys.stderr)

    def warn(self, message: str) -> None:
        print(f"warning: {_plain(message)}", file=sys.stderr)

    def notice(self, message: str) -> None:
        print(f"note: {_plain(message)}", file=sys.stderr)

    def info(self, message: str) -> None:
        print(_plain(message))

    def mask(self, secret: str) -> None:
        # Only reached inside GitHub Actions (OIDC): the runner hides the value in its logs.
        print(f"::add-mask::{esc(secret)}")

    def published(self, edition: str, status: str, version: str, notes: str) -> None:
        print(
            f"{edition}: {_plain(status)} (version {_plain(version)}, {_plain(notes)} notes)"
        )

    def media(self, listed: int, uploaded: int, chunks: int) -> None:
        print(_media_line(listed, uploaded, chunks))


class JsonReporter:
    """Collects the outcome; `report()` is printed once at the end."""

    def __init__(self) -> None:
        self.ok: bool = True
        self.problems: list[str] = []
        self.editions: list[dict[str, object]] = []
        self._warnings: dict[str, list[str]] = {}
        self._media: dict[str, int] | None = None
        self.messages: list[str] = []

    def error(self, message: str) -> None:
        self.ok = False
        self.problems.append(message)

    def warning(self, edition: str, message: str) -> None:
        self._warnings.setdefault(edition, []).append(message)

    def warn(self, message: str) -> None:
        self.messages.append(message)

    def notice(self, message: str) -> None:
        self.messages.append(message)

    def info(self, message: str) -> None:
        self.messages.append(message)

    def mask(self, secret: str) -> None:
        # stdout stays one JSON document; the runner reads workflow commands on stderr too.
        print(f"::add-mask::{esc(secret)}", file=sys.stderr)

    def published(self, edition: str, status: str, version: str, notes: str) -> None:
        self.editions.append(
            {
                "edition": edition,
                "status": status,
                "version": version,
                "notes": notes,
                "warnings": self._warnings.get(edition, []),
            }
        )

    def media(self, listed: int, uploaded: int, chunks: int) -> None:
        self._media = {"listed": listed, "uploaded": uploaded, "chunks": chunks}

    def report(self) -> dict[str, object]:
        report: dict[str, object] = {
            "ok": self.ok,
            "editions": self.editions,
            "errors": self.problems,
        }
        if self._media is not None:
            report["media"] = self._media
        if self.messages:
            report["messages"] = self.messages
        return report


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow redirects: they could forward the bearer token elsewhere.

    No `typing.override` here: the Action runs this module with the runner's own python3, which
    may predate 3.12.
    """

    def redirect_request(  # pyright: ignore[reportImplicitOverride]
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: HTTPMessage,
        newurl: str,
    ) -> urllib.request.Request | None:
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def build_archive(edition_dir: Path, skip: frozenset[str] = _NOTHING) -> bytes:
    """The edition as tar.gz; `skip` names media the hub holds (left out of a light edition)."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for path in sorted(edition_dir.rglob("*")):
            name = path.relative_to(edition_dir).as_posix()
            if path.is_file() and name not in skip:
                tar.add(path, arcname=name)
    return buf.getvalue()


def check_hub_url(hub_url: str) -> str | None:
    parts = urllib.parse.urlsplit(hub_url)
    if parts.scheme == "https" and parts.hostname:
        return None
    if parts.scheme == "http" and parts.hostname in LOCAL_HOSTS:
        return None
    return (
        "hub-url must use https (plain http is only allowed for localhost), "
        "so the token is never sent in clear text."
    )


def post(
    url: str, token: str | None, data: bytes, content_type: str = "application/gzip"
) -> tuple[int, bytes, str]:
    """Return (status, body bytes, Retry-After header or ""). Never raises on HTTP errors.
    `token` None sends no Authorization header."""
    headers = {"Content-Type": content_type}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, method="POST", headers=headers)
    try:
        response = cast(
            urllib.response.addinfourl, _OPENER.open(req, timeout=POST_TIMEOUT)
        )
        with response:
            return response.status or 200, response.read(), ""
    except urllib.error.HTTPError as err:
        return err.code, err.read(), err.headers.get("Retry-After") or ""


def _retry_delay(header: str) -> int:
    header = header.strip()
    if header.isascii() and header.isdigit():
        return int(header)
    return RETRY_DEFAULT


def send(
    url: str, token: str | None, data: bytes, content_type: str = "application/gzip"
) -> tuple[int, dict[str, object] | None]:
    """POST, retrying 429 and 503 after Retry-After; (status, JSON object body or None)."""
    waited = 0
    attempt = 1
    while True:
        status, raw, retry_after = post(url, token, data, content_type)
        if status not in (429, 503) or attempt >= RETRY_ATTEMPTS:
            break
        delay = _retry_delay(retry_after)
        if waited + delay > RETRY_WAIT_MAX:
            break
        SLEEP(delay)
        waited += delay
        attempt += 1
    try:
        parsed = cast(object, json.loads(raw))
    except ValueError:
        return status, None
    return status, cast(dict[str, object], parsed) if isinstance(parsed, dict) else None


def _errors(body: dict[str, object] | None) -> list[dict[str, object]]:
    errors = body.get("errors") if body else None
    if not isinstance(errors, list):
        return []
    return [
        cast(dict[str, object], e)
        for e in cast(list[object], errors)
        if isinstance(e, dict)
    ]


def _report_refusal(
    reporter: Reporter, where: str, status: int, body: dict[str, object] | None
) -> None:
    entries = _errors(body)
    if entries:
        for e in entries:
            reporter.error(f"{e.get('where', where)}: {e.get('message', '')}")
    else:
        reporter.error(f"{where}: hub responded with HTTP {status}")


def _unreachable(reporter: Reporter, where: str, err: OSError) -> None:
    reason = cast(object, getattr(err, "reason", err))
    reporter.error(f"{where}: could not reach the hub ({type(reason).__name__}).")


def publish_edition(
    base: str,
    token: str,
    edition: str,
    edition_dir: Path,
    reporter: Reporter,
    max_bytes: int = DEFAULT_MAX_BYTES,
    skip: frozenset[str] = _NOTHING,
    media_gone_retry: bool = False,
) -> int:
    """0 if published, 1 if not. With `media_gone_retry`, a 409 on `media` (a file sent ahead
    was collected meanwhile) returns 2 without reporting it, so the caller can re-run the cycle."""
    url = f"{base}/api/publish/{urllib.parse.quote(edition)}"
    archive = build_archive(edition_dir, skip)
    if len(archive) > max_bytes:
        reporter.error(
            f"{edition}: the archive is {len(archive)} bytes, more than max-bytes ({max_bytes}); "
            + "the hub would refuse it. Make the deck smaller (media files), or raise max-bytes "
            + "if your hub accepts more."
        )
        return 1
    try:
        status, body = send(url, token, archive)
    except (urllib.error.URLError, OSError) as err:
        _unreachable(reporter, edition, err)
        return 1

    if body is None or status >= 400:
        if (
            media_gone_retry
            and status == 409
            and any(e.get("where") == "media" for e in _errors(body))
        ):
            return _MEDIA_GONE
        _report_refusal(reporter, edition, status, body)
        return 1

    warnings = body.get("warnings")
    for w in cast(list[object], warnings) if isinstance(warnings, list) else []:
        reporter.warning(edition, str(w))
    reporter.published(
        edition,
        str(body.get("status", "?")),
        str(body.get("version", "?")),
        str(body.get("notes", "?")),
    )
    return 0


class MediaFile(NamedTuple):
    """A file of an edition's media/ that matches its media[] entry in deck.json."""

    filename: str
    sha256: str
    size: int
    path: Path


def _sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def edition_media(edition_dir: Path) -> list[MediaFile]:
    """The edition's media that can be sent ahead: listed in deck.json's media[], present in
    media/ with the listed size and sha256, at most 10 MiB. Anything else stays in the edition's
    archive, where the hub's checker reports it as it always has."""
    try:
        deck = cast(object, json.loads((edition_dir / "deck.json").read_bytes()))
    except (OSError, ValueError):
        return []
    entries = (
        cast(dict[str, object], deck).get("media") if isinstance(deck, dict) else None
    )
    if not isinstance(entries, list):
        return []
    found: list[MediaFile] = []
    for raw in cast(list[object], entries):
        if not isinstance(raw, dict):
            continue
        entry = cast(dict[str, object], raw)
        name, digest, size = (
            entry.get("filename"),
            entry.get("sha256"),
            entry.get("size"),
        )
        if not (
            isinstance(name, str)
            and name not in ("", ".", "..")
            and "/" not in name
            and "\\" not in name
            and isinstance(digest, str)
            and _SHA256.fullmatch(digest)
            and isinstance(size, int)
            and not isinstance(size, bool)
            and 0 <= size <= MEDIA_FILE_MAX
        ):
            continue
        path = edition_dir / "media" / name
        try:
            if not path.is_file() or path.stat().st_size != size:
                continue
            if _sha256_of(path) != digest:
                continue
        except OSError:
            continue
        found.append(MediaFile(name, digest, size, path))
    return found


def _chunks(files: list[MediaFile], budget: int) -> list[list[MediaFile]]:
    """Groups of at most MEDIA_CHUNK_FILES files and about `budget` bytes each."""
    groups: list[list[MediaFile]] = []
    current: list[MediaFile] = []
    used = 0
    for f in files:
        cost = f.size + _TAR_ENTRY
        if current and (used + cost > budget or len(current) >= MEDIA_CHUNK_FILES):
            groups.append(current)
            current, used = [], 0
        current.append(f)
        used += cost
    if current:
        groups.append(current)
    return groups


def _chunk_archive(files: list[MediaFile]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for f in files:
            tar.add(f.path, arcname=f.sha256)
    return buf.getvalue()


def send_media(
    base: str,
    token: str,
    media: list[MediaFile],
    reporter: Reporter,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> frozenset[str] | None:
    """Make the hub hold every file of `media` (deduplicated by sha256): ask which are missing,
    upload those. Returns the sha256 the hub holds now (empty for a hub without the endpoints,
    which then gets full archives), or None after reporting a failure."""
    unique: dict[str, MediaFile] = {}
    for f in media:
        _ = unique.setdefault(f.sha256, f)
    if not unique:
        return frozenset()
    asked = list(unique.values())
    missing: list[MediaFile] = []
    for start in range(0, len(asked), MISSING_BATCH):
        batch = asked[start : start + MISSING_BATCH]
        payload = json.dumps(
            {"media": [{"sha256": f.sha256, "size": f.size} for f in batch]}
        ).encode()
        try:
            status, body = send(
                f"{base}/api/publish-missing", token, payload, "application/json"
            )
        except (urllib.error.URLError, OSError) as err:
            _unreachable(reporter, "media", err)
            return None
        if status == 404:
            return frozenset()
        answer = body.get("missing") if body is not None and status < 400 else None
        if not isinstance(answer, list):
            _report_refusal(reporter, "media", status, body)
            return None
        wanted = {str(s) for s in cast(list[object], answer)}
        missing.extend(f for f in batch if f.sha256 in wanted)

    groups = _chunks(missing, min(MEDIA_CHUNK_BYTES, max_bytes))
    for group in groups:
        archive = _chunk_archive(group)
        if len(archive) > max_bytes:
            reporter.error(
                f"media: a chunk of {len(group)} files is {len(archive)} bytes, more than "
                + f"max-bytes ({max_bytes}); the hub would refuse it. Raise max-bytes if your "
                + "hub accepts more."
            )
            return None
        try:
            status, body = send(f"{base}/api/publish-media", token, archive)
        except (urllib.error.URLError, OSError) as err:
            _unreachable(reporter, "media", err)
            return None
        if body is None or status >= 400:
            _report_refusal(reporter, "media", status, body)
            return None
    reporter.media(len(unique), len(missing), len(groups))
    return frozenset(unique)


def _publish_editions(
    base: str, token: str, editions: list[Path], reporter: Reporter, max_bytes: int
) -> int:
    """Send the media once, then publish each edition light. A 409 on `media` (a file sent
    ahead expired meanwhile) re-runs the cycle once, from that edition on."""
    retried = False
    start = 0
    while True:
        rest = editions[start:]
        media = {e: edition_media(e) for e in rest}
        held = send_media(
            base,
            token,
            [f for files in media.values() for f in files],
            reporter,
            max_bytes,
        )
        if held is None:
            return 1
        for offset, edition_dir in enumerate(rest):
            skip = frozenset(
                f"media/{f.filename}" for f in media[edition_dir] if f.sha256 in held
            )
            code = publish_edition(
                base,
                token,
                edition_dir.name,
                edition_dir,
                reporter,
                max_bytes,
                skip,
                media_gone_retry=not retried,
            )
            if code == _MEDIA_GONE:
                retried = True
                start += offset
                break
            if code:
                return 1
        else:
            return 0


OIDC_TIMEOUT = 30

NO_CREDENTIALS = (
    "No credentials to publish: link this repository on Engrami and grant the publish job "
    "id-token: write, or set ENGRAMI_TOKEN."
)
TOKEN_REQUIRED = "ENGRAMI_TOKEN is required for the publish command."
LINK_NOTICE = "Link this repository on Engrami and grant id-token: write to publish without a token."


class OidcError(Exception):
    """GitHub gave no OIDC token; the message never holds a token."""


class _Refusal(Exception):
    """No verified token: (where, message) pairs to report or to repeat in the warning."""

    def __init__(self, problems: list[tuple[str, str]]) -> None:
        super().__init__("refused")
        self.problems: list[tuple[str, str]] = problems


def oidc_available(env: Mapping[str, str]) -> bool:
    """The job may ask GitHub for an OIDC token (`permissions: id-token: write`)."""
    return bool(
        env.get("ACTIONS_ID_TOKEN_REQUEST_URL")
        and env.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN")
    )


def hub_origin(base: str) -> str:
    """`scheme://host[:port]` of the hub URL, as the hub computes its own origin (the OIDC
    audience): lowercase, default port left out."""
    parts = urllib.parse.urlsplit(base)
    scheme = parts.scheme.lower()
    host = parts.hostname or ""
    if ":" in host:
        host = f"[{host}]"
    port = parts.port
    if port is not None and (scheme, port) not in (("https", 443), ("http", 80)):
        host = f"{host}:{port}"
    return f"{scheme}://{host}"


def request_oidc_token(env: Mapping[str, str], audience: str) -> str:
    """A GitHub OIDC token (JWT) for `audience`. Raises OidcError."""
    url = env["ACTIONS_ID_TOKEN_REQUEST_URL"]
    separator = "&" if "?" in url else "?"
    req = urllib.request.Request(
        f"{url}{separator}audience={urllib.parse.quote(audience, safe='')}",
        method="GET",
        headers={
            "Authorization": f"Bearer {env['ACTIONS_ID_TOKEN_REQUEST_TOKEN']}",
            "Accept": "application/json",
        },
    )
    try:
        response = cast(
            urllib.response.addinfourl, _OPENER.open(req, timeout=OIDC_TIMEOUT)
        )
        with response:
            raw = response.read()
    except urllib.error.HTTPError as err:
        raise OidcError(f"GitHub answered HTTP {err.code}") from None
    except (urllib.error.URLError, OSError) as err:
        reason = cast(object, getattr(err, "reason", err))
        raise OidcError(
            f"could not reach GitHub's token service ({type(reason).__name__})"
        ) from None
    try:
        parsed = cast(object, json.loads(raw))
    except ValueError:
        parsed = None
    value = (
        cast(dict[str, object], parsed).get("value")
        if isinstance(parsed, dict)
        else None
    )
    if not isinstance(value, str) or not value:
        raise OidcError("GitHub's answer holds no token")
    return value


def deck_id_of(editions: list[Path]) -> str | None:
    """The `deck.id` all editions share; None when they disagree or one cannot be read."""
    ids: set[str] = set()
    for edition_dir in editions:
        try:
            parsed = cast(object, json.loads((edition_dir / "deck.json").read_bytes()))
        except (OSError, ValueError):
            return None
        deck = (
            cast(dict[str, object], parsed).get("deck")
            if isinstance(parsed, dict)
            else None
        )
        deck_id = (
            cast(dict[str, object], deck).get("id") if isinstance(deck, dict) else None
        )
        if not isinstance(deck_id, str) or not deck_id:
            return None
        ids.add(deck_id)
    return ids.pop() if len(ids) == 1 else None


def exchange(base: str, jwt: str, deck: str) -> tuple[int, dict[str, object] | None]:
    """POST the OIDC token to <hub>/api/publish-token (no Authorization), retrying 429 and 503
    as every other request; (status, JSON object body or None)."""
    payload = json.dumps({"oidc": jwt, "deck": deck}).encode()
    return send(f"{base}/api/publish-token", None, payload, "application/json")


def _verified_token(
    env: Mapping[str, str], base: str, editions: list[Path]
) -> tuple[str, str, str]:
    """(ens_ token, deck, repository) from the hub, or raises _Refusal."""
    deck = env_value(env, "DECK") or deck_id_of(editions)
    if not deck:
        raise _Refusal(
            [
                (
                    "deck",
                    "Cannot tell which deck to publish: the editions' deck.json do not all "
                    + "carry the same deck.id, or one cannot be read.",
                )
            ]
        )
    try:
        jwt = request_oidc_token(env, hub_origin(base))
    except OidcError as err:
        raise _Refusal(
            [("oidc", f"Could not get a GitHub OIDC token: {err}.")]
        ) from None
    try:
        status, body = exchange(base, jwt, deck)
    except (urllib.error.URLError, OSError) as err:
        reason = cast(object, getattr(err, "reason", err))
        raise _Refusal(
            [("publish-token", f"could not reach the hub ({type(reason).__name__}).")]
        ) from None
    token = body.get("token") if body is not None and status == 200 else None
    if not isinstance(token, str) or not token:
        problems = [
            (str(e.get("where", "publish-token")), str(e.get("message", "")))
            for e in _errors(body)
        ]
        raise _Refusal(
            problems or [("publish-token", f"hub responded with HTTP {status}")]
        )
    assert body is not None
    return token, str(body.get("deck", deck)), str(body.get("repository", "?"))


def acquire_token(
    env: Mapping[str, str], base: str, editions: list[Path], reporter: Reporter
) -> str | None:
    """The bearer token to publish with: a verified `ens_` token when GitHub gives an OIDC token
    and the hub accepts it, else ENGRAMI_TOKEN; None after reporting why there is none."""
    token = env_value(env, "TOKEN")
    if oidc_available(env):
        try:
            verified, deck, repository = _verified_token(env, base, editions)
        except _Refusal as refusal:
            if token:
                reporter.warn(
                    "Publishing with ENGRAMI_TOKEN: "
                    + " ".join(message for _, message in refusal.problems)
                )
                return token
            for where, message in refusal.problems:
                reporter.error(f"{where}: {message}")
            return None
        reporter.mask(verified)
        reporter.info(f"Publishing {deck} as verified from {repository}")
        return verified
    in_actions = env.get("GITHUB_ACTIONS") == "true"
    if token:
        if in_actions:
            reporter.notice(LINK_NOTICE)
        return token
    reporter.error(NO_CREDENTIALS if in_actions else TOKEN_REQUIRED)
    return None


def editions_in(dist: Path) -> list[Path]:
    if not dist.is_dir():
        return []
    return sorted(p for p in dist.iterdir() if (p / "deck.json").is_file())


def publish_dist(
    dist: Path,
    hub_url: str,
    token: str = "",
    *,
    reporter: Reporter,
    max_bytes: int = DEFAULT_MAX_BYTES,
    env: Mapping[str, str] | None = None,
) -> int:
    """Publish every edition of `dist`: 0 if all were published, 1 otherwise.

    `token` is ENGRAMI_TOKEN (may be empty); `env` (default: the process environment) gives the
    GitHub Actions variables that `acquire_token` reads."""
    if not hub_url:
        reporter.error("hub-url is required for the publish command.")
        return 1
    problem = check_hub_url(hub_url)
    if problem:
        reporter.error(problem)
        return 1
    editions = editions_in(dist)
    if not editions:
        reporter.error(f"No edition found in {dist} (expected <edition>/deck.json).")
        return 1
    base = hub_url.rstrip("/")
    credentials = {
        k: v
        for k, v in (os.environ if env is None else env).items()
        if k not in ("ENGRAMI_TOKEN", "DECKDOCK_TOKEN")
    }
    if token:
        credentials["ENGRAMI_TOKEN"] = token
    bearer = acquire_token(credentials, base, editions, reporter)
    if bearer is None:
        return 1
    return _publish_editions(base, bearer, editions, reporter, max_bytes)


def parse_max_bytes(raw: str) -> int | None:
    """A positive number of bytes (ASCII digits only), or None."""
    raw = raw.strip()
    if not raw:
        return DEFAULT_MAX_BYTES
    if raw.isascii() and raw.isdigit() and int(raw) > 0:
        return int(raw)
    return None


def env_value(env: Mapping[str, str], suffix: str) -> str:
    """`ENGRAMI_<suffix>`, else the pre-rename `DECKDOCK_<suffix>`, else ""."""
    return env.get(f"ENGRAMI_{suffix}") or env.get(f"DECKDOCK_{suffix}") or ""


def main_from_env(env: Mapping[str, str] = os.environ) -> int:
    """The Action's entry point: ENGRAMI_HUB_URL, ENGRAMI_TOKEN (optional with OIDC),
    ENGRAMI_DECK (optional), ENGRAMI_PATH, ENGRAMI_MAX_BYTES."""
    reporter = GithubReporter()
    hub_url = env_value(env, "HUB_URL").strip()
    token = env_value(env, "TOKEN")
    dist = Path(env_value(env, "PATH") or "dist")
    raw_max = env_value(env, "MAX_BYTES")
    if not hub_url:
        reporter.error("hub-url is required for the publish command.")
        return 1
    problem = check_hub_url(hub_url)
    if problem:
        reporter.error(problem)
        return 1
    max_bytes = parse_max_bytes(raw_max)
    if max_bytes is None:
        reporter.error(
            f"max-bytes must be a positive number of bytes, not {raw_max.strip()!r}."
        )
        return 1
    return publish_dist(
        dist, hub_url, token, reporter=reporter, max_bytes=max_bytes, env=env
    )
