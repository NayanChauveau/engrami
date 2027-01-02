# Changelog

What changed in Engrami, newest first. The layout follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Sections follow the library versions
(the `v0.*` tags); the Anki add-on has its own numbers (`addon-v*` tags), given where it was
released.

Each line names the part it concerns:

- **Format**: the open `engrami/1` format and its specification.
- **CLI**: the `engrami` command and Python library.
- **Action**: the GitHub Action (`NayanChauveau/engrami/action@v0`).
- **Add-on**: the Engrami add-on for Anki ([AnkiWeb 33416300](https://ankiweb.net/shared/info/33416300)).

The site, [engrami.app](https://engrami.app), lives in
[engrami-hub](https://github.com/NayanChauveau/engrami-hub); the "Hub" notes list the changes
there that matter to users.

## [Unreleased]

### Added

- **Hub:** Audience measurement: the journey from a deck page to a connected Anki (follow
  clicked, deck followed, add-on opened, Anki connected) and deck creation are counted in Umami
  as bare events, with no cookie and no personal data.
  ([hub #55](https://github.com/NayanChauveau/engrami-hub/pull/55))
- **Hub:** Following a first deck takes fewer steps: from "Follow in Anki", the deck page guides
  the account, the add-on (its code to copy) and connecting Anki as three checked steps; the
  deck is followed as soon as the learner signs in and reaches Anki at its first sync.
  ([hub #56](https://github.com/NayanChauveau/engrami-hub/pull/56))
- **Hub:** The Engrami-specific code of the site (the decks module, its pages and texts, the
  guide) is open source under AGPL-3.0-or-later; the files from the private site kit stay all
  rights reserved. ([hub #57](https://github.com/NayanChauveau/engrami-hub/pull/57))

### Security

- **Hub:** The site's dependencies are updated for two published flaws, in js-yaml
  (CVE-2026-162278) and ws (CVE-2026-162250 to 162253). Sessions no longer keep the visitor's
  IP address, and the addresses already stored are erased.
  ([hub #58](https://github.com/NayanChauveau/engrami-hub/pull/58))

## [0.7.0] - 2026-12-30

### Added

- **CLI, Action:** Publishing uses a GitHub OIDC token when the repository is linked on Engrami
  and the publish job grants `id-token: write`: the hub records the deck's versions as verified
  from that repository, and no secret is needed. `ENGRAMI_TOKEN` stays as a fallback. A new
  `deck` input (`<handle>/<deck-id>`) settles a repository linked to several decks.
  ([#22](https://github.com/NayanChauveau/engrami/pull/22))

### Changed

- **CLI, Action:** The publishing guide and the Action's README now start from "link the
  repository" instead of a token, and explain verified publishing: what the hub checks, branch
  protection, the `deck` input and publishing without GitHub Actions with a token created on demand.
  ([#22](https://github.com/NayanChauveau/engrami/pull/22))

### Hub (engrami.app)

- Suggest a fix: on the page of a deck whose author linked its GitHub repository, a
  signed-in learner finds a card by its question, proposes a correction to one field, and the
  author receives it as an issue in the deck's repository.
  ([hub #46](https://github.com/NayanChauveau/engrami-hub/pull/46),
  [#48](https://github.com/NayanChauveau/engrami-hub/pull/48),
  [#50](https://github.com/NayanChauveau/engrami-hub/pull/50),
  [#51](https://github.com/NayanChauveau/engrami-hub/pull/51),
  [#52](https://github.com/NayanChauveau/engrami-hub/pull/52),
  [#53](https://github.com/NayanChauveau/engrami-hub/pull/53))
- Verified publishing: authors link a deck to its repository from their author space;
  versions published by that repository's GitHub Actions show "Verified source" and the commit on
  the deck's page. Unlinked decks no longer show "Source" and "Issues".
  ([hub #54](https://github.com/NayanChauveau/engrami-hub/pull/54))
- The guide's "Publish with GitHub" now has authors edit their deck locally, with an AI
  coding agent or an editor such as VS Code.
  ([hub #49](https://github.com/NayanChauveau/engrami-hub/pull/49))

## Add-on 1.3.2 - 2026-12-29

Add-on only; the library stays at 0.6.0.

- **Add-on:** Importing a release with CrowdAnki no longer splits a deck you follow on Engrami in
  two (a second "<name>_2" deck holding the imported cards). The deck Engrami installs now carries
  the deck's CrowdAnki identifier, so CrowdAnki imports into it; a deck installed before gets it at
  its next update. Sub-decks keep splitting: the format carries no identifier for them.
- **Add-on:** On macOS, the window that sums up an update no longer hangs below the Engrami window
  with its buttons outside it: it now fits inside the Engrami window.

## Add-on 1.3.1 - 2026-12-28

Add-on only; the library stays at 0.6.0.

- **Add-on:** A deck you follow on Engrami keeps receiving updates after you import one of its
  releases with CrowdAnki. CrowdAnki moves the notes to a note type of its own; Engrami now follows
  them there, with their review history, instead of leaving them aside as "modified by you". New
  notes go to that note type too, so a later CrowdAnki import has nothing to move.
  ([#19](https://github.com/NayanChauveau/engrami/pull/19))

## Add-on 1.3.0 - 2026-12-27

Add-on only; the library stays at 0.6.0.


- **Add-on:** Decks you installed with CrowdAnki or Brain Brew are taken over in place when you
  follow the same deck on Engrami: no duplicates, review history kept, and the next updates arrive
  as usual. Notes you changed locally are left aside. ([#14](https://github.com/NayanChauveau/engrami/pull/14))
- **Add-on:** Following one language of a multi-language CrowdAnki deck no longer rewrites a
  notetype that holds another language: a notetype is taken over only if it already holds notes of
  that edition. ([#16](https://github.com/NayanChauveau/engrami/pull/16))

## [0.6.0] - 2026-12-27

### Changed

- **CLI, Action:** Publishing sends each media file only once. Files the hub already holds for the
  author are not uploaded again, even when several editions or decks share them, so image-heavy
  decks with many languages now fit. Older hubs still receive full archives.
  ([#15](https://github.com/NayanChauveau/engrami/pull/15))
- **CLI, Action:** When the hub is busy, publishing waits and retries instead of failing, and the
  log says how many media files were listed and uploaded.

### Hub (engrami.app)

- Media are stored once per author, even when several decks or languages share them, so image-heavy decks fit.
  ([hub #34](https://github.com/NayanChauveau/engrami-hub/pull/34))
- New design across the site: home page, catalogue, deck pages, author space, account, sign-in
  and guide. ([hub #31–#39](https://github.com/NayanChauveau/engrami-hub/pulls?q=is%3Apr+is%3Amerged+%22design+lot%22))

## [0.5.0] - 2026-12-26

### Added

- **Format:** Optional `crowdanki_uuid` on the deck and on each notetype, so a compiler can keep
  the identifiers CrowdAnki and Brain Brew use. Readers that do not know the key ignore it.
  ([#14](https://github.com/NayanChauveau/engrami/pull/14))

### Hub (engrami.app), 2 – 26 December

- Reviews: people who follow a deck can rate it from 1 to 5 and leave a comment; the author can
  answer. ([hub #15](https://github.com/NayanChauveau/engrami-hub/pull/15))
- Follower counts on decks, and statistics for authors (installs, updates, a 12-week chart). No
  IP address or account is stored with the counts.
  ([hub #18](https://github.com/NayanChauveau/engrami-hub/pull/18))
- Sign in with Google, besides the e-mail link. ([hub #20](https://github.com/NayanChauveau/engrami-hub/pull/20))
- The card preview fits each card's height and shows a placeholder for external images, sound and
  video. ([hub #17](https://github.com/NayanChauveau/engrami-hub/pull/17))
- Catalogue with tags: authors tag their decks, followers can propose tags, each tag has its own
  page; filters by tag, language and size, several sorts and full-text search that tolerates typos.
  ([hub #22](https://github.com/NayanChauveau/engrami-hub/pull/22),
  [#30](https://github.com/NayanChauveau/engrami-hub/pull/30))
- Decks stay available when their author deletes their account.
  ([hub #16](https://github.com/NayanChauveau/engrami-hub/pull/16))
- Audience measurement with a self-hosted Umami: no cookie, IP not stored, Do Not Track respected,
  never on account pages. ([hub #24](https://github.com/NayanChauveau/engrami-hub/pull/24))

## Add-on 1.2.0 - 2026-12-25

- **Add-on:** Each deck download says what it is for (install, update, check), so authors can see
  how their decks are used. Nothing else is sent. ([#12](https://github.com/NayanChauveau/engrami/pull/12))

## [0.4.2] - 2026-11-30

### Fixed

- **Action:** The checker runs with Python 3.13 even when the deck's workflow pins an older Python.
  ([#7](https://github.com/NayanChauveau/engrami/pull/7))

## [0.4.1] - 2026-11-30

### Fixed

- **Format, CLI:** In-document references such as `url(#arrow)` in an inline SVG are no longer
  taken for missing media, so decks with diagrams pass the check.
  ([#6](https://github.com/NayanChauveau/engrami/pull/6))

## [0.4.0] - 2026-11-30

### Changed

- **All parts:** DeckDock is now Engrami: the format is `engrami/1`, the command `engrami`, the
  Action `NayanChauveau/engrami/action@v0`. Decks and settings written with the old names are
  still read, and card identities are unchanged, so learners keep their review history.
  ([#5](https://github.com/NayanChauveau/engrami/pull/5))

### Add-on 1.0.0 to 1.1.0 - 2026-11-30

- **Add-on 1.0.0:** First release on AnkiWeb (code 33416300), pointing to engrami.app.
  ([#9](https://github.com/NayanChauveau/engrami/pull/9))
- **Add-on 1.0.0:** Connect Anki to your engrami.app account with a short code: no password typed
  in Anki. ([#3](https://github.com/NayanChauveau/engrami/pull/3))
- **Add-on 1.0.0:** Decks you follow on engrami.app install themselves in Anki; unfollowing on the
  site stops the updates and keeps your cards; removing a deck in Anki unfollows it.
  ([#4](https://github.com/NayanChauveau/engrami/pull/4))
- **Add-on 1.0.0:** Versions are shown as readable dates. ([#8](https://github.com/NayanChauveau/engrami/pull/8))
- **Add-on 1.0.1:** Fixes the start-up failure when installed from AnkiWeb.
  ([#10](https://github.com/NayanChauveau/engrami/pull/10))
- **Add-on 1.1.0:** Only notes changed both by you and by the author are reported. For each, you
  can compare both versions side by side and choose: decide later (the default), keep yours, take
  the new one (review history kept), or keep yours and never be asked again. A note only you changed
  stays yours. ([#11](https://github.com/NayanChauveau/engrami/pull/11))

### Hub (engrami.app), 30 November – 2 December

- The site moves to engrami.app. ([hub #5](https://github.com/NayanChauveau/engrami-hub/pull/5))
- "Follow in Anki" on each deck page, a "My followed decks" page and a list of connected
  Ankis. ([hub #3](https://github.com/NayanChauveau/engrami-hub/pull/3),
  [#4](https://github.com/NayanChauveau/engrami-hub/pull/4))
- A learner guide, "Using Engrami", and clearer follow steps on the deck page.
  ([hub #10](https://github.com/NayanChauveau/engrami-hub/pull/10))

## [0.3.0] - 2026-11-26

### Added

- **Format:** Optional `deck.icon`, a single emoji shown with the deck.
  ([#2](https://github.com/NayanChauveau/engrami/pull/2))
- **CLI:** `engrami publish` publishes a deck to the hub from anywhere, without GitHub Actions.
  ([#2](https://github.com/NayanChauveau/engrami/pull/2))
- **Action:** `command: publish` publishes each edition to the hub from CI.
  ([#1](https://github.com/NayanChauveau/engrami/pull/1))
- **CLI:** `check --json` for tools, `--non-strict` mode, and `compat`, which tells whether a
  notetype change is safe for people who already have the deck.
  ([#1](https://github.com/NayanChauveau/engrami/pull/1))

### Hub (engrami.app), 25 – 27 November

- First version of the site: a catalogue with search and a language filter, a page per deck with
  its editions and a card preview, and an author space with publish tokens.
  ([hub #1](https://github.com/NayanChauveau/engrami-hub/pull/1))
- Light and dark themes, French and English, and an author guide.
  ([hub #2](https://github.com/NayanChauveau/engrami-hub/pull/2))

## [0.2.0] - 2026-11-24

### Changed

- **CLI:** The library keeps only the format, the checker and the shared code, with no
  dependencies. Compiling YAML into a deck moved to
  [engrami-template](https://github.com/NayanChauveau/engrami-template), which any deck repository
  can copy and change.
- **Format:** The specification explains how to write your own compiler.
- **Action:** The Action checks compiled decks; building is done by the deck repository.

### Add-on 0.1.0 (not published)

- **Add-on:** Follow a deck by its address. Each new version is applied note by note: changed notes
  are updated in place, new ones added, review history kept, and the whole update is one undo
  step. A summary lists what will change, and notes you edited yourself are set aside, never
  overwritten.

## [0.1.0] - 2026-11-24

### Added

- **Format:** First version of the open format (then `deckdock/1`): specification, JSON Schema and
  examples. Stable card identifiers, so a note keeps its review history across versions.
- **CLI:** A checker for compiled decks, and a first YAML compiler.
- **Action:** A GitHub Action that validates, builds or checks a deck in CI.

[Unreleased]: https://github.com/NayanChauveau/engrami/compare/v0.7.0...HEAD
[0.7.0]: https://github.com/NayanChauveau/engrami/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/NayanChauveau/engrami/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/NayanChauveau/engrami/compare/v0.4.2...v0.5.0
[0.4.2]: https://github.com/NayanChauveau/engrami/compare/v0.4.1...v0.4.2
[0.4.1]: https://github.com/NayanChauveau/engrami/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/NayanChauveau/engrami/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/NayanChauveau/engrami/releases/tag/v0.3.0
