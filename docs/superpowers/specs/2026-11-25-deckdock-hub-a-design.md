# DeckDock hub, stage A: design

Date: 2026-11-25. Status: draft to be approved by the owner.
Context: [2026-11-25-deckdock-hub-decisions.md](2026-11-25-deckdock-hub-decisions.md) (scoping
decisions), [2026-11-24-deckdock-mvp-design.md](2026-11-24-deckdock-mvp-design.md) (overall vision),
[`spec/deckdock-1.md`](../../../spec/deckdock-1.md) (format, including the "Publishing layout" section).

## Intent

Today, a DeckDock deck lives in its repository: the CI publishes a `dist` branch, and a learner
pastes the repository's address into the Anki add-on. Nobody can discover other people's decks, and a
deleted repository breaks its subscribers.

The hub is a **public and free site**. You discover decks there in a catalog. Authors publish their
versions there from their CI, and the hub keeps them and serves them to the add-on. This is the first
half of the hub. Stage B will add learner accounts: subscriptions chosen on the site, automatic
installation and updates by the add-on linked to the account. **Everything built here stays in B**,
and nothing is throwaway.

The first user is the owner, with his own decks. The hub must stay simple for an author who is not a
developer: they create an account, paste a token into their repository, and that's it.

## Goals (stage A)

1. **Accounts.** Anyone can create an account with the starter's `accounts` module (magic
   link). Each account chooses a **public handle** (`handle`) at its first publication.
2. **Decks and publishing tokens.**
   - A signed-in author creates a deck in their space: they give the deck's identifier (the `deck.id`
     of their `deckdock.yaml`) and receive a **publishing token specific to that deck**.
   - The token is shown only once. The hub keeps only a hash of it and shows its last-used
     date.
   - The author can **regenerate** the token (the old one is invalidated) or **revoke** it.
3. **Publishing from CI.**
   - The repository's CI sends each compiled edition (`dist/<édition>/`, with `deck.json` and the
     media) to the hub, with the token in `DECKDOCK_TOKEN`.
   - The hub checks the upload with the official checker `deckdock check`, in **non-strict** mode
     like any consumer (the format requires it: an optional key added later must not block
     publishing), and rejects it with readable errors if it is invalid.
   - If it is valid, the hub records a **new version** of that edition.
   - The `NayanChauveau/deckdock/action` Action gains a `publish` command, and the template enables
     the step already planned as a comment in `deck.yml`.
4. **Moderation.**
   - A new deck is **pending** until an admin has approved it. While pending, it does not appear in
     the catalog, but the author sees it in their space and can test it through its direct
     address.
   - Once the deck is approved, all its updates are published without new approval, and a new
     edition of an approved deck is approved automatically.
   - An admin can **hide** a deck at any time. It then disappears from the catalog, and its serving
     address answers "removed". Hiding is done from the Payload admin, next to approval.
5. **Public catalog.**
   - A list of approved decks, with a search on name and description and a filter by
     language.
   - For each deck, a page that shows: name, author (handle), license, link to the repository or
     homepage, editions, number of cards, date of the last version, description (Markdown
     rendered to safe HTML), preview of 5 cards (front and back rendered), version history.
   - Everything comes from the received `deck.json`. The author has nothing more to fill in on the site.
6. **Serving the add-on.**
   - The hub serves each deck in the format's "Publishing layout" structure:
     `<base>/index.json`, `<base>/<édition>/deck.json`, `<base>/<édition>/media/<fichier>`, with
     `<base>` = `https://<domaine>/d/<pseudo>/<deck-id>`.
   - The deck page gives the address to paste into the add-on, one per edition
     (`<base>/<édition>/`). The current add-on already accepts it as is ("base" source).
   - Serving handles `ETag` and `If-None-Match`, as the add-on expects.

## Out of scope (stage B or later)

- Learner accounts, subscriptions on the site, linking the add-on to the account by code, automatic
  installation (stage B).
- Manual upload of a `deck.json` and then of an `.apkg` from the site (later versions).
- Community ratings and comments.
- GitHub or Google sign-in, and signed GitHub proof (OIDC) as an alternative to the token.
- Storage at Backblaze B2 (if the VPS disk becomes an issue).

## Anti-goals

- A token that leaks and allows writing to another author's decks, or to one's own account
  beyond the targeted deck.
- Published content that runs code on the hub's site. Card templates contain
  HTML and JavaScript: the catalog must never run them in the site's page.
- A published version that can no longer be served identically to a subscriber.
- A hub that costs money to run, or that depends on an external service.

## Approaches considered (storage)

1. **Files on a VPS volume, information in Postgres.** Chosen by the owner.
   - Free, and covered by the existing nightly encrypted backup.
   - The add-on works without change.
   - The limit is the VPS disk: a deck weighs at most 500 MB per edition, but the current decks
     weigh a few MB. A Grafana graph of disk usage per container is in progress, separately.
2. **Files at Backblaze B2.** Kept for later: one more service, a cost beyond the
   free tier, and downloads that would have to go through the hub or through signed links.
3. **Pointing to the GitHub `dist` branch without storing anything.** Rejected: a deleted repository
   breaks subscribers, and future manual uploads would have no place.

## Design

### Platform

- New repository **`NayanChauveau/deckdock-hub`** (private or public, at the owner's choice), created
  with the starter's tools (`init-site`, `accounts` modules, without `orders`, `payments-stripe`,
  `customer-uploads` or `addresses`), and deployed on `infra-traefik` following the "Add a
  site" procedure. (Claude's choice: a separate repository benefits from `starter:update` and the deployment kit;
  the `deckdock` monorepo keeps the format, the library and the add-on.)
- The hub-specific code lives in a site module, **`decks`**, which depends on `accounts`, and follows
  the starter's architecture (domain, application, adapters).
- **Checking uploads.** The container image ships Python and the `deckdock` library
  (stdlib only), installed from the monorepo at a pinned version. The upload route calls
  `deckdock check` on the extracted folder and collects its errors.

### Data (Postgres, Payload collections of the `decks` module)

- **`authors`**: an account's public handle (`customer` → `handle`, unique, slug of 3 to
  30 characters, not editable after the first publication so as not to break addresses).
  Claude's choice: a separate collection rather than a field added to `customers`, so as not to
  modify the `accounts` module.
- **`decks`**: author, `deckId` (the format's `deck.id`, unique **per author**), status
  (`pending`, `approved`, `hidden`), approval date, reason for hiding, token hash
  (and last-used date).
- **`editions`**: deck, edition code, last published version.
- **`versions`**: edition, received `deck.version` string, date received, summary (name,
  description, languages, license, homepage, number of notes, size), and the list of files
  (name → sha256 hash, size). A version is **immutable** once recorded.
- The **catalog** reads the last version of each edition of `approved` decks.

### Files (VPS volume)

- Files are stored by hash: `blobs/<sha256[:2]>/<sha256>`, for `deck.json` files
  as well as media. An identical file is stored only once, even from one version to
  another, or from one deck to another.
- A version references its files by hash. Nothing is ever rewritten in place.
- The volume is declared in `infra-traefik` (`sites.json`) for the nightly backup, like the
  media volume of an existing site.
- Files that no version references anymore are not deleted in stage A.

### Publishing

- `POST /api/publish/<édition>`, with `Authorization: Bearer <jeton>`. The body is a `tar.gz`
  archive of the `dist/<édition>/` folder.
- Order of checks:
  1. valid and non-revoked token, otherwise 401;
  2. deck not hidden;
  3. archive size within the format's limits (500 MB per edition at most), otherwise 413;
  4. safe extraction: no path leaving the folder, no symbolic link, bounded number of
     files, bounded extracted size;
  5. `deckdock check` in non-strict mode;
  6. the `deck.id` and the edition of the `deck.json` match the token's deck and the URL, otherwise 409.
- If a version with the same `deck.version` string already exists for this edition, the upload is
  accepted without creating anything (200 response "already published"). A re-run CI therefore does not create a
  duplicate.
- JSON response, readable by the Action: status, version, number of notes, and the deck's status
  ("pending approval" or "published"), plus the checking errors line by line.
- Rate limit per token (Traefik and application), since this is the most expensive operation.
- **`publish` Action** (`deckdock` monorepo): it sends each `dist/<édition>/` to the hub, with
  `DECKDOCK_TOKEN` and the hub's address (a default value, overridable by input). It fails
  with the hub's errors if an upload is rejected.
- **Template**: the "Publish to DeckDock hub" step of `deck.yml` is enabled, on `main`
  only. It only runs if the `DECKDOCK_TOKEN` secret exists, so that a repository without a token
  keeps a green CI.

### Serving the add-on

- Public read routes, under `/d/<pseudo>/<deck-id>/`:
  - `index.json`: built from the latest versions, in the `deckdock-index/1` format;
  - `<édition>/deck.json` and `<édition>/media/<fichier>`: served from the files of the
    latest version.
- Headers:
  - `ETag` = the file's hash, with a 304 response on `If-None-Match`;
  - short `Cache-Control` on `index.json` and `deck.json`, long on media (identified by their
    hash on the storage side);
  - correct `Content-Type`, and `X-Content-Type-Options: nosniff`.
- A pending deck is served at its direct address (so the author can test), but it is neither
  listed nor indexed (`noindex`). A hidden deck answers 410.
- Media are served as plain downloads (safe `Content-Disposition`, strict CSP on these
  routes): an SVG or HTML uploaded as media never runs in the hub's domain.

### Pages

- **Catalog** `/{locale}/decks`: search and language filter, paginated list.
- **Deck page** `/{locale}/d/<pseudo>/<deck-id>`.
  - The Markdown description is rendered to sanitized HTML.
  - The **preview** of 5 cards renders the front and the back in a `sandbox` `iframe` without
    `allow-same-origin`, served from a preview route with a strict CSP, so that the
    cards' HTML, CSS and JavaScript never touch the site. (Claude's choice: it is
    the only safe way to show cards that contain JavaScript.)
  - For each edition: the address to copy into the add-on, with a "Copy" button.
- **Author space** `/{locale}/compte/decks`, reserved for signed-in accounts:
  - choose one's handle;
  - create a deck (its `deck.id`) and get the token;
  - regenerate or revoke the token;
  - see the status (pending, published, hidden), the editions and the received versions;
  - see the steps to follow for the CI (the `DECKDOCK_TOKEN` secret and the workflow line).
- **Payload admin**: lists of pending decks, approval, hiding with a reason. Approval
  and hiding are reserved for admins who have passed two-factor authentication, like the rest
  of the admin.
- Pages in French and English, like the starter.

### Accounts

- The starter's `accounts` module as is: magic link, "My account", deletion.
- **Deleting an author account.** Their decks move to the hidden state and are no longer served,
  their handle stays reserved, and their tokens are revoked. (Claude's choice: GDPR covers their
  personal data; content published under an open license could later be handed over to another
  author, but stage A just removes it.) Learners who were using it
  keep their cards in Anki.

### Security (summary)

- Tokens: long (at least 32 random bytes), with a recognizable prefix (`ddk_`) for
  secret scanners. Stored as a hash (sha256), compared in constant time, specific to a
  single deck.
- Archives: safe extraction, size and count limits, no links.
- Card content: never run in the site's domain (isolated iframe for the preview, media
  served as downloads, strict CSP).
- The starter's rules apply: maintenance, CSRF, separation of admin and visitors.

### Tests

- Domain and use cases: tokens, statuses and transitions, publishing idempotence.
- Postgres integration: collections, uniqueness of handles and decks, immutable versions.
- HTTP:
  - valid and invalid publishing (wrong or revoked token, booby-trapped archive, invalid `deck.json`,
    wrong deck, duplicate version);
  - serving the add-on (index, deck, media, ETag and 304, pending deck, hidden deck 410);
  - catalog and deck page.
- Real end-to-end test: the add-on's library (`deckdock_addon.sources`) fetches a
  deck published on a test hub, with the address given by the deck page.
- Browser: catalog, deck page with isolated preview, author space, with axe for
  accessibility.
- `deckdock` monorepo: tests of the `publish` Action against a fake server.

## Clarifications after review (Claude's choices, to be checked by the owner)

1. **Same version, different content.** Publishing compares the hash of each file.
   - Same `deck.version` and same content: 200 "already published", nothing is created.
   - Same `deck.version` with different content: 409 "this version already exists with different
     content".
   - The version `"dev"` is refused at publishing (422), since it identifies nothing. The template
     already stamps date + commit.
2. **Card type compatibility.** The hub compares the structure of each card type with
   the last published version of the same edition, following the "Changing a published
   notetype" rules of the format:
   - a field added at the end is accepted, and the response flags it (full sync for
     subscribers);
   - any other structure change is refused (409), with a message that explains to create
     a new card type.

   Otherwise, the author would lock their subscribers on the old version without knowing it. The message repeats
   the rule already written in the template's `AGENTS.md`.
3. **Card preview.** A "best effort" rendering, not an exact copy of Anki. It handles
   `{{Champ}}`, `{{cloze:Champ}}` (first deletion hidden on the front, revealed on the back),
   `{{FrontSide}}`, the conditional sections `{{#Champ}}…{{/Champ}}` and
   `{{^Champ}}…{{/Champ}}`, and ignores other filters.
   - The cards shown are the first 5 notes of the displayed edition, with at most one per card
     type first to show the variety.
   - Rendering is done server side, then displayed in the isolated `iframe`.
4. **Python checking.** `python3` (without pip) is added to the hub's production image, and the
   `deckdock` library, in standard Python only, is copied into the image at a pinned
   version. No extra service.
   - The archive is extracted into a temporary folder on the **data volume**, not in
     memory, then deleted.
   - Practical limit for an upload: **100 MB** compressed at launch, adjustable, below the format's
     500 MB.
   - These deviations from the starter's hardened image are documented in the hub's repository.
5. **Action version.** The `publish` command arrives in the Action under the existing `v2`
   tag: it is a compatible addition, nothing changes for anyone who does not call it. The
   `hub-url` input is required as long as the domain is not chosen; it will then have the domain
   as its default value.
6. **Deck with several editions in the catalog.** A single row per deck in the list. The
   name, description and languages shown are those of the edition that matches the visitor's
   language, otherwise of the first edition in alphabetical order. The deck page lets you
   choose the edition shown.
7. **Removing an edition.** It does not exist in stage A: only the whole deck can be
   hidden. It will come with manual uploads.

## Left to the builder

- The exact names of files, internal routes and fields, following the starter's
  conventions.
- The presentation of the pages, with the starter's design system.
- The exact search mechanism (simple `LIKE` or Postgres full text) as long as it searches the
  name and the description.
- The exact format of the publishing JSON errors, as long as the Action can show them line by
  line.

## To be provided by the owner at deployment time

- The hub's domain name and its DNS record.
- The site's secrets (the starter's kit lists them), and the choice of a private or public repository.
- Settling GitHub Actions billing, without which the CI does not run.
