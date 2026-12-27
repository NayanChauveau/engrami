# Publish to the Engrami hub

The Engrami hub hosts decks in the `engrami/1` format. Learners paste a deck's address into the
Engrami Anki add-on, and the catalogue lists approved decks. This guide shows how to publish a deck
from a repository created with [engrami-template](https://github.com/NayanChauveau/engrami-template)
(or any repository whose CI produces `dist/<edition>/deck.json`).

## Before you start

- A deck repository that compiles to `dist/<edition>/deck.json` (and `dist/<edition>/media/`).
- The hub's address (`https://...`, no trailing path). The hub operator gives it to you. Plain
  `http` is accepted only for `localhost`, for local testing.
- The workflow's publish step uses the `publish` command of `NayanChauveau/engrami/action@v0`. The
  step needs a version of action v2 that includes the `publish` command; the hub operator
  confirms it is available.

## One-time setup

1. **Create an account.** Open the hub, go to the account page and ask for a sign-in link: enter
   your email, then open the link you receive. It works once and expires after 15 minutes. There is
   no password.
2. **Choose a handle.** It appears in your decks' addresses (`/d/<handle>/<deck-id>/...`). It is
   3 to 30 characters, lowercase letters, digits and single dashes, and some names are reserved.
   **The handle cannot be changed once chosen**; if you made a typo, ask the hub admin.
3. **Create a deck.** In your decks page (`/compte/decks`), enter a deck id. It must be the same as
   `deck.id` in your `engrami.yaml`: the hub refuses an upload whose `deck.id` differs from the
   token's deck.
4. **Copy the token.** It starts with `enk_` and is shown **once**, right after the deck is created.
   Copy it before leaving the page; the hub keeps only its hash. If you lose it, regenerate it (see
   below).
5. **Configure your deck repository** (Settings, Secrets and variables, Actions):
   - secret `ENGRAMI_TOKEN`: the token;
   - variable `ENGRAMI_HUB_URL`: the hub's address, as shown on your deck's page.
6. **Push to `main`.** The template's `Deck` workflow runs the tests, compiles, checks, and then
   publishes each edition to the hub. The publish step only runs on pushes to `main`, and only when
   both the secret and the variable exist.

Without the secret and the variable, the workflow behaves as before and publishes nothing.

## What happens when you publish

Media are sent once. The action first reads the `media[]` of every edition, asks the hub which of
these files it does not hold yet (one request for all editions, each file counted once by its
`sha256`), and uploads only those, in chunks. Then, for each folder `dist/<edition>/` that contains a
`deck.json`, it uploads a `tar.gz` to `POST <hub>/api/publish/<edition>`, in alphabetical order, and
stops at the first edition that fails. That archive holds `deck.json` and only the media the hub does
not hold (usually none): 48 editions that share the same 557 pictures send them once, not 48 times.
The workflow log shows one line `media: N files listed, M uploaded in K chunks`.

The hub checks the upload with `engrami check` and replies; errors show up in the workflow log as
`::error::<where>: <message>`, one per problem. A hub without these endpoints receives full archives,
as before.

| Situation | Result |
| --- | --- |
| First version of a new deck | Accepted, then **waits for admin approval** (`pending_review`). The deck is not in the catalogue yet, but you can already test it with its address. |
| Later versions of an approved deck | Published directly. |
| Same edition and version, same files (a re-run of the workflow) | Nothing changes (`already_published`). |
| Same edition and version, different files | Refused (409). A new push generates a new version. |
| `deck.version` is `"dev"` | Refused (422). Only CI-generated versions are accepted, so publish from CI, not from a local build. |
| `deck.id` differs from the token's deck, or `deck.edition` from the address | Refused (409). |
| Unreadable archive, extra files, unsafe paths, a `deck.json` that fails `engrami check` | Refused (422), with the checker's messages. |
| Removing, renaming or reordering a notetype's fields, adding or removing templates, changing `kind` | Refused (409): the structure of a published notetype is frozen. Create a new notetype (new `id`) instead. |
| Adding a field at the **end** of a notetype | Accepted with a warning: subscribers will need a full AnkiWeb sync. |
| Hidden deck | Refused (410). |

Text, tags, notes, template text and CSS can change freely. See "Changing a published notetype" in the
[format specification](../spec/engrami-1.md).

### Limits

- 100 MB per upload (compressed), sent within 120 seconds (408 otherwise). Decompressed: at most
  500 MiB and 20 000 files; `deck.json` at most 24 MiB; one media file at most 10 MiB. The archive
  contains only `deck.json` and `media/<file>`. Media chunks stay under 90 MB and 20 000 files. The
  Action refuses an archive or a chunk larger than its `max-bytes` input (100 MB by default) before
  sending it.
- Per author: at most 10 decks, and 2 GiB stored. Each distinct media file counts once, however many
  editions, versions or decks use it. A deck awaiting approval receives at most 3 versions until it
  is approved. Past a quota the hub answers 403.
- Per deck, every 10 minutes: at most 120 publishes, 30 media chunks and 60 "which media are
  missing" requests. When the hub answers 429 or 503, the action waits for the `Retry-After` delay
  and tries again (at most 5 attempts and 15 minutes of waiting per request); re-runs are safe.
- If a media file the hub held expires while the workflow runs (409 on `media`), the action asks
  and uploads again once, then reports the error.
- Your token is checked before anything else, so a wrong or revoked token gives 401.

## Publishing without GitHub Actions

The Action is not required: any machine with the engrami library (0.3.0 or later) can publish a
compiled `dist/` folder.

```sh
export ENGRAMI_TOKEN=enk_...        # the deck's token; never put it in a file you share
engrami publish dist --hub https://<hub>
```

- `--hub` defaults to the `ENGRAMI_HUB_URL` environment variable. It must be https (plain http
  is accepted for `localhost` only), and redirects are never followed, so the token cannot leak.
- It sends the media once, as the Action does, then every `dist/<edition>/deck.json` as its own
  archive; publishing stops at the first edition the hub refuses, with the hub's errors on stderr
  and exit code 1.
- `--max-bytes N` refuses an archive or a media chunk larger than N bytes before sending it
  (default 104857600, the hub's default limit). `--json` prints the result as JSON instead of text,
  with a `media` object (`listed`, `uploaded`, `chunks`) when media were sent ahead.

The same requests can be made by hand, each with the header `Authorization: Bearer <token>`:

1. `POST <hub>/api/publish-missing`, `Content-Type: application/json`, body
   `{"media": [{"sha256": "<64 hex>", "size": <bytes>}, ...]}` (at most 50 000 entries). The hub
   answers `{"missing": ["<sha256>", ...]}`: the files you do not hold yet.
2. `POST <hub>/api/publish-media`, `Content-Type: application/gzip`, body a tar.gz of those files,
   each at the root of the archive and named by its `sha256`. The hub checks every hash.
3. `POST <hub>/api/publish/<edition>`, `Content-Type: application/gzip`, body a tar.gz of the
   edition folder (`deck.json` and `media/...` at the root of the archive), where you may leave out
   any media the hub holds. The hub answers JSON: `status`, `version`, `notes` and `warnings` on
   success, `errors` (each with `where` and `message`) otherwise.

Steps 1 and 2 are optional: a full archive is always accepted.

## Testing and sharing a deck

Once the first version is received, your deck's page in your account shows its address
(`<hub>/d/<handle>/<deck-id>/<edition>/`) with a copy button. Paste it in the add-on to test it
before approval. The page also shows the received versions and when the token was last used.

After approval the deck appears in the catalogue, with a page showing its description, editions and
a preview of up to five notes.

## Token: regenerate or revoke

On your deck's page, **Regenerate** gives a new token (shown once) and the old one stops working
immediately; update the `ENGRAMI_TOKEN` secret. **Revoke** disables the token until you regenerate
one. Both ask for a confirmation. If a token leaks, regenerate it.

## Hidden decks and deleted accounts

An admin can hide a deck, with a reason shown on its page. A hidden deck disappears from the
catalogue and its addresses answer 410; uploads are refused. If you delete your account, your decks
are hidden and their tokens revoked; they cannot be approved again, and your handle stays reserved.
