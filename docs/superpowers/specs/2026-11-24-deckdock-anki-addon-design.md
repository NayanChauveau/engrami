# DeckDock Anki add-on (project 3): MVP design

*November 24, 2026. Builds on the overall design (`2026-11-24-deckdock-mvp-design.md`, including §8) and on the `spec/deckdock-1.md` format.*

## 1. Intent

The add-on is **the first client** of the `deck.json` format. In Anki Desktop, it subscribes to a published deck and installs it directly from its `deck.json`, with no apkg and no import dialog. It then applies updates while keeping reviews, and without ever overwriting a local change without warning.

The MVP does few things, but it really does them. It is tested with the Hello World deck from `deckdock-template`.

**Long-term compass (Nayan).** One day our own study apps will come, mobile and desktop: free (as in freedom), free of charge, modern, with the hub built in and extensible through plugins. Anki add-ons only work on desktop, which is a wall for mobile users. This is not a plan, but it imposes three rules right now:
1. the format and the future hub stay independent of Anki;
2. the add-on's **decision engine** (what changes, what is in conflict) is pure Python, on plain data, without importing Anki: it can be reused or ported;
3. only a thin layer, the **Anki adapter**, touches the collection.

## 2. Goals, non-goals, anti-goals

**MVP goals**
- Subscribe to an **edition** of a deck from the URL of its GitHub repository or from a **base URL**.
- Check for updates at startup (at most once every 24 h) and on demand.
- Show a **summary before applying**, then apply in a single undoable Anki operation.
- Create and update notetypes, decks, notes (by GUID) and media. Reviews are never touched.
- **Local changes, option 1**: a note changed locally since the last received version is not updated, and it is flagged in the summary.
- Validate each `deck.json` with `deckdock.format` (non-strict mode) before touching the collection.

**Non-goals (roadmap, in the order Nayan wants)**
1. **The three-version comparison** (previously received version, my version, new version), with three choices: *keep my version*, *take the new one*, *keep my version and never ask me again* (which protects the note). The MVP already stores the received version of each note so this can plug in without redoing anything.
2. **The account on the hub site**: you subscribe at a fine grain (decks, languages), and Anki downloads everything automatically at startup.
3. **Change suggestions** from Anki, turned into PRs, and reports turned into issues.
4. **Mobile**: an Android companion app through the AnkiDroid API, or our own apps (see the compass). The decision will be made when the hub has users.
- Also outside the MVP: publishing on AnkiWeb (installation via a `.ankiaddon` file), migrating Nayan's apkg decks, breaking notetype changes, moving notes between subdecks, deck options (`deck.options`).

**Anti-goals**
- Overwriting a local change without warning.
- Deleting a note or a review history automatically.
- Depending on the GitHub API, which would expose us to rate limits and tie us to GitHub: the add-on only reads files served over HTTPS.
- Touching the existing Deck Manager: these are two separate add-ons.

## 3. Approaches

| Option | Verdict |
|---|---|
| **Python add-on that applies the JSON through Anki's collection API** | **Chosen.** It is the only native path, with no dependency |
| Going through AnkiConnect | Rejected: requires another add-on and a local API |
| Regenerating an apkg and importing it | Rejected: brings back the import dialog and the apkg, which the project wants to get rid of |

**Deck source without a hub (Nayan's decision): a `dist` branch.** The deck repository's CI pushes `dist/` to a `dist` branch. The add-on subscribes to an **edition base URL**, which contains `deck.json` and `media/<nom>`. The day the hub exists, it will provide other base URLs, and the add-on will not change.

## 4. Where the code lives

- **Code:** `deckdock/addon/` in the monorepo, under the AGPL-3.0-or-later license.
- **Python and Anki:** Python ≥ 3.13, Anki ≥ 26.09 (`min_point_version 260900`, like the Deck Manager).
- **Bundled library.** The `deckdock` library (`format/`, `guid.py`, `issues.py`, `__init__.py`) is **copied into the package at build time**, into `deckdock_addon/vendor/deckdock/`. This works because it is stdlib-only. A test checks that the bundled copy is identical to `cli/src/deckdock`.
- **Code taken from the Deck Manager** (adapted, never imported from `anki-deckdock`):
  - safe download: size caps, cancellation, HTTPS only;
  - running the import in the background with `QueryOp` / `CollectionOp`;
  - window skeleton;
  - FR/EN strings: the interface follows Anki's language, in French if Anki is in French, in English otherwise.
- **Package:** `.ankiaddon` produced by the monorepo CI. Display name "DeckDock", package `deckdock_addon`.

**Internal layout:**

```
addon/
  src/deckdock_addon/
    __init__.py          # Anki entry point (only imports aqt if present)
    vendor/deckdock/     # copied at build, not committed (or committed + equality test; builder's choice)
    sources.py           # URL → base URL, reading index.json and deck.json (HTTP + ETag), media
    store.py             # subscriptions (collection config) + received fingerprints (media folder) + received versions (profile files)
    engine.py            # PURE ENGINE: (received deck, local state, received versions) → action plan + summary
    adapter.py           # ANKI ADAPTER: reads local state, runs a plan in an undoable operation
    ui.py, strings.py    # window, dialogs, FR/EN texts
  tests/                 # engine and sources without Anki; adapter with the PyPI `anki` package (temporary Collection)
```

## 5. Detailed behavior

### 5.1 Publishing on the deck repository side (change to `deckdock-template`)

- **Trigger.** On a push to `main` only (never on a PR), after `deckdock check`, the CI publishes `dist/` to the `dist` branch. It is an **orphan commit overwritten every time**: no history of builds is kept, so the repository does not bloat with media. The job has the `contents: write` permission.
- **Editions index.** The CI adds an `index.json` at the root of the branch:

  ```json
  {"format": "deckdock-index/1",
   "editions": [{"edition": "fr", "name": "…", "language": ["fr"], "version": "…"}]}
  ```

  It is generated from the `*/deck.json` files. `check_dist` ignores files at the root. The `deckdock-1.md` spec gains a short optional section, "Publishing layout", which describes `index.json` and the layout `<base>/<edition>/deck.json` + `<base>/<edition>/media/<filename>`.
- **Base URL of a GitHub edition:** `https://raw.githubusercontent.com/<owner>/<repo>/dist/<edition>/`.

### 5.2 Subscribing

- **Tools → DeckDock window**, **Add** button. You paste either:
  - the URL of a GitHub repository (`https://github.com/<owner>/<repo>`): the add-on reads `index.json` and offers the editions in a list;
  - an HTTPS edition base URL (ending with `/`): the add-on reads `deck.json` directly.
- **One subscription = one edition.**
- **Refused:**
  - same `deck.id` and same edition already followed;
  - **another edition of the same `deck.id` already followed**, if the two share GUIDs. The spec forbids it, since a GUID is unique across a whole Anki collection. The message offers to replace the existing subscription.
- After adding, it immediately goes on to a check and the installation summary.

### 5.3 Checking

- **Request.** `GET <base>/deck.json`, with `If-None-Match` if an ETag is known. A 304 response means there is nothing new.
- **Update available** if `deck.version` differs from the installed version. The version is an opaque string; it is not sorted.
- **Frequency.** At profile startup, in the background, at most once per 24 h and per subscription. The **Check** button ignores this delay.
- **Errors** (offline, 404, invalid JSON, failing `check_deck`, size exceeded): they are shown in the status column and never block Anki.
- **Caps:**
  - `deck.json`: 64 MiB;
  - media: those of the format (10 MiB per file, 500 MiB per edition);
  - HTTPS redirects only, without changing scheme.

### 5.4 Plan and summary (pure engine)

**Engine inputs:**
- the received `deck.json`, already validated;
- the local state of the subscription's notes (GUID → fields, tags, whether the note exists);
- the **received versions** from the last application (GUID → fields and tags as received);
- the local state of the subscription's notetypes.

**Rules, per note of the received deck:**

Detection relies on each note's **received fingerprint**: a short hash of the fields as received, with the original media names. It is **synced** through a file in the media folder, which AnkiWeb's media sync copies over (§5.6). A second computer therefore also knows what was received.

| Situation | Action |
|---|---|
| GUID unknown to the subscription and absent from the collection | **Create** the note in `<racine>::<deck>` |
| GUID known to the subscription (received fingerprint exists) but absent from the collection | **Do not recreate**: the user deleted it. Flag it as "deleted by you" |
| Present, and the fingerprint of the local fields equals the received fingerprint (no local change) | **Update** the fields if the new version differs, otherwise nothing |
| Present, and the fingerprint of the local fields differs from the received fingerprint (local change) | **Touch nothing**, and flag the note as "changed by you" |
| Present, but with no received fingerprint (note already there before the subscription, for example an old apkg import) | If its notetype is not the one the subscription manages for this note: **"note already present elsewhere" conflict**, the note is not touched. Otherwise: if the local fields equal the new ones, nothing, and the fingerprint is recorded; otherwise conflict, the note is not touched and it is flagged |
| GUID present in the received fingerprints but absent from the new deck | **Retire**: add the `DeckDock::Deleted` tag, without ever deleting |

Notes in conflict stay flagged at each update as long as they differ. Resolving them (keep, take, never ask again) is part of the three-version comparison on the roadmap. Before creating a note, the adapter **checks itself** that the GUID is free, because `col.add_note` does not enforce it.

- **Tags.** Tags are not compared to detect a local change. The user's tags (`marked`, `leech`, their own) therefore do not count as a change. On update, the tags coming from the deck replace the *previously received* tags, and those added by the user are kept.
- **Subdecks.** New notes go to the indicated path. Existing notes are **not moved**, since the user may have organized their cards differently.

**Rules for notetypes**, per notetype used:

| Situation | Action |
|---|---|
| Unknown locally | **Create** the notetype and remember the `id` → Anki id mapping in the subscription. With `anki_id`, reuse that notetype if it exists, otherwise create it with that id (see the API notes). Anki name: `<deck.name> (<édition>) · <notetype.name>`, because Anki automatically renames duplicate names. After that, the notetype is found by its remembered id, never by its name |
| Known, **same structure**: same fields in the same order, same number of templates, same `kind` | **Update** the templates (matched **by position**: names, front, back) and the CSS if changed |
| **Field(s) added at the end**, the rest of the structure being identical | **Accepted with confirmation** (a common practice for shared decks). The summary shows a warning: "This update adds a field to the card type *X*. Anki will ask for a full sync: sync your other devices first (phone, tablet), then confirm." It offers two buttons, **Confirm and apply** and **Later**. Without confirmation, the subscription stays on the old version. The fields are added, then the templates and the CSS are updated |
| **Other structure change**: field deleted, renamed or reordered; template added or deleted; `kind` changed | **Refuse the whole update** of the subscription, with a clear message ("structure change not supported by this version of DeckDock"). Deleting a template deletes its cards and their history, and a rename is indistinguishable from a deletion followed by an addition |

If the user has themselves changed the templates of a notetype managed by DeckDock, the MVP **overwrites** the templates and the CSS. The summary says so, and protecting templates will be part of the roadmap.

**Summary shown**: "*Deck name (fr)* — 3 new, 5 updated, 1 retired, 2 changed by you (not updated), notetypes: 1 updated", followed by the expandable list of locally changed notes (start of the first field, with an "Open in browser" link; Anki has no search on GUID, so on click the add-on finds the note ids by their GUID and searches `nid:…`; notes deleted by the user have nothing to show and are skipped). The buttons are **Apply** and **Later**.

### 5.5 Applying (Anki adapter)

- **Media first, outside the collection operation.**
  - `deck.json` and the missing media are downloaded in the background, without holding the collection (`QueryOp` without collection): Anki stays usable during the download. Then a single `CollectionOp` recomputes the plan on the current collection, writes the media (unless the plan is blocked or awaiting confirmation) and then applies.
  - The add-on **never overwrites** a file in the media folder: another deck may use the same name.
  - Each subscription keeps a **media table** (synced, §5.6): original name → (received sha256, local name in Anki).
  - Only media absent from the table, or whose received sha256 has changed, are downloaded from `<base>/media/<nom encodé>`. The sha256 and the size are checked.
  - Writing goes through `col.media.write_data`. Anki returns the same name if the content is identical, and another name (`nom-<sha1>.ext`) if a different file already has that name. This is **always** the case when an image's content changes.
  - The returned local name is recorded in the table, and references are rewritten (original name → local name) in **the fields, the templates and the CSS** that the add-on writes for this edition.
  - The received fingerprints are computed on the **original names**. To compare, local names in the local fields are replaced with the original names, which keeps a note with an image from looking "changed by you".
  - If a download fails, nothing is applied.
- **A single undoable operation** (`CollectionOp`, undo entry "DeckDock: update of *name*"): notetypes, decks, then notes. New notes get the imposed GUID.
- **After success:**
  - the received versions of the notes actually applied or confirmed identical are recorded;
  - notes in conflict keep their old received version, so they can be resolved later;
  - the installed version is updated (synced config), then the ETag and the seen version (local state, §5.6).
- **Nothing is ever deleted**, neither note, nor card, nor media.
- **Root deck.** It is created with `deck.name` and its Anki id is remembered. If the user renames it, the add-on follows the id. With `deck.anki_id`, that deck is reused if it exists. Otherwise it is created with a new id: Anki does not accept an imposed id for a deck.

**API notes, verified on `anki` 26.9.4:**
- **Notetype with an imposed id:** `col.models.update(nt, preserve_usn=True)` after setting `nt["id"]`. `models.add` or `add_dict` with a non-zero id crash Anki.
- **GUID:** setting `note.guid` before `col.add_note` works. Uniqueness is not checked by Anki; it is up to the adapter to do it.
- **Undo:** a single undo entry (`add_custom_undo_entry` + `merge_undo_entries`) covering notetypes, decks and notes is indeed undone in full by `col.undo()`.
- **No schema change:** changing a template's text or the CSS does not change `col.scm`. Adding a field or a template does, hence the refusal of structure changes.

### 5.6 Local storage

- **Subscriptions (synced).** In the collection config, key `deckdock` (versioned JSON, like the Deck Manager), which syncs them through AnkiWeb. For each subscription:
  - identity and source: `id`, `source_url` (repository or base), `base_url`, `deck_id`, `edition`, `name`;
  - tracking: `installed_version`;
  - mappings: `root_deck_anki_id`, `notetype_ids` (slug → Anki id), `media` (original name → received sha256 and local name).

  The config stays small (a few KB): Anki sends it in full at each sync.

  It only changes when a subscription is added, removed or applied. Sync keeps the most recent value of the whole key: if a mere check rewrote it, a computer that is behind could bring back the old `installed_version` over an application done elsewhere.
- **Check state (local).** `etag`, `last_checked_at`, `last_error` and `available_version` (the last version seen on the server, which may be the installed version) change at each check: they stay on this computer, in `<profil>/deckdock/state.json`, per subscription id, written atomically. A missing or unreadable file is equivalent to "never checked".
- **Received fingerprints (synced).** In the collection's media folder: `_deckdock_<deck_id>_<edition>.json`, in the `deckdock-received/1` format. In the name, any character other than an ASCII lowercase letter, a digit, `-` or `.` is encoded as `%XX` (UTF-8), which gives a name that is valid on Windows and case-insensitive; a name longer than 120 bytes (which media sync would ignore) is replaced with `_deckdock_<hash>.json`. For each installed version, a `received` snapshot is kept (GUID → received fingerprint: a short hash of the received fields and the list of received tags). `latest` points to the last snapshot written, and only two are kept: the one just written and the one of the version installed just before (the base of the update). AnkiWeb's media sync copies this file over, and "Check Media" keeps it because its name starts with `_`. It is on the order of a few hundred KB for 10,000 notes. A second computer therefore recognizes local changes, deletions and retirements exactly like the first.
  - The file is read before each plan, with the snapshot of `installed_version` (failing that, `latest`). A subscription not yet installed (empty `installed_version`) takes the file's `latest` snapshot if it exists: this is the base left by a removed subscription of the same edition. Without a file, it has received nothing. Exception: if the file indicates (`first_install`) that it was this very subscription that did the first installation, then that installation was undone, and it starts again from the snapshot it had started from (or from nothing). If an installed subscription has no usable file (missing, unreadable, from another deck, or without a snapshot), media sync has probably not brought it yet: the plan is blocked with the message "This deck's tracking data has not reached this computer yet. Sync Anki (media included), then try again." Planning without a base would recreate the notes deleted by the user. It is written after a successful application, outside the undo step, and only if its content changes. If the write fails, the update stays done and the error is logged.
  - **Tolerance for a lagging catalog.** If a local note's fingerprint differs from the one in the installed snapshot but equals the one in the `latest` snapshot, the note is considered unchanged, with the `latest` entry as its base. This covers a synced catalog that indicates an older version than the one applied on another computer.
  - Undoing an update restores `installed_version` in the config but not the file; the snapshot of the previous version then serves as the base, hence one key per version. Keeping the base (and not the previous `latest`) also covers two successive undos.
  - The file is tied to the deck and the edition, not to the subscription: removing and then re-adding the same edition finds its base again (notes deleted by the user are not recreated, their changed notes stay "changed by you"). Removing a subscription does not delete it. A first installation records `first_install` (subscription id and starting version, kept as the base), so that undoing that installation and then redoing it does recreate the notes.
- **Full received versions (local).** In the profile folder: `<profil>/deckdock/<abonnement>.json` (GUID → full received fields). They are only used for the future three-version comparison, and their absence never hinders the MVP.
- **Removing a subscription**: tracking stops and the received-versions file is deleted. The deck and the notes stay in Anki.

### 5.7 Interface

**Main window (Tools → DeckDock):**

```
 Deck              Edition  Version              Status               [Add]
 Mon premier deck  fr       2026-11-24T…+a094cc5  Up to date           [Check]
 Mon premier deck* en       …                     Update avail.        [Apply]
                                                                       [Open source]
                                                                       [Remove]
```

- **Add dialog**: a URL field, then a list of editions.
- **Summary dialog**: see §5.4.
- **At startup**, if updates are available, the summary dialog opens (one section per subscription), with **Apply** or **Later**.

## 6. Tests and success criterion

- **Engine:** pure unit tests for every row of the tables in §5.4, plus tags and the "no received version" case.
- **Adapter:** integration tests with the PyPI `anki` package (26.9.x) on a temporary collection. Install the Hello World, apply an update that changes, adds and retires notes, and check that a card's reviews are intact, that a locally changed note is not touched and that the operation is undoable.
- **Sources:** simulated HTTP (ETag, 304, errors, sizes, redirects).
- **Success criterion (manual, in Anki Desktop 26.09):**
  1. install the `.ankiaddon`;
  2. paste `https://github.com/NayanChauveau/deckdock-template` and choose `fr`: the 3 cards appear;
  3. review one card, change another card in Anki, then push a change to both in the template;
  4. click **Check** then **Apply**: the reviewed card is updated and keeps its history, the locally changed card is flagged and not touched.

## 7. Left to the builder

- Exact structure of classes and functions, respecting the pure engine / adapter split.
- Copy of the bundled library: committed with an equality test, or generated at build.
- Visual details of the dialogs.
- Exact method for creating a notetype with an imposed id (Anki backend API).

## 8. Decisions made by the design's author, to be checked

1. An add-on **separate** from the Deck Manager, in `deckdock/addon/`, installed from a file (not on AnkiWeb yet).
2. The `dist` branch is an **overwritten orphan commit** at each push to `main`, with an `index.json` of the editions.
3. **Tags do not count** as a local change, and the user's tags are kept.
4. **Existing notes are not moved** between subdecks.
5. **Templates and CSS are overwritten** on update, even if they were changed locally (and this is flagged). Templates are matched by position.
6. *(decided with Nayan)* **Adding fields at the end is accepted after explicit confirmation** of the full sync, a common practice for shared decks. **Any other structure change is refused** (field deleted, renamed or reordered, template added or deleted, `kind` changed), so as never to delete cards or lose content. The rules are documented for authors and their agents in `spec/deckdock-1.md` ("Changing a published notetype") and in the template's AGENTS.md.
7. **A synced fingerprint** of each received note (in a file in the media folder) makes it possible to work cleanly across several computers. The full versions, reserved for the future three-version comparison, stay local.
8. A **note deleted by the user is never recreated**.
9. A **note already present with the same GUID** but outside the subscription is put in conflict, never forcibly adopted.
10. **Media are never overwritten.** An image that changes gets a new local name, and references are rewritten in the fields, the templates and the CSS.
11. **Notetypes carry the name of the deck and the edition**, and are always found by their id.
