# Detailed implementation plan — Step 2: "Follow" a deck and sync Anki with the account

A **self-contained** document for a coding agent (ChatGPT/Codex or other). It assumes that **step 1**
(`01-anki-connection.md`) is finished and merged: `dda_` device tokens, routes `/api/anki/device|token|me|revoke`,
authorization page, "Connected devices" page, an add-on able to connect and keep a token **per profile**
in `<profil>/deckdock/account.json`. First read §1, §2 and §6 of plan 1 (repositories, owner's rules,
conventions, test commands, pitfalls): everything applies here.

## 0. Product decisions (approved by the owner on 2026-11-30, except point 4, refused)

The owner postponed these choices (« le fonctionnement de “suivre”, on le verra plus tard » ("how 'follow' works, we'll see later")). This plan follows the
proposal below; **get it approved**, and adapt the plan if an answer changes:

1. **On the site**, a **"Follow in Anki"** button on a deck's page, **per edition** (the `verbs` deck in `fr`
   and in `en` are two distinct follows, like two subscriptions in the add-on). Visible only to a signed-in
   visitor; signed out, it leads to sign-in and then comes back. Copy-pasting the address stays there for everyone.
2. **"My followed decks"** in the account (`/compte/suivis`): the list, with "Unfollow" per row. The account
   page also leads to "Connected devices" (missing link noticed while testing step 1).
3. **Sync, site → Anki direction**: when the profile opens, then at each periodic check of the add-on
   (same pace as updates, `check_interval_hours`, default 24 h), plus a "Sync now" button
   in the manager. A deck followed on the site and missing from Anki is **installed automatically**, with a notification
   "N new deck(s) installed from DeckDock". (Alternative to be approved: ask for confirmation before installing.)
4. ~~Anki → site direction~~ — **refused** by the owner (« le point 4, en vrai, il sert à rien » ("point 4, honestly, is useless")). Adding a deck
   in Anki by its address does **not** create a follow on the account. The account's list is built on the site.
5. **Unfollow**: on the site, or by removing the subscription in Anki (connected profile). Effect: the add-on **removes
   the subscription** (it is no longer updated) but **never deletes the cards** or the progress — this is already the
   behavior of "Remove" in the add-on (`ui.py` `_remove`: "The Anki deck and its notes stay").
6. **Deck hidden or withdrawn from the hub**: the follow stays in the account's list with the "withdrawn" state; the add-on keeps
   the subscription (it will get an error at check time, as it does today); nothing is deleted.
7. **Several computers / profiles**: each profile connected to the same account converges to the same list. Caution:
   the add-on's catalog of subscriptions is in the collection configuration, **synced by AnkiWeb**; two
   machines on the same AnkiWeb account therefore already see the same subscriptions. DeckDock sync must be
   **idempotent** (never create a duplicate if AnkiWeb has already brought the subscription).

## 1. Data model (hub)

New Payload collection `follows` (module `decks`):
- `customer` (relation `customers`, required), `edition` (relation `editions`, required), `createdAt`, `updatedAt`.
- Uniqueness constraint `(customer, edition)`.
- Access: admin read only; no writes via Payload's public API.
- Account deletion (`beforeCustomerDelete`): delete its follows.
- Deletion/hiding of a deck: do not delete the follows (state computed on read).
- Migration + regenerated `src/payload-types.ts`.

Stable identifier of a follow exposed to the add-on: **the public address of the edition** (`editionAddress` from
`src/modules/decks/domain/serving.ts`, e.g. `https://<site>/d/demo/my-deck/fr/`). It is exactly the address that the
add-on records as the `source_url` of a "base" type subscription (`sources.py` `parse_source`: https, ends with `/`).
Matching follow ↔ subscription is therefore done by **equality of this address** (normalized: scheme + host in lowercase,
trailing `/`).

## 2. API contract (add-on ↔ hub)

All with `Authorization: Bearer dda_…` (token from step 1), JSON, `Cache-Control: no-store`, no cookie, same
error rules (`401 {"error":"invalid_token"}`), in-memory rate limits (60 / min / token).

1. `GET /api/anki/follows` → `200 {"follows":[{"address":"https://<site>/d/demo/my-deck/fr/","handle":"demo","deck_id":"my-deck","edition":"fr","name":"Mon deck","icon":"📚","state":"available" | "withdrawn","followed_at":"2026-11-27T10:00:00Z"}], "revision":"<hash>"}`
   - `state` = `withdrawn` if the deck is hidden/deleted or the edition is missing; `available` if the deck is approved
     (a **pending** deck followed by its own author: `available` for them alone — reuse the access rule of `deckPage`).
   - `revision` = fingerprint (truncated SHA-256) of the sorted list, so that the add-on knows whether there is anything new.
   - Supports `If-None-Match: "<revision>"` → `304`.
2. `PUT /api/anki/follows` — body `{"address":"https://<site>/d/demo/my-deck/fr/"}` → `200` with the follow object
   (idempotent: already followed → identical `200`); unknown address / not from this hub / deck not visible → `404 {"error":"not_found"}`.
3. `DELETE /api/anki/follows` — body `{"address":"…"}` → `204` (idempotent: already absent → `204`).

On the site side, the same operations go through **server actions** (visitor session, no token): `followEditionAction`,
`unfollowEditionAction`.

## 3. Tasks — Hub (`deckdock-hub`, new branch `feat/follow-sync` from an up-to-date `main`)

### Task 1 — Collection, use cases, migration
- `src/modules/decks/adapters/payload/Follows.ts`, store `follows-store.ts`, migration.
- `src/modules/decks/application/follows.ts`:
  ```ts
  followsUseCases({ store, decks, now }): {
    follow(customerId: number, address: string): Promise<Follow | 'not_found'>
    unfollow(customerId: number, address: string): Promise<void>
    list(customerId: number): Promise<{ follows: FollowView[]; revision: string }>
    isFollowing(customerId: number, editionId): Promise<boolean>
    removeAll(customerId: number): Promise<void>
  }
  ```
  `address` → (handle, deckId, edition) by reverse parsing of `editionAddress` (add `parseEditionAddress` in
  `domain/serving.ts`, tested); refuse an address from a host other than `serverURL`.
- `beforeCustomerDelete` → `removeAll`.
- Unit tests `tests/decks.follows.test.ts`: following twice = a single follow; unfollowing something absent = OK; address
  from another host → `not_found`; hidden deck → listed `withdrawn`; pending deck: visible to its author, `not_found`
  for someone else; `revision` changes when the list changes, stable otherwise; `parseEditionAddress` round trip with
  `editionAddress` (including pseudonym/deck with dashes, edition `fr-x`), refuses paths outside `/d/…/…/…/`.
- DB integration: uniqueness `(customer, edition)` held even under concurrency (two simultaneous `follow`).
- Commit: `feat(follows): follows collection and use cases`.

### Task 2 — Routes `/api/anki/follows`
- `src/app/(frontend)/api/anki/follows/route.ts` (`GET`, `PUT`, `DELETE`) → `adapters/http/follows-routes.ts`, which
  reuses the Bearer extraction and `deviceIdentity` from step 1 (the token identifies the account).
- HTTP tests `tests/decks.follows.http.ts`: 401 without token / `ddk_` token / revoked token; `PUT` then `GET` contains
  the address; `PUT` twice idempotent; `DELETE` idempotent; `If-None-Match` → 304 then 200 after a change;
  address from another host → 404; body > 4 KiB → 400; no `Set-Cookie`.
- Commit: `feat(follows): follows API for the add-on`.

### Task 3 — "Follow" button and "My followed decks" page
- A deck's page (`src/modules/decks/ui/DeckView.tsx`, block "Follow this deck in Anki"): for the displayed edition,
  button "Follow in Anki" / "Followed ✓ · Unfollow" (server action, `router.refresh()`), above the
  copyable address, which stays. Signed out: link to `/{l}/compte/connexion?retour=<deck page with ?edition=>`
  (reuse `isSafeReturn` from step 1). Under the button, a help line: "It will install itself in the Anki
  connected to your account." + a "Connect Anki" link to the guide.
- `src/app/(frontend)/[locale]/compte/suivis/page.tsx` + `ui/FollowsPage.tsx`: list (`DeckIcon` icon, name, edition,
  author, "withdrawn" state as a `StatusBadge`), "Unfollow", empty state. Link in `AuthorShell` and `accountLinks`.
- Guide: new section in `content/guide/{fr,en}/comment-ca-marche.md` / `how-it-works.md` ("Follow a deck
  from the site") and a page or section "Connect Anki to your account" (the steps of step 1 + follow).
- Tests: view (followed / not followed / signed-out states); e2e: sign in, follow an edition, see it in `/compte/suivis`,
  unfollow; axe light+dark, 390 px.
- Commit: `feat(follows): follow button and followed decks page`.

## 4. Tasks — Add-on (`deckdock/addon`, branch `feat/follow-sync`)

Reminders of the existing code (to read): `store.py` (`Catalog`, `Subscription`: `id`, `source_url`, `base_url`, `deck_id`,
`edition`, `name`, `installed_version`…; `remove(catalog, id)`; catalog in `col.set_config('deckdock')`, local state
in `<profil>/deckdock/state.json`); `ui.py` (`ManagerDialog._add` → `AddDialog` then
`_start_review([added], progress=True, install=True)` to install; `_remove` removes the subscription **without** touching the
notes; `_update_catalog(fn)` to modify the catalog; periodic check `due_subscriptions`/`_run_check`;
hooks `profile_did_open`); `sources.py` (`parse_source`, `fetch_index`, `fetch_deck`, `new_subscription` in `ui.py`).

### Task 4 — Pure sync logic
- `src/deckdock_addon/follow_sync.py`:
  ```python
  @dataclass(frozen=True)
  class RemoteFollow: address: str; deck_id: str; edition: str; name: str; state: Literal["available","withdrawn"]
  @dataclass(frozen=True)
  class SyncPlan:
      to_install: tuple[RemoteFollow, ...]        # follows of the account with no local subscription at the same address
      to_unsubscribe: tuple[str, ...]             # ids of local subscriptions whose follow was removed on the site (see rule)
  def normalize_address(url: str) -> str
  def is_hub_address(url: str, hub_url: str) -> bool        # same scheme+host as hub_url and path /d/<h>/<d>/<e>/
  def plan_sync(remote: Sequence[RemoteFollow], local: Sequence[Subscription], hub_url: str, known: frozenset[str]) -> SyncPlan
  ```
  **Anti-loss rule** (the heart of the problem): to tell "follow removed on the site" apart from "subscription added
  locally and not yet pushed", the add-on keeps in `<profil>/deckdock/follows.json` the set `known` of the addresses
  seen on the account side at the last successful sync (+ the `revision`). A local address from this hub:
  - absent from the account **and** present in `known` → removed on the site → `to_unsubscribe`;
  - absent from the account **and** absent from `known` → added locally → **left as is** (no point 4).
  `withdrawn` follows are **neither** installed **nor** unsubscribed. A subscription from another source is never touched.
- Tests `tests/test_follow_sync.py` (table of cases): nothing in common → everything to install; local hub subscription unknown to the
  account → nothing; follow removed on the site (address in `known`) → unsubscribe; GitHub subscription → ignored; duplicate
  brought by AnkiWeb (subscription already present) → nothing to install; addresses differing by host case or the trailing
  `/` → equal; `withdrawn` follow → ignored; empty `known` on the first pass → no unsubscribe.
- Commit: `feat(addon): follow sync planning`.

### Task 5 — Client, applying the plan, interface
- `account.py`: `list_follows(hub_url, token, transport, revision) -> tuple[list[RemoteFollow], str] | None` (None if 304),
  `delete_follow(hub_url, token, address, transport)` (same transport rules as step 1: no
  redirect, https except localhost, token never in errors).
- Sync (`ui.py`), triggered: when the profile opens (after the `whoami` of step 1), at each periodic
  check, and by "Sync now" (new button in the account banner, visible when connected).
  1. `list_follows` in the background; 304 → nothing to do.
  2. `plan_sync(...)`.
  4. `to_unsubscribe` → same effect as `_remove` (catalog via `_update_catalog`, local version files), **without**
     touching the notes, without asking for confirmation, and a notification "N deck(s) removed from your follows (your cards stay)".
  5. `to_install` → for each one: `parse_source(address)`, `fetch_index`/`fetch_deck` (like `AddDialog`),
     `new_subscription`, adding to the catalog, then **a single** `_start_review(new_subs, progress=True, install=True)` (the
     existing install flow, with its summary window); notification "N new deck(s) installed".
  6. Write `known` = addresses of the account, and the `revision`.
  Safeguards: do nothing if `_busy` (a review or a check is in progress) — postpone to the next pass;
  respect `_stale(epoch, collection)` like the rest of the add-on; no sync if the profile is not connected
  or if `hub_url` is empty.
- Local removal (`_remove`) of a subscription from this hub, connected profile → `delete_follow` (and remove the address from
  `known`). A local addition sends nothing to the account.
- fr/en texts in `strings.py`.
- Tests (`tests/test_ui_logic.py`, `tests/test_account.py`): pure decisions (when to sync, what to notify); client:
  304, 401 → silent disconnection (like step 1), redirect refused.
- Manual check (local dev hub): follow on the site → "Sync now" installs the deck; adding
  a hub address in Anki → it does **not** appear in `/compte/suivis`; unfollowing on the site → the subscription disappears
  from Anki, the cards stay; two profiles on two accounts stay separate.
- Commit: `feat(addon): sync followed decks with the DeckDock account`.

## 5. Pitfalls specific to this step

- **Idempotence**: AnkiWeb already syncs the catalog between devices; never install the same address twice.
- **Never delete notes**: "unfollow" only removes the subscription.
- The `known` rule is essential: without it, a subscription added offline would be taken for a removed follow, or
  the other way around. Do not simplify it.
- The first pass of a freshly connected profile (empty `known`) must never unsubscribe anything: it pushes
  only installs the missing follows.
- The decisions in §0 are proposals: if the owner changes one, update this plan before coding.

## 6. Later — take over the owner's old decks (separate task)

The owner's three decks (wine `wine-theory-anki`, diving `diving-anki`, geography
`anki-deck-french-geography`) are currently installed by the old Deck Manager (config key `deck_manager`,
apkg from GitHub releases). Goal: follow them with the new DeckDock **without losing the review history**.
Finding (read-only on a copy of the collection, 2026-11-30): the apkg files come from genanki with stable GUIDs
(`guid_for(namespace, card_id, lang)`), which `deckdock.guid.guid_for` reproduces, and the format provides `anki_id` to
reuse the existing note types and root deck. What is missing: (1) each repository should also compile `deck.json`
with the **same** GUIDs, `notetypes[].anki_id` and `deck.anki_id` and publish it on the hub; (2) check in the add-on
that installing a deck whose notes already exist (same GUID, not yet "received") takes them over without conflict
or duplicate; (3) test on a **copy** of the profile before the real one. To be planned after this step, repository by repository.

## 7. Definition of "done"

- Hub: `pnpm test` green, migration included, README and guide updated.
- Add-on: `uv run pytest -q` green, clean lint, manual check described in the report.
- Five local commits (one per task) on `feat/follow-sync` in each repository, nothing pushed; final report with the
  decisions made outside the plan and their reason.
