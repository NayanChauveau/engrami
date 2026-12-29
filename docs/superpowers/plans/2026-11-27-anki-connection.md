# Connecting the Anki add-on to the DeckDock account Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Connect an Anki profile to a DeckDock account through device authorization with a prefilled code, without any credential typed into Anki.

**Architecture:** The hub gains device authorization requests and device tokens (Payload collections + migration), four JSON endpoints for the add-on, an « Autoriser cet Anki ? » ("Authorize this Anki?") page and an « Appareils connectés » ("Connected devices") page. The add-on gains an https client (POST, no redirect), per-profile token storage outside the collection, and the connection state at the top of the manager window.

**Tech Stack:** Hub: Next 16, Payload 3, Better Auth (magic link), node:test, Playwright. Add-on: Python standard library + `aqt` (Qt), pytest.

**Spec:** `docs/superpowers/specs/2026-11-27-anki-connection-design.md`

## Global Constraints

- Approach: device authorization inspired by RFC 8628; polling responses `authorization_pending`, `slow_down`, `access_denied`, `expired_token`, then the token **only once**.
- Device request: valid for **600 s**, interval **5 s**, single use; short code of **8 characters** in an alphabet without `0 O 1 I`, displayed as `XXXX-XXXX`; random, unguessable secret device code.
- Device token: prefix **`dda_`**, 32 random bytes, stored **SHA-256 hashed**, tied to a `customers` entry and a device name; no expiry; revocable; last use recorded; accepted **only** by "who am I" and "revoke" (never by publishing or the admin).
- Add-on endpoints: `Authorization: Bearer <token>`, no cookie; the add-on follows **no** redirect; https required except `http://localhost` / `127.0.0.1` / `::1`.
- Token on the add-on side: **per Anki profile**, in the profile's local folder (`mw.pm.profileFolder()`), **never** in the collection (`col.set_config` is synced by AnkiWeb); never displayed or logged.
- Device name sent: host name + profile name, e.g. « Anki sur MacBook-Pro (profil Marie) » ("Anki on MacBook-Pro (Marie profile)").
- Add-on: the connection state lives at the top of `ManagerDialog`; Tools › DeckDock keeps its behavior; `hub_url` added to `config.json`, empty by default; empty ⇒ no connection entry.
- Return after the magic link: validated return parameter (relative path of the same site only).
- Bilingual fr/en (hub and add-on); hub pages in the redesign's style (PublicShell, tokens, light/dark, axe AA, 390 px).
- Hub: respect `tests/architecture.test.ts`; one Payload migration for the new collections; branch `feat/anki-connect` from an up-to-date `main` in `deckdock-hub` and in `deckdock`. Local commits after the owner's approval; no push without separate approval. Docker: never start/stop it yourself.

## Review Focus

1. The magic link opens in another browser (or on the phone): the authorization page works there with the code in the address; Anki still connects by polling.
2. Two Anki profiles on the same machine: each has its own connection; signing out in one does not affect the other; both appear separately in "Connected devices".
3. The hub answers with a redirect, or `hub_url` is a remote `http://`: the add-on refuses, never sends the secret code or the token elsewhere.
4. The user closes the connection window or switches profile while waiting: polling stops, no token is stored in the wrong profile.
5. Token revoked from the site while Anki is open: the next time the profile opens (or at the next "who am I"), the add-on goes back to "not connected" without a loud error message.

---

### Task 1: Hub — domain, data and use cases for device authorization

**Files:**
- Create: `src/modules/decks/domain/device.ts` (device codes and token, pure), `src/modules/decks/application/devices.ts` (use cases), `src/modules/decks/adapters/payload/{DeviceAuthorizations,DeviceTokens}.ts`, the corresponding Payload store, the migration in `src/migrations/`
- Modify: `src/modules/decks/module.ts` (collections, files, migration), `starter.json` if the manifest requires it
- Test: `tests/decks.devices.test.ts`

**Interfaces (Produces):**
- `newUserCode(random): string` (8 characters from `ABCDEFGHJKLMNPQRSTUVWXYZ23456789`), `formatUserCode(code): string` (`XXXX-XXXX`), `parseUserCode(input: string): string | null` (case-insensitive, dashes/spaces ignored)
- `newDeviceToken(random, hash): { token: string; hash: string }` (`dda_` + 32 bytes base64url), `isDeviceToken(value): boolean`
- `DEVICE_AUTH_TTL_SECONDS = 600`, `DEVICE_AUTH_INTERVAL_SECONDS = 5`
- Use cases (store injected, `now` injected):
  - `startDeviceAuthorization({ deviceName }) → { deviceCode, userCode, expiresIn: 600, interval: 5 }`
  - `findPendingByUserCode(userCode) → { deviceName, expiresAt } | null`
  - `approveDevice({ userCode, customerId }) → 'approved' | 'unknown' | 'expired' | 'used'`; `denyDevice({ userCode, customerId })`
  - `pollDeviceToken({ deviceCode }) → { status: 'pending' | 'slow_down' | 'denied' | 'expired' } | { status: 'token'; token: string; name: string }` (token returned once, the request is then consumed; `slow_down` if polled faster than the interval)
  - `deviceIdentity(token) → { customerId, name, deviceId } | null` (updates the last use); `revokeDeviceToken(token)`; `listDevices(customerId)`; `revokeDevice(customerId, deviceId)`; `revokeAllDevices(customerId)`

- [ ] **Step 1: Write the failing tests** (`tests/decks.devices.test.ts`, in-memory store like the module's other tests)

```ts
void test('user codes: 8 chars, no ambiguous letters, formatted and parsed back', ...)       // parseUserCode('kqrd 7421') === parseUserCode('KQRD-7421')
void test('device token: dda_ prefix, only the hash is stored', ...)
void test('flow: pending until approved, then the token once, then expired', ...)            // second poll after token → 'expired'
void test('polling faster than 5 s answers slow_down', ...)
void test('a denied request answers denied; an unknown or old code cannot be approved', ...) // > 600 s → 'expired'
void test('a used code cannot be approved twice', ...)
void test('identity and revoke: a revoked token has no identity; revokeAll clears a customer', ...)
void test('a publish token (ddk_) is never accepted as a device token', ...)
```

- [ ] **Step 2: Run** `HUB_PYTHON=/opt/homebrew/bin/python3.14 pnpm test:unit` — Expected: FAIL (modules missing).
- [ ] **Step 3: Implement** domain, use cases, collections (admin read access only, no public write), store and migration (`pnpm db:migrate:create`).
- [ ] **Step 4: Run** `pnpm test:unit` then `pnpm test --group=database` — Expected: PASS; migration applied on an empty database with no pending migration.
- [ ] **Step 5: Commit** `feat(devices): device authorization and device tokens`

### Task 2: Hub — JSON endpoints for the add-on

**Files:**
- Create: routes `src/app/api/anki/{device,token,me,revoke}/route.ts` (re-exports), `src/modules/decks/adapters/http/device-routes.ts`
- Test: `tests/decks.devices.http.ts`

**Interfaces:**
- Consumes: the use cases of Task 1.
- Produces:
  - `POST /api/anki/device` body `{ "device_name": string }` (1–80 characters, sanitized) → `200 { device_code, user_code: "XXXX-XXXX", verification_uri_complete: "<site>/fr/anki/autoriser?code=XXXX-XXXX", expires_in: 600, interval: 5 }`; the address's language follows `Accept-Language` (fr by default)
  - `POST /api/anki/token` body `{ "device_code": string }` → `400 { error: "authorization_pending" | "slow_down" | "access_denied" | "expired_token" }` or `200 { access_token, token_type: "Bearer", name }`
  - `GET /api/anki/me` with `Authorization: Bearer dda_…` → `200 { name }` or `401`
  - `POST /api/anki/revoke` with the token → `204` (idempotent; `401` if the token is unknown)
  - In-memory rate limits (like publishing): request creation per IP, polling per secret code; `Cache-Control: no-store` responses; no cookie ever read or set; JSON body ≤ 4 KiB.

- [ ] **Step 1: Write the failing tests** (HTTP, like `tests/decks.catalogue.http.ts`): full flow with approval simulated by the use case; `slow_down`; `expired_token` after consumption; `me` and `revoke`; a `ddk_` token refused by `me`; a visitor session cookie without a token gives nothing on `me`; empty or too-long `device_name` → `400`; rate exceeded → `429`; no response contains `Set-Cookie`.
- [ ] **Step 2: Run** `pnpm test --group=web` — Expected: FAIL.
- [ ] **Step 3: Implement**.
- [ ] **Step 4: Run** `pnpm test --group=web` and `pnpm test:unit` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(devices): JSON endpoints for the Anki add-on`

### Task 3: Hub — authorization page, connected devices, return after magic link

**Files:**
- Create: `src/app/(frontend)/[locale]/anki/autoriser/page.tsx` (route; a single slug for both languages, like `/decks`), `src/modules/decks/ui/AuthorizeDevicePage.tsx` (+ testable pure view, server actions « Autoriser » ("Authorize") / « Refuser » ("Deny")), `src/app/(frontend)/[locale]/compte/appareils/page.tsx`, `src/modules/decks/ui/DevicesPage.tsx`
- Modify: `src/modules/accounts/ui/SignInForm.tsx` / `SignInPage.tsx` (validated `?retour=` return parameter: path starting with `/{locale}/`, no `//`, no scheme), the decks accounts extension (`accountLinks`: "Connected devices"; `beforeCustomerDelete`: `revokeAllDevices`), fr/en messages
- Test: `tests/decks.devices.ui.test.tsx`, `tests/e2e/anki-connect.spec.ts`

- [ ] **Step 1: Write the failing tests**
  - view: signed in → code shown large `KQRD-7421`, device name, « Autoriser » / « Refuser » ("Authorize" / "Deny") buttons; signed out → sign-in link with `retour` back to the page and its code; unknown/expired/used code → message and the instruction « relancez depuis Anki » ("start again from Anki"); after authorization → « C'est bon ! Vous pouvez retourner dans Anki. » ("All set! You can go back to Anki."); a field to type the code by hand when the address does not contain one
  - validated return: `/fr/anki/autoriser?code=X` accepted; `https://evil.test`, `//evil.test`, `javascript:` refused (return to `/compte`)
  - e2e: `POST /api/anki/device`; open `verification_uri_complete` signed out; sign in (test email inbox); come back to the page with the code; « Autoriser »; `POST /api/anki/token` returns the token; `GET /api/anki/me` → 200; the "Connected devices" page lists the device; « Déconnecter » ("Disconnect"); `me` → 401; axe light+dark and 390 px on both pages; « Refuser » leads to `access_denied`
- [ ] **Step 2: Run** `pnpm test:unit` and `pnpm test --group=browser` — Expected: FAIL.
- [ ] **Step 3: Implement** (PublicShell, the redesign's components; the page is never indexed).
- [ ] **Step 4: Run** the full `pnpm test` — Expected: « Tous les tests sont passés » ("All tests passed").
- [ ] **Step 5: Commit** `feat(devices): authorize page and connected devices`

### Task 4: Add-on — https client and per-profile token storage

**Files:**
- Create: `addon/src/deckdock_addon/account.py` (hub client + polling logic, pure, transport injected), `addon/src/deckdock_addon/token_store.py` (reading/writing/deleting the token in a given folder)
- Modify: `addon/src/deckdock_addon/sources.py` (transport: POST, "no redirect" option, `localhost` exception), `addon/src/deckdock_addon/config.json` (`"hub_url": ""`)
- Test: `addon/tests/test_account.py`, `addon/tests/test_token_store.py`

**Interfaces (Produces):**
- `start_authorization(hub_url, device_name, transport) -> DeviceStart(device_code, user_code, url, expires_in, interval)`
- `poll_once(hub_url, device_code, transport) -> PollResult` where `PollResult.status in {"pending","slow_down","denied","expired","token"}` and `PollResult.token`/`name` if `token`
- `whoami(hub_url, token, transport) -> str | None` (None if 401); `revoke(hub_url, token, transport) -> None`
- `device_name(hostname: str, profile: str) -> str` (fr: « Anki sur {hôte} (profil {profil}) » ("Anki on {host} ({profile} profile)"), ≤ 80 characters)
- `check_hub_url(url) -> str | None` (message if not https outside localhost)
- `TokenStore(folder: Path)`: `load() -> StoredToken | None` (`token`, `hub_url`, `name`), `save(StoredToken)`, `clear()`; file `deckdock-account.json` in the profile folder, permissions 600, atomic write; a token saved for another `hub_url` is ignored.

- [ ] **Step 1: Write the failing tests** (fake transport): responses `authorization_pending` / `slow_down` / `access_denied` / `expired_token` / token; a redirect (3xx) is an error and the body is never resent elsewhere; `http://example.com` refused, `http://localhost:3400` accepted; `whoami` 401 → None; the token appears in no exception message; `TokenStore`: round trip, `clear`, unreadable file → None, different `hub_url` → None, permissions 600.
- [ ] **Step 2: Run** `cd addon && uv run pytest -q tests/test_account.py tests/test_token_store.py` — Expected: FAIL.
- [ ] **Step 3: Implement**.
- [ ] **Step 4: Run** `cd addon && uv run ruff check . && uv run pytest -q` — Expected: PASS (existing tests unchanged).
- [ ] **Step 5: Commit** (`deckdock` repository) `feat(addon): DeckDock account client and per-profile token`

### Task 5: Add-on — connection in the manager window

**Files:**
- Modify: `addon/src/deckdock_addon/ui.py` (`ManagerDialog`: account banner; new `ConnectDialog`; `profile_did_open`: "who am I" check; `profile_will_close`: stop any polling), `addon/src/deckdock_addon/strings.py` (fr/en)
- Test: `addon/tests/test_ui_logic.py` (pure logic), `addon/tests/test_strings.py`

- [ ] **Step 1: Write the failing tests** (pure logic, without Qt, like `test_ui_logic.py`): empty `hub_url` → no banner; not connected → « Se connecter à DeckDock… » ("Connect to DeckDock…"); connected → « Connecté : {nom} » ("Connected: {name}") + « Se déconnecter » ("Disconnect"); state machine of the wait (pending → token ⇒ saved in the folder **of the profile that started it**; profile changed or window closed ⇒ stop without saving; `slow_down` ⇒ interval increased by 5 s; `expired`/`denied` ⇒ message); at startup, `whoami` None ⇒ token cleared without a message; all strings exist in fr and en.
- [ ] **Step 2: Run** `cd addon && uv run pytest -q tests/test_ui_logic.py tests/test_strings.py` — Expected: FAIL.
- [ ] **Step 3: Implement**: `ConnectDialog` shows the code `XXXX-XXXX`, opens `url` (`QDesktopServices.openUrl`), a « Rouvrir le navigateur » ("Reopen the browser") button, « Annuler » ("Cancel"); polling by `QTimer` at the `interval` pace in an Anki background task (`mw.taskman`); success ⇒ `mw.raise_()` + `mw.activateWindow()`, message « Connecté à DeckDock en tant que {nom} » ("Connected to DeckDock as {name}"); « Se déconnecter » ⇒ `revoke` (best effort) then `clear`.
- [ ] **Step 4: Run** `cd addon && uv run ruff check . && uv run pytest -q` — Expected: PASS. Manual check against the local hub (`hub_url = http://localhost:3400`): full connection, two profiles, disconnection.
- [ ] **Step 5: Commit** (`deckdock` repository) `feat(addon): connect Anki to a DeckDock account`
