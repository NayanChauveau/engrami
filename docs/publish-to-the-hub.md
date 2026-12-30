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
- A GitHub repository that you administer, for the verified publishing described below. It is the
  recommended way: no secret to copy, rotate or leak.

## One-time setup

1. **Create an account.** Open the hub, go to the account page and ask for a sign-in link: enter
   your email, then open the link you receive. It works once and expires after 15 minutes. There is
   no password.
2. **Choose a handle.** It appears in your decks' addresses (`/d/<handle>/<deck-id>/...`). It is
   3 to 30 characters, lowercase letters, digits and single dashes, and some names are reserved.
   **The handle cannot be changed once chosen**; if you made a typo, ask the hub admin.
3. **Create a deck.** In your decks page (`/compte/decks`), enter a deck id. It must be the same as
   `deck.id` in your `engrami.yaml`: the hub refuses an upload whose `deck.id` differs from the
   deck's.
4. **Link the GitHub repository.** On your deck's page, in "GitHub repository", press "Link the
   GitHub repository" and follow the steps: you install the Engrami GitHub App (or tell the hub it
   is already installed), authorize it, and pick the repository. The hub checks through GitHub that
   you are an **administrator** of the repository, so only the repository's admin can link it.
   Nothing else is needed from you: no token is created.
5. **Configure your deck repository** (Settings, Secrets and variables, Actions): the variable
   `ENGRAMI_HUB_URL`, the hub's address, as shown on your deck's page. No secret.
6. **Push to `main`.** The template's `Deck` workflow runs the tests, compiles, checks, and then
   publishes each edition to the hub, in a separate `publish` job. The publish job only runs on
   pushes to `main`, and only when the variable exists. It publishes with no secret, and the deck
   page shows "Verified source" with the commit.

Without the variable, the workflow behaves as before and publishes nothing.

The publish job must grant `id-token: write`, and should run nothing but the Action. The template
already does this:

```yaml
  publish:
    needs: build
    if: github.event_name == 'push' && github.ref == 'refs/heads/main' && vars.ENGRAMI_HUB_URL != ''
    runs-on: ubuntu-latest
    permissions:
      contents: read
      id-token: write
    steps:
      - uses: actions/download-artifact@v4
        with:
          name: deck
          path: dist
      - uses: NayanChauveau/engrami/action@v0
        with:
          command: publish
          path: dist
          hub-url: ${{ vars.ENGRAMI_HUB_URL }}
```

Keep `id-token: write` out of the build job: a dependency or a test that runs in `build` must not
be able to obtain publish rights. If your repository was created before this existed, move the
publish step into its own job like this one.

In your deck's page, "GitHub repository" also lets you turn "Publishing from GitHub" on or off,
change the branch and the workflow file that may publish, tick "Receive learners' suggestions"
(see "Suggest a fix" on the deck page) and "Unlink" the repository. Unlinking stops publishing
from GitHub at once.

## Verified publishing

When the repository is linked and the publish job has `id-token: write`, the Action asks GitHub for
a signed OIDC token for the hub, and trades it at `POST <hub>/api/publish-token` for a short-lived
publish token (it starts with `ens_`). That token is valid for 60 minutes and for this one deck, and
it is used exactly like a deck token on the publish routes. Each version recorded this way keeps its
source: the repository, the commit and the workflow run. The deck page then shows "Verified source"
with the commit, and the version history marks the verified versions.

What the hub checks before it hands out the token:

- **The repository and its owner**, by their numeric GitHub ids, not their names. A renamed
  repository keeps publishing. A repository that was transferred to another owner, or deleted and
  created again under the same name, is refused until its administrator links it again.
- **The branch**: only `refs/heads/<publish branch>` publishes. It is the repository's default
  branch when you link, and you can change it. Tags do not publish.
- **The workflow file**: the run must come from the workflow file you chose (`deck.yml` by
  default). A reusable workflow called from it is fine.
- **The event**: only `push` and `workflow_dispatch` (a manual run). Pull requests, schedules and
  any other event are refused.
- **Forks and pull requests never publish.** A fork is another repository, so it is not the linked
  one, and a pull request is not a `push`.
- That "Publishing from GitHub" is on for the deck, and that the OIDC token was minted for this hub
  and was not used before.

If the repository holds several editions, they must all name the same `deck.id`. If the same
repository is linked to decks of several authors with the same deck id, the hub answers 409 and
asks for the `deck` input of the Action, `<handle>/<deck-id>` (for example
`octo-author/demo-deck`):

```yaml
      - uses: NayanChauveau/engrami/action@v0
        with:
          command: publish
          path: dist
          hub-url: ${{ vars.ENGRAMI_HUB_URL }}
          deck: octo-author/demo-deck
```

**Protect the publishing branch.** Anyone who can push to it can publish a version, as anyone who
could read an `ENGRAMI_TOKEN` secret could before. In the repository's settings, require pull
requests and restrict who can push to it.

### Decks that are not verified

A deck published with a token (or from another machine) is **unverified**: its versions carry no
source. Its deck page shows the `homepage` of `deck.json`, when it is an https address, as "Deck
website", with no "Issues" link, because Engrami does not vouch that the repository is the
author's. Only a linked repository is presented as the deck's source.

An existing deck becomes verified once you link its repository, update the workflow as above and
run it again: a run with unchanged content adds the proof to the latest version, so you do not
need to edit the deck.

### When the exchange is refused

If the Action has `ENGRAMI_TOKEN` and the exchange is refused for any reason (the repository is not
linked, the branch or the workflow file differs, publishing is off...), it prints the warning
`Publishing with ENGRAMI_TOKEN: <the hub's message>` and publishes with the token, unverified. A
repository that has a token therefore never starts failing because of a link. Without the token,
the step fails with the hub's errors, one per `::error::` line. With neither OIDC nor a token, it
fails with "No credentials to publish: link this repository on Engrami and grant the publish job
`id-token: write`, or set `ENGRAMI_TOKEN`."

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
| Exchange: the repository is not linked to the deck, or "Publishing from GitHub" is off | Refused (403) when the token is exchanged. |
| Exchange: several decks match the repository | Refused (409): set the Action's `deck` input to `<handle>/<deck-id>`. |
| Exchange: the repository changed owner, a branch, workflow file or event that may not publish (a pull request, a fork) | Refused (403). |
| Exchange: an invalid, expired or already used OIDC token | Refused (401). |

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
- The exchange of the OIDC token for a publish token: at most 60 exchanges per repository every
  10 minutes (429 with `Retry-After`, retried as above). The `ens_` token it returns lasts 60
  minutes and is revoked when you unlink the repository or turn publishing off.
- Your token (or the publish token from the exchange) is checked before anything else, so a wrong,
  revoked or expired one gives 401.

## Publishing without GitHub Actions

The Action is not required: any machine with the engrami library (0.3.0 or later) can publish a
compiled `dist/` folder, with a deck token. Versions published this way are **unverified**.

Create the token on your deck's page, in "Publish outside GitHub" ("Create a token"). It starts
with `enk_` and is shown **once**; the hub keeps only its hash. It is created on demand, so a deck
that publishes only from GitHub has none.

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
before approval. The page also shows the received versions, the last verified publish and when the token was last used.

After approval the deck appears in the catalogue, with a page showing its description, editions and
a preview of up to five notes.

## Token: regenerate or revoke

In "Publish outside GitHub" on your deck's page, **Regenerate** gives a new token (shown once) and
the old one stops working immediately; update the `ENGRAMI_TOKEN` secret or wherever you keep it.
**Revoke** disables the token until you create one again. Both ask for a confirmation. If a token
leaks, regenerate it.

**Revoking the token means the deck publishes only verified**: nothing but your linked repository,
through the checks above, can then publish it. Once a deck has published verified, its page
suggests revoking the token and deleting the `ENGRAMI_TOKEN` secret.

## Hidden decks and deleted accounts

An admin can hide a deck, with a reason shown on its page. A hidden deck disappears from the
catalogue and its addresses answer 410; uploads are refused. If you delete your account, your decks
are hidden and their tokens revoked; they cannot be approved again, and your handle stays reserved.
