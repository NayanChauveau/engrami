# Engrami GitHub Action

Runs the [Engrami](../README.md) reference checker in a workflow: checks a compiled `dist/` against the `engrami/1` format. The step fails if any error is found.

The Action does not compile anything. Compile your deck with your own tool (for example [engrami-template](https://github.com/NayanChauveau/engrami-template)), then check the output.

## Usage

```yaml
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      # ... compile your deck into dist/<edition>/deck.json here ...

      - uses: NayanChauveau/engrami/action@v0
        with:
          path: dist
```

## Inputs

| Input | Default | Description |
| --- | --- | --- |
| `command` | `check` | The Engrami command to run. `check` or `publish`; anything else fails with an error. |
| `path` | `dist` | Compiled dist folder (contains `<edition>/deck.json`). |
| `hub-url` | empty | Base URL of the Engrami hub. Required for `publish` (no default). A trailing `/` is ignored. It is also the audience of the OIDC token. |
| `deck` | empty | `publish` only, optional: the deck to publish, as `<handle>/<deck-id>`. Only needed when the repository is linked to decks of several authors with the same deck id; empty means the `deck.id` of the editions. |
| `max-bytes` | `104857600` | `publish` only: largest archive sent, in bytes. An edition whose archive is larger fails with an error before anything is sent. The default is the hub's default upload limit (100 MB). |
| `engrami-ref` | empty | Git ref of the Engrami repository to install the CLI from. Empty means the ref the action was called with (`@v0`). `local` installs the CLI from the checkout containing this action (used by the monorepo CI). |

## What it runs

`check`: `engrami check <path>`, in strict mode.

`publish`: uploads each edition to the hub (see below). It runs `publish.py`, which uses only the Python standard library, so it installs nothing.

## Publishing to a hub

Without a secret, for a repository linked to its deck on Engrami (see
[Publish to the Engrami hub](../docs/publish-to-the-hub.md)):

```yaml
jobs:
  publish:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      id-token: write
    steps:
      # ... download the compiled dist/ (an artifact of your build job) ...
      - uses: NayanChauveau/engrami/action@v0
        with:
          command: publish
          path: dist
          hub-url: ${{ vars.ENGRAMI_HUB_URL }}
```

Run the publish job apart from the build, with `id-token: write` and nothing else than the Action,
so that no build step can obtain publish rights.

The step first obtains a bearer token:

1. When GitHub gives the job an OIDC token (`id-token: write`), the action requests one for the
   hub's origin, reads `deck.id` from the editions (they must all agree) and sends
   `POST <hub-url>/api/publish-token`. The hub returns an `ens_` token, valid 60 minutes, for that one
   deck, and the action prints `Publishing <handle>/<deck-id> as verified from <owner>/<name>`. The
   hub records the versions with their source (repository, commit, workflow run), and the deck page
   shows "Verified source". The hub refuses unless the repository is linked to the deck with
   publishing on, still has the same owner, and the run is a `push` or a manual run
   (`workflow_dispatch`) of the publish workflow file on the publish branch; forks and pull requests
   never publish. At most 60 exchanges per repository every 10 minutes; 429 and 503 are retried
   after `Retry-After`.
2. Otherwise, or when the exchange is refused and `ENGRAMI_TOKEN` is set, the action uses the
   per-deck token:

```yaml
      - uses: NayanChauveau/engrami/action@v0
        with:
          command: publish
          path: dist
          hub-url: ${{ vars.ENGRAMI_HUB_URL }}
        env:
          ENGRAMI_TOKEN: ${{ secrets.ENGRAMI_TOKEN }}
```

   After a refused exchange it prints the warning `Publishing with ENGRAMI_TOKEN: <the hub's message>`
   first, and the versions are unverified. Without `ENGRAMI_TOKEN`, a refusal fails the step with the
   hub's errors.
3. With neither, it fails: "No credentials to publish: link this repository on Engrami and grant the
   publish job `id-token: write`, or set `ENGRAMI_TOKEN`."

The `deck` input (`<handle>/<deck-id>`, for example `octo-author/demo-deck`) is for the case where the
hub answers that several decks match the repository, and for editions that disagree on `deck.id`.
The token is created on demand on the deck's page, in "Publish outside GitHub".

Media are sent once. The action reads the `media[]` of every edition's `deck.json`, asks `POST <hub-url>/api/publish-missing` which of these files the hub does not hold yet (one request for all editions, each file counted once by its `sha256`), and uploads only those with `POST <hub-url>/api/publish-media`, in tar.gz chunks of at most 90 MB and 20 000 files whose members are named by `sha256`. It prints `media: N files listed, M uploaded in K chunks`. The edition archives then leave out the media the hub holds. A file that does not match its `media[]` entry stays in the edition's archive, where the hub's checker reports it. A hub without these endpoints (404) receives full archives, as before.

For every `<path>/<edition>/` folder that contains a `deck.json`, the action builds a `tar.gz` of that folder and sends `POST <hub-url>/api/publish/<edition>` with `Authorization: Bearer <token>` (the `ens_` token, or `ENGRAMI_TOKEN`) and `Content-Type: application/gzip`. Archive members are relative to the edition folder, so the hub sees `deck.json` and `media/...` at the archive root (no leading folder).

The hub answers with JSON `{"status": "published" | "already_published" | "pending_review", "version", "notes", "warnings", "errors": [{"where", "message"}]}`. The action prints one summary line per edition, reports each warning with `::warning::`, and fails the step on any response with HTTP status 400 or above, reporting each error as `::error::where: message` (or one error with the HTTP status when the body is not JSON).

When the hub answers 429 or 503, the action waits for its `Retry-After` delay and tries again: at most 5 attempts and 15 minutes of waiting per request. A 409 on `media` (a file sent ahead expired meanwhile) makes the action ask and upload again once. Other refusals are not retried.

Before sending, the action checks the archive's size against `max-bytes` and fails with `::error::<edition>: the archive is N bytes, more than max-bytes (…)` when it is larger. The hub may take a while to answer (a queue for a publish slot, then the checks): the action waits up to 330 seconds per edition.

Editions are published in alphabetical order, and the action stops at the first edition that fails: the following ones would most likely fail for the same reason (bad credentials, wrong URL).

No token is ever printed, and the `ens_` token is masked in the log. For the same reason, `hub-url` must be `https`; plain `http` is accepted only for `localhost`, `127.0.0.1` and `::1` (local testing). Redirects are never followed (a 3xx answer fails the step), so the token cannot be forwarded to another URL. Hub messages are escaped before being printed as workflow commands.

## Pinning

Versions: every release has a fixed tag named after the library version (`v0.3.0`, `v0.3.1`...), never moved, and the moving tag `v0` points to the latest compatible release. Reference the action with `@v0` to get compatible updates, or with a fixed tag (`@v0.3.0`) or a commit SHA for fully reproducible builds. The CLI is installed from the same ref as the action, so the action and the CLI always match. If the ref cannot be determined and `engrami-ref` is not set, the action fails rather than installing an unpinned version.
