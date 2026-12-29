# Detailed implementation plan — Step 1: connect Anki to a DeckDock account

This document is **self-contained**: it is written for a coding agent (ChatGPT/Codex or other) that knows
neither the project nor the conversation that produced it. Read it in full before touching the code. The reference
spec is `deckdock/docs/superpowers/specs/2026-11-27-anki-connection-design.md` (in French); when in
doubt, the spec is authoritative, then this plan.

## 0. What we are building, in one sentence

In Anki, "Connect to DeckDock…" shows a code (e.g. `KQRD-7421`) and opens the browser on the
hub with that code already in the address; the user signs in to the site (magic link by email) and clicks
"Authorize this Anki"; the add-on, which polls the hub every 5 s, then receives a device token,
stores it in the Anki **profile** folder, brings Anki back to the foreground and shows "Connected". No
credential is ever typed into Anki. It is a "Device Authorization Grant" flow (RFC 8628) with a
pre-filled code. Nothing else uses the token yet (syncing followed decks is step 2,
document `02-follow-and-sync.md`).

## 1. The repositories and their state

Three sibling repositories in `~/Documents/projets-perso/`:

| Repository | Role | Working branch |
|---|---|---|
| `deckdock-hub` | Next.js 16 + Payload 3 (Postgres) site: catalog, accounts, publishing. **Tasks 1–3.** | `feat/anki-connect` (exists, branches off `main` 0acc3ba) |
| `deckdock` | Python library, format spec, GitHub Action, **Anki add-on** in `addon/`. **Tasks 4–5.** | `feat/anki-connect` (exists, contains the spec and the plan) |
| `site-starter` | Template the hub is a copy of. **Do not touch.** | — |

A `git stash` exists on `deckdock-hub` ("partial Task 1 by Claude (stopped)"): it is an abandoned start.
**Ignore it** (do not reapply it); start again from the clean branch.

Owner's rules (mandatory):
- Local commits on `feat/anki-connect` only. **Never push, merge, or tag** without his explicit agreement.
- End of each commit message: `Co-Authored-By: <your agent name>` if you add one; no secrets in commits.
- **Docker** is already running (local Postgres): never start/stop/restart it yourself.
- No `npm install`/`pip install` on the machine unless really needed; a new dependency is justified in the commit.
- The hub may be serving a dev server on port 3400: do not touch it (the tests use their own ports).
- Never write a token or a secret in a versioned file, a command output or a message.

## 2. Know the hub before coding

Read first: `deckdock-hub/README.md`, `AGENTS.md`, `ARCHITECTURE.md`, `TESTING.md`, `DESIGN_SYSTEM.md`.

Useful structure:
- `src/modules/decks/` — the business module ("decks"). Layers: `domain/` (pure, no I/O, no `new Date()`),
  `application/` (use cases, injected ports, **injected `now`** — `tests/architecture.test.ts` forbids `new Date()`
  and infrastructure imports here), `adapters/payload/` (Payload collections + stores), `adapters/http/`
  (route handlers), `ui/` (React pages), `composition.ts` (composition root: wires the ports),
  `server.ts` (the module's public functions, called by routes and pages), `module.ts` (**manifest**:
  collections, routes, files, migrations, tests; the architecture test and `tests/starter-coverage.test.ts`
  check that every new file is declared there), `messages.ts` / `catalogue-messages.ts` (fr/en texts).
- Model to imitate for tokens: `src/modules/decks/domain/token.ts` (publishing tokens `ddk_` +
  32 bytes base64url, `random` and `hash` **injected**, only the SHA-256 hash is stored, format checked
  by regex). Do the same for `dda_`.
- Model to imitate for a JSON route: `src/app/(frontend)/api/publish/[edition]/route.ts` (one line:
  `export { POST } from '@/modules/decks/adapters/http/publish-route'`) and
  `src/modules/decks/adapters/http/publish-route.ts`. Reusable in-memory rate limiter:
  `adapters/http/rate-limit.ts` (`windowRateLimiter({ limit, windowMs, clock })` → `null` if accepted, otherwise seconds).
- Visitor accounts: module `src/modules/accounts/` (Better Auth, magic link, `customers` collection).
  Extension point: `src/modules/accounts/extension.ts`. The decks module implements it in
  `src/modules/decks/adapters/payload/account-deletion.ts`: `beforeCustomerDelete`, `accountLinks(locale)`,
  `visitorName({ payload, customerId })` ("author pseudonym, otherwise email"). **Reuse these three points.**
- Server-side visitor session: `src/modules/decks/ui/session.ts` → `signedInCustomer(payload)` (reads the session
  without the admin cookies via `visitorHeaders`, `src/core/http/visitor-cookies.ts`). Use it for pages.
- Shell of the public pages: `src/site/PublicShell.tsx` (header, footer, FR · EN via `paths`). Module pages
  are wrapped in their route file (see `src/app/(frontend)/[locale]/compte/decks/page.tsx`
  and the `shellPage` helper). UI components: `src/core/ui/*` (shadcn), `src/modules/decks/ui/components/*`
  (`CopyField`, `StatusBadge`, `Section`…). Colors: **semantic tokens only** (`bg-card`,
  `text-muted-foreground`, …) — `tests/theme-contrast.test.ts` fails on any literal color.
- Sign-in form: `src/modules/accounts/ui/SignInForm.tsx` (line ~43:
  `body: JSON.stringify({ email: address, callbackURL: accountPath(locale) })` — the return is fixed to `/compte`).
- Migrations: `src/migrations/`; creation `pnpm db:migrate:create` (local dev database, port 5435, see README);
  applying `pnpm db:migrate`. Regenerated Payload types: `src/payload-types.ts` (via `pnpm payload generate:types`
  or whatever the README says) — this file is versioned and checked by a test.

Hub test commands:
- Unit: `HUB_PYTHON=/opt/homebrew/bin/python3.14 pnpm test:unit` (the system `python3` is too old).
- Groups: `pnpm test --group=static|database|web|browser`; everything: `pnpm test` (must end with
  "Tous les tests sont passés" ("All tests passed")). The Playwright e2e tests are in `tests/e2e/`, the HTTP tests in `tests/*.http.ts`,
  the DB integration in `tests/*.integration.ts`.
- If `tsc` complains about `.next/types/validator.ts` citing a deleted route: `rm -rf .next/types` (generated).
- In e2e: `await page.waitForLoadState('networkidle')` before interacting with a client component (otherwise the click
  goes off before hydration on a slow CI). The `accessibilityViolations(page)` helper (`tests/e2e/support.ts`)
  already waits for the theme and the transitions. Test mailbox: variable `ACCOUNTS_TEST_MAILBOX` (see
  `tests/e2e/accounts.spec.ts` to get the magic link).

## 3. Data contract (to be followed to the byte; the add-on depends on it)

### Fixed values
- Lifetime of a request: **600 s**. Polling interval: **5 s**. Single use.
- Short code (`user_code`): **8 characters** drawn from `ABCDEFGHJKLMNPQRSTUVWXYZ23456789` (no `0 O 1 I`),
  displayed `XXXX-XXXX`; tolerant input (case ignored, dashes and spaces ignored).
- Secret device code (`device_code`): 32 random bytes in base64url (43 characters); **only its SHA-256
  hash is stored**.
- Device token: `dda_` + 32 bytes base64url (43 chars), regex `^dda_[A-Za-z0-9_-]{43}$`; **only the SHA-256
  hash is stored**; linked to a `customers`; device name 1–80 characters; no expiration; `revokedAt`
  for revocation; `lastUsedAt` updated on each use (at most one write per minute, to avoid noise).
- A `dda_` token is accepted **only** by `/api/anki/me` and `/api/anki/revoke` (and, in step 2, by the sync
  routes). A `ddk_` (publishing) token is refused by these routes, and a `dda_` is refused by publishing.

### Endpoints (JSON, `Cache-Control: no-store`, never any `Set-Cookie`, no cookie read, body ≤ 4 KiB)
1. `POST /api/anki/device` — body `{"device_name": "Anki sur MacBook-Pro (profil Marie)"}`.
   - `200` → `{"device_code": "...43 chars...", "user_code": "KQRD-7421", "verification_uri": "https://<site>/fr/anki/autoriser", "verification_uri_complete": "https://<site>/fr/anki/autoriser?code=KQRD-7421", "expires_in": 600, "interval": 5}`.
     Language of the address: `en` if `Accept-Language` starts with `en`, otherwise `fr`. `<site>` = public URL of the hub
     (`payload.config.serverURL`).
   - `400 {"error":"invalid_request"}` if `device_name` is missing, empty after cleaning (spaces collapsed, control
     characters removed) or > 80 characters; `429 {"error":"slow_down"}` + `Retry-After` if more than **10 requests / 10 min / IP**.
2. `POST /api/anki/token` — body `{"device_code": "..."}`.
   - Pending → `400 {"error":"authorization_pending"}`; polled faster than every 5 s → `400 {"error":"slow_down"}`;
     denied → `400 {"error":"access_denied"}`; expired, unknown or already exchanged → `400 {"error":"expired_token"}`.
   - Authorized (only once) → `200 {"access_token":"dda_...","token_type":"Bearer","name":"demo"}` (`name` = `visitorName`),
     then the request is **consumed** (the next call → `expired_token`). The token is created at that moment, with the
     `device_name` of the request.
3. `GET /api/anki/me` — header `Authorization: Bearer dda_...` → `200 {"name":"demo"}`; otherwise `401 {"error":"invalid_token"}`
   (token missing, malformed, unknown or revoked; same response in all cases).
4. `POST /api/anki/revoke` — same header → `204`; `401` if unknown. Idempotent for an already revoked token? → `401` (unknown/revoked indistinguishable).

Rate limits: `/token` **60 calls / 10 min / device_code** (beyond that `429`), `/me` and `/revoke` **60 / min / token**.
All in memory (like publishing).

## 4. Tasks — Hub (`deckdock-hub`, branch `feat/anki-connect`)

### Task 1 — Domain, collections, migration, use cases

**Files to create**
- `src/modules/decks/domain/device.ts` (pure):
  ```ts
  export const DEVICE_AUTH_TTL_SECONDS = 600
  export const DEVICE_AUTH_INTERVAL_SECONDS = 5
  export const USER_CODE_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
  export function newUserCode(random: (bytes: number) => Uint8Array): string          // 8 chars from the alphabet, unbiased (rejects bytes ≥ 256 - 256 % 32)
  export function formatUserCode(code: string): string                              // 'KQRDT421' → 'KQRD-T421'
  export function parseUserCode(input: string): string | null                       // normalizes; null if ≠ 8 valid chars
  export const DEVICE_TOKEN_PREFIX = 'dda_'
  export function newDeviceToken(random, hash): { token: string; hash: string }     // like newToken in token.ts
  export function isDeviceToken(value: string): boolean
  export function newDeviceCode(random, hash): { code: string; hash: string }
  export function cleanDeviceName(input: unknown): string | null                     // 1–80 chars, control chars removed, spaces collapsed
  ```
- `src/modules/decks/application/devices.ts` — use cases with injected ports:
  ```ts
  export interface DeviceAuthorizationRecord { id; deviceCodeHash; userCode; deviceName; createdAt; expiresAt;
    status: 'pending' | 'approved' | 'denied' | 'consumed'; customerId: number | null; lastPolledAt: Date | null }
  export interface DeviceTokenRecord { id; tokenHash; customerId; name; createdAt; lastUsedAt: Date | null; revokedAt: Date | null }
  export interface DevicesStore { /* createAuthorization, findAuthorizationByDeviceCodeHash, findAuthorizationByUserCode,
    updateAuthorization (conditional on the status to avoid two concurrent exchanges), createToken,
    findTokenByHash, touchToken, revokeToken, listTokens(customerId), revokeAllTokens(customerId) */ }
  export function deviceUseCases(deps: { store: DevicesStore; now: () => Date; random; hash; displayName: (customerId) => Promise<string> }): {
    startDeviceAuthorization(input: { deviceName: string }): Promise<{ deviceCode: string; userCode: string; expiresIn: 600; interval: 5 }>
    findPendingByUserCode(userCode: string): Promise<{ userCode: string; deviceName: string; expiresAt: Date } | null>
    approveDevice(input: { userCode: string; customerId: number }): Promise<'approved' | 'unknown' | 'expired' | 'used'>
    denyDevice(input: { userCode: string; customerId: number }): Promise<'denied' | 'unknown' | 'expired' | 'used'>
    pollDeviceToken(input: { deviceCode: string }): Promise<{ status: 'pending' | 'slow_down' | 'denied' | 'expired' } | { status: 'token'; token: string; name: string }>
    deviceIdentity(token: string): Promise<{ customerId: number; deviceId: number | string; name: string } | null>
    revokeDeviceToken(token: string): Promise<boolean>
    listDevices(customerId: number): Promise<Array<{ id; name; createdAt: Date; lastUsedAt: Date | null }>>   // not revoked, most recent first
    revokeDevice(customerId: number, deviceId): Promise<boolean>                    // refuses another account's device
    revokeAllDevices(customerId: number): Promise<void>
  }
  ```
  Rules: `pollDeviceToken` → `slow_down` if `now - lastPolledAt < 5 s` (and updates `lastPolledAt` in all
  cases); `expired` if `now > expiresAt` or status `consumed` or unknown code; `token` creates the token then moves the request
  to `consumed` **through a conditional update** (`where status = 'approved'`): if the update touches nothing
  (concurrent exchange), answer `expired` and do not return the created token (revoke it).
- `src/modules/decks/adapters/payload/DeviceAuthorizations.ts` and `DeviceTokens.ts` — Payload collections:
  slugs `device-authorizations`, `device-tokens`; fields above (relation `customer` to `customers`, like
  `Authors.customer`); unique indexes on `deviceCodeHash`, `userCode` (among non-expired requests: a simple unique
  index is enough if expired requests are purged — add a purge of requests older than 24 h on
  each creation), `tokenHash`; **access**: admin read only, no create/update/delete through
  the public REST/GraphQL API (copy the `access` functions from `Decks`/`Versions`).
- The Payload store (`adapters/payload/devices-store.ts`) that implements `DevicesStore` (queries via
  `payload.find/create/update` or Drizzle like `catalogue-store.ts` for the conditional update).
- The migration (`pnpm db:migrate:create` then check the SQL); regenerate `src/payload-types.ts`.

**Files to modify**: `composition.ts` (wire the use cases), `server.ts` (export thin functions:
`startDeviceAuthorization(payload, …)`, etc.), `module.ts` (collections, files, migration, tests), `starter.json`
if the coverage test requires it, `adapters/payload/account-deletion.ts` (in `beforeCustomerDelete`: call
`revokeAllDevices(customerId)` — or delete the tokens, your choice, but **before** the customer is deleted).

**Tests (write first, watch them fail)** — `tests/decks.devices.test.ts` (in-memory store):
- `parseUserCode('kqrd t421') === parseUserCode('KQRD-T421')`, `parseUserCode('KQRD-T42') === null`, `parseUserCode('0OIL-…') === null`.
- `newUserCode` produces only the alphabet, length 8 (1,000 draws).
- `newDeviceToken`: prefix `dda_`, `isDeviceToken` true; the store only receives the hash.
- Flow: start → poll `pending` → approve → poll `token` (+ `name`) → poll `expired`.
- Poll at a 2 s interval → `slow_down`. Poll after 601 s → `expired`. `approveDevice` after 601 s → `expired`.
- `denyDevice` then poll → `denied`. Approve twice → `used`.
- Two concurrent `pollDeviceToken` on an approved request: only one returns a token.
- `deviceIdentity` of a revoked token → `null`; `revokeAllDevices` empties the list; `revokeDevice` of another account → `false`.
- A `ddk_…` token valid as a publishing token → `deviceIdentity` `null`.
And an integration test (`tests/decks.integration.ts` or a new `tests/decks.devices.integration.ts`) that exercises the real Payload
store: creation, exchange, revocation, deleting the customer → no more token.

**Commands**: `pnpm test:unit` (red then green), `pnpm test --group=database`, then `pnpm test`.
**Commit**: `feat(devices): device authorization and device tokens`.

### Task 2 — The four JSON endpoints

**Files**: `src/app/(frontend)/api/anki/device/route.ts`, `…/token/route.ts`, `…/me/route.ts`, `…/revoke/route.ts`
(each a one-line re-export, like `publish`); `src/modules/decks/adapters/http/device-routes.ts` (`POST`/`GET`
handlers, JSON reading capped at 4 KiB, Bearer extraction, rate limits, responses from §3); declare the routes and
files in `module.ts`. Check that the **proxy** (`src/proxy.ts`) lets `/api/anki/*` through with no language prefix or
redirection (like `/api/publish`) and that the **CSP** does not get in their way (JSON responses).

**Tests** — `tests/decks.devices.http.ts` (model: `tests/decks.catalogue.http.ts`):
- `POST /api/anki/device`: 200 and exact shape; `verification_uri_complete` in `/en/` with `Accept-Language: en-GB`;
  `device_name` missing / `""` / 81 characters → 400; the 11th request in 10 min → 429 with `Retry-After`.
- `POST /api/anki/token`: `authorization_pending`; `slow_down` if called again < 5 s; after approval (call the use
  case directly in the test) → 200 with `access_token` `dda_…`; called again → `expired_token`; unknown code → `expired_token`.
- `GET /api/anki/me`: 200 `{name}` with the token; 401 without header, with `Bearer ddk_…`, with a revoked token; a
  **valid visitor session cookie without a token** → 401.
- `POST /api/anki/revoke` → 204 then `me` → 401.
- No response has `Set-Cookie`; all have `Cache-Control: no-store`.
**Commit**: `feat(devices): JSON endpoints for the Anki add-on`.

### Task 3 — Authorization page, connected devices, return after the magic link

**Pages**
- Route `src/app/(frontend)/[locale]/anki/autoriser/page.tsx` (same path in both languages, like `/decks`),
  wrapped in `PublicShell` (`fr`/`en` paths to the same page **with** the `?code=`), `robots: noindex`.
  View `src/modules/decks/ui/AuthorizeDeviceView.tsx` (pure, testable) + page `AuthorizeDevicePage.tsx` + server actions
  `approveDeviceAction(code)` / `denyDeviceAction(code)` in `ui/actions.ts` (respect maintenance like the other
  actions; check the session with `signedInCustomer`).
  States of the view:
  1. no `code` or malformed code → field "Code shown in Anki" + "Continue" button (GET to the same page);
  2. not signed in → text "Sign in to authorize this Anki" + button to
     `/{locale}/compte/connexion?retour=/{locale}/anki/autoriser?code=XXXX-XXXX`;
  3. signed in, pending code → title "Authorize this Anki?", **large code** (`font-mono text-3xl tracking-widest`),
     "Check that it is the same code as in Anki.", device name, buttons "Authorize" (primary) and "Deny";
  4. unknown / expired / already used code → "This code is no longer valid. Start the connection again from Anki.";
  5. after "Authorize" → "All set! You can go back to Anki."; after "Deny" → "Request denied.".
  fr/en texts in `messages.ts` (dedicated section).
- Route `src/app/(frontend)/[locale]/compte/appareils/page.tsx` + `ui/DevicesPage.tsx`: list (name, "connected on",
  relative "last used" via `ui/format.ts`), a "Disconnect" button per row (server action
  `revokeDeviceAction(id)`), empty state "No Anki connected. In Anki: Tools › DeckDock › Connect.". In
  `AuthorShell` (sidebar of the author area), add "Devices"; in `accountLinks` (account-deletion.ts),
  add "Connected devices".

**Return after the magic link**
- `SignInPage`/`SignInForm` accept `?retour=` and send it as `callbackURL` **after validation**:
  `isSafeReturn(path, locale): boolean` (new, `src/modules/accounts/ui/return-path.ts`) — true only if `path`
  starts with `/{locale}/`, contains neither `//`, nor `\`, nor a scheme (`:` before the first `/`), ≤ 300 characters; otherwise
  default return `/compte`. The magic link opened in **another browser** still lands on the authorization
  page with the code (the code is in the return address).
- Caution: this is a file of the `accounts` module (copy of the starter). Note it in the "modified starter files" list
  in the hub's README.

**Tests**
- Unit (`tests/decks.devices.ui.test.tsx`, Testing Library): the 5 states of the view; the code shown as is; the links.
- `tests/return-path.test.ts`: accepts `/fr/anki/autoriser?code=KQRD-T421`; refuses `https://evil.test`, `//evil.test`,
  `/\evil`, `javascript:alert(1)`, `/en/...` when the language is `fr` (or accepts it if you judge that the language may differ:
  document it), > 300 characters.
- e2e `tests/e2e/anki-connect.spec.ts` (in the browser group):
  1. `request.post('/api/anki/device', {data:{device_name:'Anki test (profil A)'}})` → `user_code`, `verification_uri_complete`;
  2. open the address signed out → sign-in button; sign in via the test mailbox; we come back to the page with the code;
  3. `waitForLoadState('networkidle')`, click "Authorize" → success message;
  4. `request.post('/api/anki/token', …)` → 200 `access_token`; `GET /api/anki/me` → 200;
  5. `/fr/compte/appareils` lists "Anki test (profil A)"; "Disconnect"; `me` → 401;
  6. axe light + dark and 390 px without overflow on both pages;
  7. a second, denied request → `access_denied`.
**Commands**: `pnpm test:unit`, `pnpm test --group=browser`, then `pnpm test`.
**Commit**: `feat(devices): authorize page and connected devices`.

## 5. Tasks — Add-on (`deckdock/addon`, branch `feat/anki-connect`)

Read first: `deckdock/addon/` — `src/deckdock_addon/ui.py` (menu `_add_menu` l.~416: a "DeckDock" action that opens
`ManagerDialog`; hooks `profile_did_open`, `profile_will_close` l.~411–413; `_profile_dir()` l.~324 =
`Path(mw.pm.profileFolder())`), `sources.py` (strict https transport, `_NoRedirect`, `_require_https`, `urllib_transport`),
`store.py` (the catalog of subscriptions is in **the collection configuration** `col.set_config('deckdock', …)` which
is **synced by AnkiWeb**; the local state is in `<profil>/deckdock/state.json`), `strings.py` (fr/en texts),
`config.json`. Tests: `addon/tests/` (pytest, without Anki; `test_ui_logic.py` tests the pure logic of `ui.py`).
Commands: `cd addon && uv run ruff check . && uv run ruff format --check . && uv run pytest -q` (and `basedpyright` if
configured). Python: minimum version of the add-on (see `pyproject.toml`); **standard library only**.

### Task 4 — Hub client and per-profile token

**Files**
- `src/deckdock_addon/account.py` (pure, injected transport):
  ```python
  @dataclass(frozen=True)
  class DeviceStart: device_code: str; user_code: str; url: str; expires_in: int; interval: int
  @dataclass(frozen=True)
  class PollResult: status: Literal["pending","slow_down","denied","expired","token"]; token: str | None = None; name: str | None = None
  class AccountError(Exception): code: str   # "network", "bad_response", "insecure_url", "redirect", "rate_limited"
  def check_hub_url(url: str) -> str | None             # message if not https (except http://localhost|127.0.0.1|[::1])
  def device_name(hostname: str, profile: str, lang: str) -> str   # fr « Anki sur {h} (profil {p}) », en « Anki on {h} ({p} profile) », ≤ 80 chars
  def start_authorization(hub_url: str, name: str, transport: Transport) -> DeviceStart      # POST /api/anki/device
  def poll_once(hub_url: str, device_code: str, transport: Transport) -> PollResult          # POST /api/anki/token
  def whoami(hub_url: str, token: str, transport: Transport) -> str | None                   # GET /api/anki/me; 401 → None
  def revoke(hub_url: str, token: str, transport: Transport) -> None                         # POST /api/anki/revoke; errors ignored by the caller
  ```
  `Transport` = callable `(method, url, headers, body_bytes|None) -> (status, headers, body_bytes)`, **without following
  redirects**: any 3xx response → `AccountError("redirect")`; body read capped (e.g. 64 KiB); 15 s timeout.
  Mapping of the §3 errors: `authorization_pending`→`pending`, `slow_down`→`slow_down`, `access_denied`→`denied`,
  `expired_token`→`expired`; 429 → `slow_down`. The token **never** appears in an exception message or a `repr`.
- `src/deckdock_addon/sources.py`: add a generic transport that can do POST + JSON and accepts no
  redirect (reuse `_NoRedirect` and `_require_https`; add the localhost exception **only** for this account
  client, not for the existing subscriptions).
- `src/deckdock_addon/token_store.py`:
  ```python
  @dataclass(frozen=True)
  class StoredToken: token: str; hub_url: str; name: str
  class TokenStore:
      def __init__(self, folder: Path) -> None          # folder = <profile>/deckdock/
      def load(self, hub_url: str) -> StoredToken | None   # None if missing, unreadable, or different hub_url
      def save(self, value: StoredToken) -> None        # account.json, atomic write (tmp + replace), chmod 600
      def clear(self) -> None
  ```
- `config.json`: add `"hub_url": ""` (and document it in the add-on's `config.md` if it exists).

**Tests** (`tests/test_account.py`, `tests/test_token_store.py`): each error status → the right `PollResult`; 200 → `token`
and `name`; 302 → `AccountError("redirect")` without returning the body; `http://example.com` refused, `http://localhost:3400`
accepted, `https://x` accepted; `whoami` 401 → `None`; no exception contains the token (search for the substring);
`device_name` truncated to 80; `TokenStore` round trip, `clear`, corrupted JSON → `None`, other `hub_url` → `None`, permissions 600.
**Commit** (`deckdock` repository): `feat(addon): DeckDock account client and per-profile token`.

### Task 5 — The connection in the manager window

**Behavior**
- Tools › DeckDock **remains** the action that opens `ManagerDialog`.
- At the top of `ManagerDialog`, an account banner, **only if `hub_url` is not empty**:
  - not connected: "Not connected to DeckDock" + "Connect…" button;
  - connected: "Connected: {name}" + "Disconnect" button.
- "Connect…": `start_authorization` in the background (`mw.taskman.run_in_background`), then `ConnectDialog`:
  large `XXXX-XXXX` code, text "Your browser has opened. Authorize this Anki, checking that the code is the same.",
  buttons "Reopen the browser" and "Cancel"; open `url` with `QDesktopServices.openUrl(QUrl(url))`.
- Polling: `QTimer` every `interval` s (+5 s on each `slow_down`); each `poll_once` in the background;
  `pending` → continue; `token` → `TokenStore(<folder of the profile that started>).save(...)`, close the dialog,
  `mw.raise_()` + `mw.activateWindow()`, message "Connected to DeckDock as {name}", refresh the banner;
  `denied` → "Connection denied."; `expired` (or `expires_in` delay exceeded) → "The code has expired. Start again.";
  network error → retry on the next tick, then a message after 3 consecutive failures.
- **Cancel**, closing the dialog, or `profile_will_close` → immediate stop of the timer; a result that arrives after
  the stop is **ignored** (nothing saved); if the current profile is no longer the one that started, save nothing.
- On `profile_did_open`: if a token exists for this `hub_url`, `whoami` in the background; `None` (401) → `clear()` with no
  message; network error → keep the token, show the connected state with the stored name.
- "Disconnect": `revoke` in the background (errors ignored), then `clear()` and banner "Not connected".
- Device name: `device_name(socket.gethostname().split('.')[0], mw.pm.name, lang)`.

**Files**: `ui.py` (banner in `ManagerDialog`, `ConnectDialog`, hooks), `strings.py` (all the fr/en strings
above), and a small pure state machine in `account.py` or `ui.py` (`ConnectFlow`: `next_interval(prev, result)`,
`should_save(started_profile, current_profile, cancelled)`), tested without Qt.

**Tests** (`tests/test_ui_logic.py`, `tests/test_strings.py`): banner hidden if `hub_url` is empty; texts according to the state;
`slow_down` increases the interval by 5 s; `should_save` false if cancelled or if the profile changed; `whoami` None ⇒ decision
"clear with no message"; every new key exists in fr and in en.

**Manual check** (to be described in the report, not automatable here): Anki with `hub_url = http://localhost:3400`
and the dev hub running (`pnpm dev` in `deckdock-hub`): full connection, two independent profiles, disconnection, token
revoked from `/fr/compte/appareils` → on reloading the profile, "Not connected" state.
**Commit** (`deckdock` repository): `feat(addon): connect Anki to a DeckDock account`.

## 6. Known pitfalls (read before starting)

- **Never** store the token in `col.set_config`: it would go to AnkiWeb and to the other devices.
- `new Date()` forbidden in `application/` (inject `now`). Every new file must be declared in `module.ts`.
- Literal colors forbidden in the public UI (`tests/theme-contrast.test.ts`).
- The sign-in form is a file of the `accounts` module (copy of the starter): note it in the README.
- E2E: `waitForLoadState('networkidle')` before clicks on client components; do not run two suites at the same time
  on the same database.
- Stale `.next/types` → delete it. `src/payload-types.ts` must be regenerated after the collections.
- The add-on never follows a redirect on account calls; it refuses remote http.

## 7. Definition of "done"

- Hub: `pnpm test` green; migration included; README updated (new routes, pages, modified starter files).
- Add-on: `uv run pytest -q` green, clean lint; manual check described.
- Five local commits (one per task), nothing pushed. A short final report listing what was done, the decisions made
  outside this plan (with their reason) and what remains.
