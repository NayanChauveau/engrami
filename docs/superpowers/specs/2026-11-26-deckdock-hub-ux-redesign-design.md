# DeckDock hub, interface redesign: design

Date: 2026-11-26. Status: to be approved by the owner.
Context: [2026-11-25-deckdock-hub-a-design.md](2026-11-25-deckdock-hub-a-design.md) (the hub as
it is built), [`spec/deckdock-1.md`](../../../spec/deckdock-1.md) (format). Mockups approved
during the discussion: [`assets/2026-11-26-refonte-ux/`](assets/2026-11-26-refonte-ux/) (HTML files
to open in a browser; the decks shown are fictional).

## Intent

The hub works (step A), but it looks like a skeleton: the home page is still the starter's demo
content ("Welcome", serif editorial style on beige), only some pages have
a header, nothing leads to the catalog, and the author area is a block of text. The owner wants
a site he is proud of, that « fait vraiment SaaS moderne » ("really feels like a modern SaaS"), and that also welcomes authors
who are not developers.

## Goals

### Visual identity

- **"Light and warm"** direction (mockup `direction-c-clair-sombre.html`): indigo accent
  (`#4f46e5` in light, `#6366f1` in dark), subtle indigo → pink gradient on the key word of the title,
  very slightly tinted background (`#fbfaff` / `#0f0e1a`), white cards with a soft shadow in light and a
  thin border in dark, rounded corners (cards ~14 px, pill buttons), sans-serif font
  (Inter or the equivalent system font).
- **Light and dark**: the mechanism comes from the starter (`site-starter` spec
  `docs/superpowers/specs/2026-11-26-mode-sombre-design.md`), the hub only brings its palette.
  Default = system setting, ☀/☾ button in the bar, choice remembered.
- The starter's editorial style (serif, beige, presentation `site.css`, "sample
  site" content) disappears from the hub's public site.

### Shared navigation

- A header and a footer on **all** public pages (home, catalog, deck,
  guide, sign-in, account, author area, legal pages, errors).
- Header: "● DeckDock" logo; links Catalog, Publish a deck, Guide; **FR · EN** switcher;
  ☀/☾ button; "Sign in" for a visitor, or a menu under the username once signed in (My decks,
  Account, Sign out). On mobile, the links move into a menu.
- Footer: "DeckDock · open source", GitHub links (deckdock and deckdock-hub repos),
  Guide, Legal notice, Privacy.

### Home (mockup `accueil-structure.html`)

1. Top of page: "Free and open source" badge, title "Your Anki decks, always up to date."
   (end of the title in gradient), one sentence, buttons "Browse decks" and "Publish a deck".
2. **How it works** (learners): find a deck, paste its address into the Anki add-on,
   receive updates without losing your progress.
3. **Recent decks**: the real approved decks, the most recently updated (3 to 6), link
   "Whole catalog". If no deck is approved, the section invites publishing the first one.
4. **For authors**: "your deck lives in a GitHub repository", workflow excerpt, buttons
   "Publish a deck" and "The template".

The texts are written in French and in English; the starter's demo content is
replaced.

### Catalog (mockup `catalogue-et-deck.html`, top)

- Title, explanatory sentence, large search bar (the current search: name and
  description, ignoring accents and case), language filters as pills, **sort**: recently
  updated (default), name, number of cards.
- Grid of deck cards, each card clickable as a whole: icon or initial, name, short
  description, pills (languages, number of cards, relative update "2 d ago"), author.
- 20 per page with pagination, as today; polished empty state (no result, no deck).

### Deck page (same mockup, bottom)

- Breadcrumb, large icon or initial, name, author, license, relative update.
- Main column: **preview** as a carousel (one card at a time, front and back side by side,
  next/previous card), description, version history.
- Side column: **"Follow this deck in Anki"** block, the main action (one tab per
  edition, address in monospace font with a Copy button, instruction "Tools › DeckDock › Add", link
  "Install the add-on"); then "At a glance": cards, languages, license, **Source** (the deck's
  `homepage` field, shown if filled in).
- On mobile, the "Follow in Anki" block moves right under the deck header.
- The preview keeps the current isolation (sandboxed iframe, CSP of `/preview/`, no card script).
  During the discussion, the preview stayed empty in the tool's built-in browser
  (`ERR_BLOCKED_BY_CLIENT`, a block by the browser itself, the server responded correctly):
  the builder checks the rendering and the images in a real browser (Playwright's Chromium) and
  fixes it if the hub is at fault.

### Deck icon

- New **optional** field `icon` in the format: a single emoji, written by the author in
  `deckdock.yaml` (template) and present in `deck.json` (`deck.icon`). Backward-compatible addition to
  `deckdock/1`: non-strict consumers (add-on) already ignore it; the spec, the JSON schema and the
  strict validator accept it; the validator rejects anything that is not a single emoji
  grapheme.
- The hub stores the icon of the latest version received and shows it everywhere a deck appears.
- **Fallback** without an icon: a badge with the initial of the name, on a color chosen stably from
  the deck identifier, in a small palette readable in light as well as dark.

### Source link

- The template fills `homepage` with the address of its GitHub repository (the hub shows it as
  "Source"). The hub shows `homepage` only if it is an `https` URL.

### Sign-in and author area (mockup `espace-auteur.html`)

- Sign-in: centered card, e-mail field, "Get the link", note "the account is created on
  first sign-in". Same treatment for the "link sent" and "link expired" screens.
- Author area: sidebar (My decks, Account, Author guide); on mobile, tabs at the top.
- **My decks**: choosing the username on the first visit (unchanged in substance), list of decks with
  icon or initial, identifier, editions, latest version and status as a pill (Published, Pending,
  Hidden with reason), "+ New deck" button.
- **Deck detail**: as long as no version has been received, a **3-step guide** (secret
  `DECKDOCK_TOKEN`, variable `DECKDOCK_HUB_URL` with the hub address pre-filled and copyable, push to
  main; the first version waits for an administrator's approval), with a link to the full
  guide. After that: versions received, editions and their addresses, token (shown only once at
  creation, regenerate, revoke), removal of the deck. All existing features remain.

### Guide (new)

- A "Guide" section of the site, as **Markdown files in the hub repository**, in French and in
  English, formatted by the site (headings, callouts, code blocks with a Copy button, images,
  table of contents of the guide pages in a sidebar).
- Written for someone who has never coded. Pages:
  1. **How it works**: what a DeckDock deck is, why it lives in a repository, what
     learners receive, approval by an administrator.
  2. **Publishing with GitHub, step by step**: what GitHub is and why we use it; creating an
     account; creating your deck from the template ("Use this template"); editing your cards
     directly on the GitHub website without installing anything; creating the deck on the hub and adding the
     secret and the variable; following the publication in the Actions tab; fixing a
     validation error.
  3. **Publishing without GitHub (API)**: the token; the `deckdock publish` command; the raw HTTP call
     (`curl`, `POST /api/publish/<édition>`, tar.gz archive); the possible hub responses and their
     meaning (statuses and codes from step A).
  4. **The format in detail**: `deckdock.yaml` (including `icon` and `homepage`), editions, media,
     versions, what breaks compatibility.
- Screenshots of GitHub cannot be taken by the builder: they write steps that stand on their own
  as text and leave marked placeholders for the screenshots, which the
  owner will add.

### `deckdock publish` command

- New library command: `deckdock publish PATH --hub URL`, token read from
  `DECKDOCK_TOKEN`. Same behavior as the Action's `publish` step (https required except
  localhost, no redirect followed, hub messages escaped, `--max-bytes` limit, timeout, stop
  at the first failing edition, readable output and `--json`).

## Non-goals

- Uploading a deck from the browser (uploaded `.apkg` or `deck.json`): a separate project, later.
- Changing the publishing API, the validation rules, the quotas or the format beyond `icon`.
- Redoing the Payload admin (it keeps its theme; only its existing approval screens remain).
- Accounts, download statistics, ratings or comments on decks.

## Anti-goals

- A site that is pretty but slow or inaccessible: the Lighthouse budget and the existing accessibility
  tests stay green, in both themes, on mobile as well as desktop.
- Weakening the security of step A (CSP, preview isolation, `/d/` unchanged for the add-on).
- Breaking the Anki add-on: the addresses `/d/<pseudo>/<deck>/<édition>/` and their responses do not
  change, and a `deck.json` with `icon` stays readable by the current add-on.
- A guide that assumes the reader knows what a terminal, Git or YAML is without explaining it.

## Constraints

- The hub stays built on its copy of the starter (Next 16, Payload, shadcn/ui, Tailwind 4). The
  modified starter files are listed in the hub README, as today.
- Order of the work: (1) dark mode in `site-starter`; (2) `icon`, `deckdock publish` and
  the template's `homepage` in `deckdock` and `deckdock-template`, then re-vendoring of the library
  into the hub; (3) the hub redesign, which reuses the starter's theme mechanism.
- Bilingual fr/en everywhere, including the guide.
- No new dependency without a reason; shadcn components go through the CLI (`pnpm ui:add`).

## Approaches

- **Where the guide lives** — chosen: **Markdown files in the repository** (versioned, reviewed in pull
  requests, fixable by the community, consistent with "decks as code"). Rejected: pages in
  the Payload admin (editable without a deployment, but painful for code and screenshots, not
  versioned, closed to contributions).
- **Icon** — chosen: `icon` field in the format, written in the repository (versioned, reviewed). Rejected:
  emoji picker in the author area (the only deck data outside the repository).
- **Dark mode** — chosen: in the starter, reused by the hub. Rejected: only in the hub
  (every future site would redo it).
- **Building the redesign** — a shared foundation first (theme, header, footer,
  components: deck card, icon/initial, status pill, copyable address block, guide
  layout), then the pages rebuilt on top of it.

## Decisions made during the review (designer's calls, to be checked by the owner)

- **Rolling out `icon`**: the library moves to 0.3.0 and accepts `icon`; we move
  the Action's `v2` tag to that commit (as for `publish`); only after that does the template
  use `icon`. The template ships a sample icon (📚) that the author replaces; a migration
  note in the template README says existing copies have nothing to do.
- **The template's `homepage`**: the compiler fills it in CI from `GITHUB_SERVER_URL` and
  `GITHUB_REPOSITORY`; a value written in `deckdock.yaml` takes precedence. Nothing for the author to do.
- **Dark mode arriving in the hub**: no full `starter:update` (the starter has moved on
  with other work); the mechanism is copied by hand into the site files
  (`src/styles/**`, `src/site/**`, startup script in the layout), and the list of modified starter
  files is updated in the hub README. In the starter, the work starts from a
  branch off `main`.
- **Several editions**: the name, description and icon shown are those of the edition in the
  visitor's language, otherwise of the first edition; sorting by name follows the same rule. The hub counts
  **notes**, not generated cards: the interface says "notes" (not "cards") and the "size"
  sort takes the edition that has the most. The builder may add denormalized columns
  at the deck level (name, icon, number of notes) with a migration.
- **Home page texts** (decided by the owner): in the code, in fr and in en, like the
  guide; the Payload `site-content` globals (home) are no longer used by the hub. The legal pages
  stay in the admin (`legal-pages`).
- **The starter moves forward with the site** (decided by the owner): everything generic this work adds
  (behavior, not design) goes first into `site-starter`, then into the hub. Here,
  only dark mode is concerned.
- **Deployment test**: the string « Le site ouvre très bientôt » ("The site opens very soon") looked for on `/fr` by the smoke
  test is replaced by a text from the new home page.

## Left to the builder

- The detail of the tokens (shades, shadows, radii) in the spirit of the mockups, and the contrasts.
- The Markdown rendering library (without raw HTML in the content) and code highlighting.
- The structure of the guide and component files, the exact texts (in the tone of the mockups).
- The exact behavior of the carousel (keyboard, number of cards shown: up to 3 today).
- The fallback palette for initials and the exact validation of a "single emoji".
- Code sharing between `deckdock publish` and the Action's script.
