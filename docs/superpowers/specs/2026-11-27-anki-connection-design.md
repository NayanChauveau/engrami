# Connecting the Anki add-on to the DeckDock account: design

Date: 2026-11-27. Status: approved by the owner (approach, per-profile connection) on 2026-11-27, to be reviewed before the plan.
Context: the hub ([2026-11-25-deckdock-hub-a-design.md](2026-11-25-deckdock-hub-a-design.md), redesign
[2026-11-26-deckdock-hub-ux-redesign-design.md](2026-11-26-deckdock-hub-ux-redesign-design.md)) and the
`deckdock/addon` add-on.

## Intent

The owner wants a « vraiment stylé » ("really stylish") hub where the DeckDock account and Anki are linked. First
step, the subject of this document: **connecting Anki to your account without ever typing a username or a
password in Anki**. In Anki, "Sign in to DeckDock" opens the browser; you sign in there (magic
link, as today), you click "Authorize this Anki", and Anki ends up connected.

What comes next ("Follow" a deck on the site, automatic sync of followed decks) is a later
piece of work, explicitly outside this document; the connection is its foundation.

## Goals

### Add-on side (Anki)

- A "Sign in to DeckDock…" entry in the add-on's DeckDock menu (Tools › DeckDock).
- It asks the hub for a **device authorization** then shows a small window: the short code
  (e.g. `KQRD-7421`, readable, without ambiguous characters), "Your browser has opened to authorize
  this Anki", a "Reopen the browser" button and "Cancel". The add-on opens the default
  browser on the authorization address **with the code already in it**.
- It polls the hub at the interval the hub asks for until approval, denial or expiry
  (10 min). Approved: it keeps the token, closes the window, **brings the Anki window back to the front**
  and shows "Connected to DeckDock as <username or e-mail>". Denied / expired / network error:
  clear message, nothing is kept.
- Once connected, the menu shows "Connected: <name>" and "Sign out". Signing out forgets
  the token locally and revokes it on the hub side (if the hub is reachable; otherwise forgetting it locally is enough).
- The add-on does nothing else with the token in this step, except checking at startup that it is
  still valid ("who am I") to show the right state; a revoked or expired token switches the
  add-on back to "not connected", silently.
- Texts fr/en, like the rest of the add-on (`strings.py`).

### Hub side

- **Start an authorization** (call from the add-on, without an account): the hub creates a device request and
  returns a secret device code (kept by the add-on), the short code shown, the authorization address
  with the code pre-filled, the validity period (600 s) and the polling interval (5 s). Inspired
  by the "OAuth 2.0 Device Authorization Grant" (RFC 8628): same notions and responses
  (`authorization_pending`, `slow_down`, `access_denied`, `expired_token`), without aiming for full OAuth
  compliance.
- **Authorization page** `/{locale}/anki/autoriser?code=KQRD-7421` (path in English:
  `/{locale}/anki/authorize`, at the builder's choice in the spirit of the existing paths):
  - visitor not signed in: invitation to sign in; after the magic link, back to this same page
    with the code (even if the link opens in another browser or on another device, the page
    stays usable: the code is in the address, and can also be typed by hand);
  - signed in: "Authorize this Anki?" with the **code shown large** to compare with Anki's,
    the device name sent by the add-on (e.g. "Anki on MacBook-Pro"), and the buttons
    "Authorize" / "Deny";
  - unknown, expired or already used code: clear message, invitation to start again from Anki;
  - after "Authorize": "All set! You can go back to Anki."
- **Exchange** (call from the add-on): with the secret device code, the add-on receives `pending` as long as
  the authorization is not given, then **only once** the device token; the request is then
  consumed.
- **Who am I** (call from the add-on with the token): returns the displayable identity (author username if they
  have one, otherwise the account e-mail).
- **Revoke** (call from the add-on with the token): the token stops working.
- **"Connected devices" page** in the account (`/compte/appareils`, link from "My account"):
  each linked Anki with its name, the connection date and last use date, and "Disconnect"
  (revocation). Deleting your account revokes all your devices.
- Rendered in the redesign's style (PublicShell, palette, light/dark, fr/en, accessible).

### Device tokens

- A prefix distinct from publishing tokens (e.g. `dda_`), random (32 bytes), **stored hashed**
  (SHA-256, like publishing tokens), tied to the visitor account (`customers`) and to a device
  name. No fixed expiry in this step, revocable at any time; last use
  recorded. A device token does **not** allow publishing or administering: it is accepted only
  by the "who am I" and "revoke" endpoints (and, later, the sync ones).
- Codes: an 8-character short code (alphabet without `0 O 1 I`, grouped 4-4), a random,
  unguessable secret device code; only their hashes are kept if the builder finds it useful, the
  request expires after 10 min and is used only once.

## Non-goals

- "Following" a deck from the site, list of followed decks, sync: next piece of work.
- Generic OAuth for third-party applications, consent screens with multiple scopes.
- Sign-in by password, by Google, etc.: the hub keeps the magic link.
- Changing how the add-on's current subscriptions (by address) work: they stay as they are,
  connected or not.

## Anti-goals

- A username, a password or a magic link entered in Anki.
- A device token stored in the Anki collection: the collection configuration
  (`col.set_config`, used today for subscriptions) is **synced by AnkiWeb** to
  the other devices — the token must live outside the collection, in the local folder of the open Anki
  profile (see "Per Anki profile connection").
- A token that leaks: never shown, never in a log, never in an address; requests over
  https only (http only to `localhost`, like `deckdock publish`), redirects not followed.
- An authorization page that can be abused: short code with a short lifetime, single use, rate
  limiting on request creation and on code attempts, and the code shown on both sides
  so the user checks they are authorizing **their** Anki (device code phishing).
- Breaking what exists: publishing, `/d/`, site sign-in and author area unchanged.

## Constraints

- Hub: Next 16 / Payload / starter modules; respect `tests/architecture.test.ts`. The device
  authorization mechanism is specific to DeckDock (it names Anki): it lives in the hub, not in the
  starter (rule "the starter moves forward with the site": only a generic mechanism would go there). New
  hub module or part of the `decks` module, at the builder's choice, with a migration for the
  new collections (authorization requests, device tokens).
- Reading the visitor session follows the existing rules (`visitorHeaders`, Better Auth strategy);
  the add-on's endpoints authenticate with `Authorization: Bearer <jeton>` without a cookie.
- Add-on: Python of the Anki versions supported by the add-on, standard library only (like
  `sources.py`); same strict https transport as `sources.py`; Qt via `aqt`; tests without Anki like
  the add-on's existing tests. The hub address comes from the add-on configuration (`hub_url`,
  default value to set once the domain is chosen; `deckdock-hub.invalid` today).
- Bilingual fr/en everywhere; interface in the redesign's style.

## Approaches

- **Chosen: pre-filled code (device authorization, code in the address opened by the add-on).**
  As smooth as a direct return (nothing to copy: one "Authorize" click), as robust as a device
  code: works if the magic link opens in another browser or on the phone; no
  local server in the add-on. Cost: the add-on polls the hub every 5 s for at most 10 min.
- Rejected: direct return through a local server (`127.0.0.1`, PKCE). The smoothest, but breaks as soon as the
  magic link opens somewhere other than the browser that started the authorization, and a firewall
  can block local listening.
- Rejected: code to copy without pre-filling. Robust but less pleasant; it remains the **fallback**
  of the chosen approach (the code is shown and can be typed by hand on the authorization page).

## Clarifications from the review

- **Return after the magic link**: today the sign-in form always sends back to
  `/compte` (fixed `callbackURL` in `SignInForm`). It gains a validated return parameter (relative path
  on the same site only, never an external address) to come back to the authorization page
  with the code.
- **Displayed name**: the `visitorName` extension of the `decks` module already gives "author username, otherwise
  e-mail"; "who am I" relies on it.
- **Account deletion**: revokes the devices through the existing extension point
  `beforeCustomerDelete`. **Link from "My account"**: via `accountLinks`.
- **Add-on transport**: the https transport of `sources.py` only does GETs and follows up to 5
  redirects; the new calls need POST and must **follow no redirect** (the token
  must never go anywhere else), with the http `localhost` exception of `deckdock publish`.
- **Location in the add-on** (designer's call): today Tools › DeckDock is a single
  action that opens the deck manager. We keep it as is; the connection state
  ("Sign in to DeckDock…" / "Connected: <name>" / "Sign out") lives **in the
  manager window**, at the top. Current users do not change their habits.
- **Hub address** (designer's call): `hub_url` is added to the add-on configuration, empty
  by default as long as the domain is not chosen; as long as it is empty, the sign-in entry
  does not appear. Any https address is accepted (the code is open, a hub can be hosted by
  someone else), plus `http://localhost` for development; a hub's token is valid
  only on that hub.

- **Per Anki profile connection** (decided by the owner): each Anki profile has its own
  connection and its own token, stored in that profile's local folder (outside the collection, outside
  AnkiWeb). The "who am I" check happens when the profile opens (`profile_did_open`), "Sign
  out" only concerns the open profile, and the device name sent to the hub includes the
  profile name (e.g. "Anki on MacBook-Pro (profile Marie)") so the "Connected devices" page
  tells the profiles apart.

## Left to the builder

- Exact paths of the endpoints (under `/api/anki/…` for example) and of the pages, following the
  hub's conventions.
- Exact format of the JSON responses, in the spirit of RFC 8628.
- The device name sent by the add-on (host name, possibly shortened) and its maximum length.
- The rate-limit thresholds (in memory, like publishing).
- How to bring the Anki window back to the
  front (`mw.raise_()` / `activateWindow()`), depending on the platform.
