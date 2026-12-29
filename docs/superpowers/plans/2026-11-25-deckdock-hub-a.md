# DeckDock hub, stage A: implementation plan

> **For agents:** REQUIRED sub-skill: superpowers:subagent-driven-development (recommended) or superpowers:executing-plans, task by task. Steps are checkboxes (`- [ ]`).

**Goal:** a public hub where authors publish their decks from their CI with a token, where an admin approves new decks, and which serves a catalog as well as the files for the current Anki add-on.

**Architecture:** a new site `deckdock-hub` created from `site-starter`, with the `accounts` module and its own `decks` module (the starter's hexagonal architecture). Files are stored by hash on a VPS volume, metadata in Postgres. Upload checking goes through the Python library `deckdock`, bundled in the image. The `deckdock` monorepo gets the non-strict JSON check, the note type comparison and the Action's `publish` command.

**Stack:** Next.js 16.4, Payload 3.90.2, Postgres, Better Auth (`accounts` module), Python 3 standard library (`deckdock`), composite GitHub Actions, `node:test`, Playwright and axe, pytest.

**Spec:** `docs/superpowers/specs/2026-11-25-deckdock-hub-a-design.md` (with its "Clarifications after review"). Context: `docs/superpowers/specs/2026-11-25-deckdock-hub-decisions.md`, `spec/deckdock-1.md` (sections "Publishing layout" and "Changing a published notetype").

## Global constraints

- **Repositories.** `NayanChauveau/deckdock` (monorepo: `cli/`, `action/`, `addon/`, `spec/`), `NayanChauveau/deckdock-template`, and the new `NayanChauveau/deckdock-hub`, cloned into `~/Documents/projets-perso/deckdock-hub`.
- **Commits and pushes.** In `deckdock-hub`, the rules of the starter's `AGENTS.md` apply: no commit without the owner's explicit approval, and a separate approval for each push. In `deckdock` and `deckdock-template`, local commits are allowed on a working branch. Never push without approval. Never touch the VPS: production only changes through CI.
- **Tests.** Fast loop while working (starter's `AGENTS.md`): `pnpm test:unit` and the relevant groups. The full suite `pnpm test` only before asking to commit or push.
- The hub is a **consumer** of the format: it validates in **non-strict** mode.
- **Service address** of a deck: `<base>` = `https://<domain>/d/<handle>/<deck-id>`. It serves `<base>/index.json` (`deckdock-index/1`), `<base>/<edition>/deck.json` and `<base>/<edition>/media/<file>`, identical to the "Publishing layout" section. The address to paste into the add-on is `<base>/<edition>/`.
- **Publish tokens:**
  - prefix `ddk_` followed by 32 random bytes encoded in base64url;
  - one token per deck, shown only once;
  - stored as sha256, compared in constant time.
- **Uploads:**
  - a `tar.gz` archive of a `dist/<edition>/` folder;
  - a limit of **100 MB** compressed at launch, adjustable through the `HUB_MAX_UPLOAD_BYTES` variable;
  - decompressed size at most 524,288,000 bytes (500 MiB) and at most 20,000 files;
  - no absolute path, no `..`, no symbolic or hard link, no special file.
- **Public handle:** `^[a-z0-9](?:[a-z0-9-]{1,28}[a-z0-9])$` (3 to 30 characters), unique, not changeable once a deck is published.
- **Deck statuses:** `pending` → `approved` ↔ `hidden`, and also `pending` → `hidden`. Only an admin who has passed two-factor authentication changes the status.
- **Version `"dev"` is refused** at publish time. The same `deck.version` with identical content is accepted without creating anything; with different content, it is refused with 409.
- **Card content and media:** never executed in the site's domain. The preview goes through an `iframe sandbox` without `allow-same-origin`, and media are served with `X-Content-Type-Options: nosniff` and a CSP `default-src 'none'; sandbox`.
- Visible text in French and English. Code, comments and commit messages in English.

## Points to watch

1. **Booby-trapped archive** (`../` path, symbolic link, decompression bomb): refused before any write outside the temporary folder. Test in Task 5.
2. **CI rerun twice for the same commit**: the second publish answers 200 "already published" with no duplicate. Test in Task 6.
3. **One deck's token used to publish another deck** (different `deck.id`): 409, nothing is written. Test in Task 6.
4. **Card template containing `<script>` or an SVG media file with JavaScript**: does not run on the hub's domain. Tests in Task 7 (media) and Task 9 (preview).
5. **New version that removes a field from a published note type**: 409, with a message explaining to create a new note type. Tests in Task 1 (library) and Task 6 (API).

---

### Task 1: `deckdock` — non-strict JSON check and note type comparison

**Files:**
- Modify: `cli/src/deckdock/cli.py`, `cli/src/deckdock/format/check.py` (if `check_dist` does not take `strict` yet)
- Create: `cli/src/deckdock/compat.py`
- Tests: `cli/tests/test_cli.py`, `cli/tests/test_compat.py`
- Then re-copy the add-on's bundled copy with `addon/scripts/vendor.py` (the equality test requires it)

**Interfaces:**
- Produces: `deckdock check [DIST] [--non-strict] [--json]`.
  - `--json` prints `{"ok": bool, "issues": [{"path": str, "where": str, "message": str}]}` on standard output.
  - The exit code stays 1 if there are errors.
- Produces: `deckdock.compat.notetype_changes(previous: CompiledDeck, new: CompiledDeck) -> list[NotetypeChange]`, with `NotetypeChange(notetype: str, kind: Literal["appended_fields", "breaking"], detail: str)`. Note types are matched by `id`. A new or vanished note type is not a change.
- Produces: `deckdock compat PREVIOUS_DECK_JSON NEW_DECK_JSON [--json]`. The exit code is 1 if there is at least one `breaking`.

- [ ] **Step 1: failing tests:**
  - `test_check_non_strict_accepts_unknown_key`: a `deck.json` with an unknown key is refused without `--non-strict` and accepted with it.
  - `test_check_json_output`: the JSON output is valid, and `ok` and `issues` are correct.
  - `test_compat_appended_field`: a field added at the end gives an `appended_fields`.
  - `test_compat_breaking`: each case of the "Changing a published notetype" table gives a `breaking`: field removed, renamed, reordered, template added or removed, `kind` changed.
  - `test_compat_unchanged`: a modified template text or CSS gives `[]`.
- [ ] **Step 2:** `cd cli && uv run pytest -q` → FAIL.
- [ ] **Step 3: implement.** Reuse the structure rule already coded in `addon/src/deckdock_addon/engine.py` (`_structure_problem`) so that the hub and the add-on judge the same way. Do not import the add-on: the logic goes into the library, then the bundled copy is regenerated.
- [ ] **Step 4:** `cd cli && uv run pytest -q && uv run ruff check . && uv run basedpyright`, then `cd ../addon && uv run python scripts/vendor.py && uv run pytest -q`. Everything passes.
- [ ] **Step 5: commit** (`deckdock`): `feat(cli): non-strict JSON check and notetype compatibility`.

### Task 2: `deckdock` — the Action's `publish` command, and the template step

**Files:**
- Modify: `action/action.yml`, `action/README.md`
- Create: `action/publish.py`, in standard Python, called by the Action
- Tests: `action/tests/test_publish.py`, with a fake local `http.server` server
- Modify in `deckdock-template`: `.github/workflows/deck.yml`, `README.md`, `AGENTS.md` (one sentence)

**Interfaces:**
- Action inputs: `command` (`check` | `publish`), `path` (default `dist`), `hub-url` (required for `publish`, with no default value as long as the domain does not exist), `deckdock-ref`.
- The environment variable `DECKDOCK_TOKEN` is required for `publish`.
- For each `<path>/<edition>/`: a `tar.gz` archive of the folder, then `POST <hub-url>/api/publish/<edition>` with `Authorization: Bearer $DECKDOCK_TOKEN` and `Content-Type: application/gzip`.
- Expected response: JSON `{"status": "published" | "already_published" | "pending_review", "version": str, "notes": int, "warnings": [str], "errors": [{"where": str, "message": str}]}`.
- Any response ≥ 400 fails the step and prints each error with `::error::`. The `warnings` go through `::warning::`.

- [ ] **Step 1: failing tests:**
  - `test_publish_posts_each_edition`: two editions give two requests, with the right path and the `Authorization` header.
  - `test_publish_fails_with_hub_errors`: a 422 with two errors gives a non-zero exit and two `::error::` lines.
  - `test_publish_requires_token_and_hub_url`.
  - `test_publish_never_prints_token`: the token appears in no output.
- [ ] **Step 2:** `uv run --with pytest pytest action/tests -q` → FAIL.
- [ ] **Step 3: implement**, then validate the YAML with `uvx check-jsonschema --builtin-schema vendor.github-action action/action.yml`.
- [ ] **Step 4: template.**
  - Replace the commented-out "Publish to DeckDock hub" block of `deck.yml` with an active step.
  - Condition: `github.event_name == 'push' && github.ref == 'refs/heads/main'` and secret present. Put the secret in a job `env` and test `env.DECKDOCK_TOKEN != ''`, because `secrets` cannot be read in `if`.
  - It calls `NayanChauveau/deckdock/action@v2` with `command: publish`, `hub-url: ${{ vars.DECKDOCK_HUB_URL }}`, and only runs if that variable exists.
  - Validate with `uvx check-jsonschema --builtin-schema vendor.github-workflows .github/workflows/deck.yml`.
  - Document in one line: "To publish to the hub, add the `DECKDOCK_TOKEN` secret and the `DECKDOCK_HUB_URL` variable".
- [ ] **Step 5: commits** (`deckdock`, then `deckdock-template`): `feat(action): publish command`, then `ci: publish to the DeckDock hub when a token is set`.

### Task 3: `deckdock-hub` — site creation, `accounts` module, Python in the image

**Owner prerequisites (step 1 of `STARTER.md`):** create the repository with `gh repo create NayanChauveau/deckdock-hub --private --template NayanChauveau/site-starter --clone`, private or public as preferred. The domain must also be chosen. If it is not chosen yet, initialize with `--domain deckdock-hub.invalid`, then change it in `site.config.json` before deployment.

**Files:** generated by `init-site`. Then modify:
- `Dockerfile`: Python and the `deckdock` library in `production`;
- `docker-compose.prod.yml`: `hub-files` volume mounted on `/data/hub`, writes allowed only there;
- `site.config.json`: `modules.decks` section;
- a deployment test that checks Python is present in the image.

**Interfaces:**
- `init-site --slug deckdock-hub --name "DeckDock" --domain <domain> --port <free port> --locales fr,en --modules accounts`.
- In the `production` image:
  - `python3` is installed by `apt-get install --no-install-recommends python3-minimal`, without pip;
  - the library is copied into `/opt/deckdock` from `cli/src/deckdock`, at a pinned commit of `NayanChauveau/deckdock` (build argument `DECKDOCK_REF`);
  - `PYTHONPATH=/opt/deckdock`;
  - the command `python3 -m deckdock check --non-strict --json <dir>` works.
- The file path comes from the `HUB_DATA_DIR` variable: `/data/hub` in production, a temporary folder in tests.

- [ ] **Step 1: failing test:** in the image smoke test (`deploy/smoke.py` or its Python test), `docker run … python3 -m deckdock --version` responds. The container is read-only, except `/data/hub` and the tmpfs.
- [ ] **Step 2:** run this test → FAIL.
- [ ] **Step 3: implement.** Document in the hub's `README` the differences from the starter's hardened image: Python, and the writable volume.
- [ ] **Step 4:** `pnpm dev:setup`, then `pnpm test --group=static,database` and the image smoke test. Everything passes.
- [ ] **Step 5: commit**, with the owner's approval: `feat: DeckDock hub site from the starter, with Python checker in the image`.

### Task 4: `decks` module — data, rules and tokens

**Files:**
- Create: `src/modules/decks/` (`module.ts`, `domain/`, `application/`, `adapters/payload/`: collections `authors`, `decks`, `editions`, `versions`)
- Create: the generated and reviewed migration
- Tests: `tests/decks.domain.test.ts`, `tests/decks.integration.ts` (stage added to `tests/run.mjs`)

**Interfaces:**
- Domain (pure):
  - `validateHandle(handle: string): Result<Handle, 'invalid' | 'reserved'>` (reserved names: `admin`, `api`, `d`, `decks`, `compte`, `fr`, `en`);
  - `newPublishToken(random: (n: number) => Uint8Array): { token: string; hash: string }`;
  - `hashToken(token: string): string`;
  - `canTransition(from: DeckStatus, to: DeckStatus): boolean`.
- Collections:
  - `authors`: `customer` (relation `customers`, unique), `handle` (unique);
  - `decks`: `author`, `deckId` (unique per author), `status`, `approvedAt`, `hiddenReason`, `tokenHash`, `tokenLastUsedAt`;
  - `editions`: `deck`, `code`, `latestVersion`;
  - `versions`: `edition`, `version`, `receivedAt`, `summary` (json), `files` (json: name → `{ sha256, size }`), `deckJsonSha256`.
- Access:
  - a visitor only reads their own `authors` and `decks`, and never sees `tokenHash`;
  - writes only through the use cases;
  - status changeable only by a verified admin (`isVerifiedAdmin`);
  - `versions` is write-only for the system, with no update or deletion through the API.
- Use cases:
  - `chooseHandle(customerId, handle)`;
  - `createDeck(customerId, deckId) -> { deck, token }`;
  - `regenerateToken(customerId, deckId) -> token`;
  - `revokeToken(customerId, deckId)`;
  - `deckForToken(token) -> Deck | null`, which updates `tokenLastUsedAt`.

- [ ] **Step 1: failing tests:**
  - domain: valid and invalid handles, reserved names, status transitions;
  - token: `ddk_` prefix, at least 47 characters, and the hash does not contain the token;
  - integration:
    - two authors cannot have the same handle;
    - the same author cannot have the same `deckId` twice, while two authors can;
    - `regenerateToken` invalidates the old token;
    - a visitor reads neither another author's deck nor `tokenHash`;
    - a `versions` entry cannot be modified through the API.
- [ ] **Step 2:** run the tests → FAIL.
- [ ] **Step 3: implement.** Add the module to `src/modules/index.ts` and to `starter.json` (the site's local building block).
- [ ] **Step 4:** `pnpm test:unit` and `pnpm test --group=database`. Everything passes.
- [ ] **Step 5: commit**, with approval: `feat(decks): authors, decks, editions, versions and publish tokens`.

### Task 5: content-addressed storage and safe extraction

**Files:** `src/modules/decks/adapters/files/blob-store.ts`, `src/modules/decks/adapters/files/extract.ts`. Tests: `tests/decks.files.test.ts`.

**Interfaces:**
- `putBlob(dataDir: string, source: string): Promise<{ sha256: string; size: number }>`: atomic write into `blobs/<sha256[:2]>/<sha256>`, and nothing is rewritten if the file already exists.
- `blobPath(dataDir, sha256): string`.
- `extractEdition(archive: Readable, dir: string, limits: { maxBytes: number; maxFiles: number }): Promise<void>`: only accepts regular files and folders, under `dir`. Reading is streamed, and exceeding a limit stops everything.

- [ ] **Step 1: failing tests** (archives built in the test):
  - `rejects parent traversal`;
  - `rejects absolute paths`;
  - `rejects symlinks and hardlinks`;
  - `rejects too many files`;
  - `rejects a decompression bomb before writing it all`;
  - `extracts a valid edition`;
  - `putBlob is idempotent and content-addressed`.
- [ ] **Step 2:** FAIL.
- [ ] **Step 3: implement.** Use a streaming tar reader (the `tar-stream` package, exact version pinned), or a minimal home-made reader if adding a package is refused. No system `tar` command.
- [ ] **Step 4:** `pnpm test:unit`. Everything passes.
- [ ] **Step 5: commit**, with approval: `feat(decks): content-addressed storage and safe archive extraction`.

### Task 6: publish API

**Files:**
- `src/modules/decks/application/publish.ts`
- `src/modules/decks/adapters/http/publish-route.ts`
- `src/app/(frontend)/api/publish/[edition]/route.ts` (re-export)
- `src/modules/decks/adapters/python/checker.ts` (call to `python3 -m deckdock`)
- Tests: `tests/decks.http.ts` (HTTP stage of the production build)

**Interfaces:**
- `publishEdition({ token, edition, archive }): Promise<PublishResult>`. Order of checks:
  1. token (401);
  2. hidden deck (410);
  3. size (413);
  4. safe extraction (422);
  5. `check --non-strict --json` (422, detailed errors);
  6. `deck.id` and `deck.edition` equal to the token's deck and to the URL (409);
  7. `deck.version` different from `"dev"` (422);
  8. existing version: same hash of `deck.json` and of the media → 200 `already_published`, otherwise 409;
  9. `compat` against the edition's latest version: a `breaking` gives 409; an `appended_fields` gives a warning;
  10. files into storage, then `versions`, `editions` and `latestVersion` in a single transaction.
- Response: the JSON contract of Task 2, with the `pending_review` status if the deck is `pending`.
- The temporary folder is under `HUB_DATA_DIR/tmp` and always deleted, even on error.
- Rate limit per token (application). The `/api/publish/*` path is added to Traefik's `-auth` router (`docker-compose.prod.yml`).

- [ ] **Step 1: failing tests** (HTTP, production build, tokens and archives created by the test):
  - valid publish → 200 `pending_review`, then `published` after approval by an admin;
  - wrong token → 401; revoked token → 401;
  - booby-trapped archive → 422;
  - invalid `deck.json` → 422, detailed errors;
  - other `deck.id` → 409 (point to watch 3);
  - `"dev"` → 422;
  - same version and same content → 200 `already_published` (point 2); same version with other content → 409;
  - field removed from a note type → 409 (point 5); field added at the end → 200 with a warning;
  - hidden deck → 410;
  - body larger than `HUB_MAX_UPLOAD_BYTES` → 413.
- [ ] **Step 2:** FAIL.
- [ ] **Step 3: implement.**
- [ ] **Step 4:** `pnpm test --group=web`. Everything passes.
- [ ] **Step 5: commit**, with approval: `feat(decks): publish API`.

### Task 7: serving the add-on

**Files:** `src/modules/decks/adapters/http/serve-route.ts`, `src/app/(frontend)/d/[handle]/[deck]/[...path]/route.ts`. Tests: `tests/decks.http.ts`, `tests/decks.addon.test.py` (or a stage that runs pytest).

**Interfaces:**
- `GET /d/<handle>/<deck-id>/index.json`: `deckdock-index/1` built from the editions' `latestVersion`, sorted by edition.
- `GET /d/<handle>/<deck-id>/<edition>/deck.json` and `GET /d/<handle>/<deck-id>/<edition>/media/<file>` (file in percent-encoding).
- `ETag: "<sha256>"`, 304 response if `If-None-Match` matches.
- `Cache-Control: public, max-age=300` for `index.json` and `deck.json`, `public, max-age=31536000, immutable` for media.
- A `pending` deck is served, with `X-Robots-Tag: noindex`. A `hidden` deck answers 410. An unknown deck or file answers 404.
- On media, the CSP is `default-src 'none'; sandbox`, with `X-Content-Type-Options: nosniff` and `Content-Disposition: inline; filename*=UTF-8''…`, and the MIME type inferred from the extension, never `text/html` for an unlisted file.

- [ ] **Step 1: failing tests:**
  - index, deck and media served identically, byte for byte, to what was published;
  - ETag and 304;
  - `pending` → `noindex`; `hidden` → 410;
  - an `.svg` media file is served with the `sandbox` CSP (point to watch 4);
  - **real add-on test**: the code of `deckdock/addon/src/deckdock_addon/sources.py` (`parse_source`, `fetch_deck`, `fetch_media`), run by Python against the test server with the address `<base>/<edition>/`, fetches and validates the deck. The test reuses the library's bundled copy, without installing the add-on.
- [ ] **Step 2:** FAIL.
- [ ] **Step 3: implement.**
- [ ] **Step 4:** `pnpm test --group=web`. Everything passes.
- [ ] **Step 5: commit**, with approval: `feat(decks): serve published decks in the publishing layout`.

### Task 8: author space and admin

**Files:** `src/modules/decks/ui/` (author space pages), `src/app/(frontend)/[locale]/compte/decks/...` (re-exports), the admin components and the `status` and `hiddenReason` fields of the `decks` collection. Tests: `tests/decks.ui.test.tsx`, `tests/e2e/decks-author.spec.ts`.

**Interfaces:**
- `/{locale}/compte/decks` (sign-in required, otherwise redirect to the `accounts` module's sign-in):
  - choose one's handle if it does not exist yet;
  - list of one's decks with their status;
  - "New deck" (`deck.id`).
- `/{locale}/compte/decks/<deck-id>`:
  - status, editions, received versions (date, version, number of notes);
  - token: "Regenerate" (shows the new token only once, with a "Copy" button) and "Revoke";
  - the steps to follow for CI (`DECKDOCK_TOKEN` secret, `DECKDOCK_HUB_URL` variable = the hub's origin);
  - the test address `<base>/<edition>/`.
- Payload admin:
  - view of `pending` decks;
  - "Approve" (to `approved`) and "Hide" (to `hidden`, reason required) actions, reserved for verified admins.
- **Account deletion** (hook on the deletion of a `customer`): their decks go to `hidden` with the reason "account deleted", their tokens are revoked, and the `authors` entry remains, to reserve the handle.

- [ ] **Step 1: failing tests:**
  - in React Testing Library: handle form (invalid or taken errors); token shown only once then hidden;
  - in Playwright:
    - sign-in by magic link with the test mailbox;
    - choosing the handle, creating a deck, copying the token, publishing through the API;
    - the deck appears as pending;
    - approval in the admin;
    - the status changes to published;
    - axe on the pages;
  - in integration: deleting an account hides its decks and revokes its tokens.
- [ ] **Step 2:** FAIL.
- [ ] **Step 3: implement.**
- [ ] **Step 4:** the `static`, `database`, `web` and `browser` groups. Everything passes.
- [ ] **Step 5: commit**, with approval: `feat(decks): author space and admin review`.

### Task 9: catalog, deck page and isolated preview

**Files:**
- `src/modules/decks/ui/catalogue/`, `src/modules/decks/ui/deck-page/`
- `src/modules/decks/application/preview.ts` (template rendering)
- `src/app/(frontend)/[locale]/decks/page.tsx`, `src/app/(frontend)/[locale]/d/[handle]/[deck]/page.tsx`
- the route `src/app/(frontend)/preview/[handle]/[deck]/[edition]/[note]/[side]/route.ts`

Tests: `tests/decks.preview.test.ts`, `tests/e2e/decks-catalogue.spec.ts`.

**Interfaces:**
- **Catalog** `/{locale}/decks?q=&lang=&page=`:
  - `approved` decks only, 20 per page;
  - case- and accent-insensitive search on the name and description;
  - language filter on the editions' `language`.
- **Deck page** `/{locale}/d/<handle>/<deck-id>?edition=`:
  - default edition: the one matching the visitor's language, otherwise the first in alphabetical order;
  - shows handle, license, homepage, editions, number of notes, date of latest version, sanitized Markdown description, version history, and the address `<base>/<edition>/` with a "Copy" button;
  - `pending` → 404 for anyone other than the author; `hidden` → 410.
- **Preview.**
  - `renderCard(notetype: Notetype, note: Note, templateIndex: number, side: 'front' | 'back', media: (name: string) => string): string`. It handles `{{Field}}`, `{{cloze:Field}}` (`c1` deletion hidden on the front, revealed on the back), `{{FrontSide}}`, `{{#Field}}…{{/Field}}` and `{{^Field}}…{{/Field}}`, and strips other filters without error.
  - Media references are rewritten to the service URLs.
  - Notes shown: at most 5, one per note type first, then in file order.
  - The preview route's document contains the note type's CSS and the rendered HTML. It is served with the CSP `default-src 'none'; img-src <hub origin>; media-src <hub origin>; style-src 'unsafe-inline'; sandbox allow-scripts`, without `allow-same-origin`.
  - The deck page shows it in `<iframe sandbox="allow-scripts">`.

- [ ] **Step 1: failing tests:**
  - rendering: simple field; cloze front and back; `FrontSide`; empty and full conditional sections; unknown filter ignored; media rewritten;
  - HTTP: the preview route carries the `sandbox` CSP without `allow-same-origin` (point to watch 4);
  - Playwright:
    - search and language filter;
    - deck page in French and in English;
    - a pending deck is absent from the catalog;
    - a template `<script>` can read neither the site's `document.cookie` nor `parent.document`;
    - axe, and no overflow at 390 px.
- [ ] **Step 2:** FAIL.
- [ ] **Step 3: implement.**
- [ ] **Step 4:** the `static`, `web` and `browser` groups, then the full suite `pnpm test` (last code task). Everything passes.
- [ ] **Step 5: commit**, with approval: `feat(decks): catalogue, deck page and isolated card preview`.

### Task 10: documentation and deployment preparation

**Files:**
- The hub's `README.md` and `deploy/OPERATIONS.md`: moderation, hiding, `hub-files` volume, limits, differences from the starter
- `docs/` of the `deckdock` monorepo: author guide "Publish to the hub"

Outside this plan, without the owner's approval: the `infra-traefik/sites.json` entry (with the `hub-files` volume declared for backup), DNS, secrets and the first deployment. The "Add a site" procedure describes them.

- [ ] **Step 1:** write the documentation and check that each command cited exists.
- [ ] **Step 2:** `pnpm test --group=static` in the hub. Everything passes.
- [ ] **Step 3: commits**, with approval: `docs: operating the DeckDock hub` (hub) and `docs: publish to the DeckDock hub` (`deckdock`).
- [ ] **Step 4: stopping point.** Present to the owner what remains on their side: creating the repository if not done yet, domain and DNS, secrets with `scripts/github-secrets.sh`, entry in `infra-traefik`'s registry, GitHub Actions billing, first deployment.
