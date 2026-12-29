# DeckDock: MVP design

*November 24, 2026.*

## 1. Intent

Bring the efficiency of software development to Anki, and agentic development in particular: cards are code (YAML, generators, data), reviewed and produced with agents, built and published by GitHub CI. A **free and open central hub** lists the decks and distributes them. An **Anki add-on** applies updates automatically, with no apkg and no import dialog.

It is free, needs no subscription to share a deck, and publishes from CI. Review, roles and history come from Git and GitHub instead of being rebuilt.

**First user: the project owner himself**, with his existing decks. The MVP must first solve his real workflow:

| Deck | Repository | Current build |
|---|---|---|
| Wine, WSET 3 | `wine-theory-anki` | bilingual MCQ, basic and cloze in YAML |
| French geography | `anki-deck-french-geography` | generation rules applied to GeoJSON |
| Diving | `diving-anki` | YAML with its own schema |

All three produce apkg files today with genanki, and their GUIDs are stable (`genanki.guid_for(namespace, card_id, lang)`).

## 2. Goals, non-goals, anti-goals

**MVP goals (projects 1 to 3)**
- A **compiled deck JSON format**, versioned and specified by a JSON Schema: the contract between all the pieces.
- A **template repository** you clone with "Use this template": you write cards in simple YAML, and validation, build and publishing are automatic.
- A **hub** that receives the compiled decks pushed by CI (token in GitHub secrets), keeps the public directory and serves updates.
- An **Anki add-on** connected to the hub, which creates and updates notes directly from the JSON, preserves scheduling and never destroys a local change without warning.

**Non-goals (after the MVP, iteratively)**
- Change suggestions from Anki turned into PRs, reports turned into issues.
- Protected fields managed by the maintainer, optional tag groups, overlays, forks that track upstream.
- Publishing without GitHub (web upload, publishing from Anki), private decks, organizations.
- AI (search, review bot), statistics.
- Native mobile: updates reach phones through AnkiWeb sync, as is usual for Anki add-ons.

**Anti-goals (the project has failed if it comes to this, even if it "works")**
- Imposing a single source format, which would break generators like the geography one.
- Overwriting a user's local change without warning.
- Reinventing what GitHub gives for free: review, discussion, roles, history.
- Requiring an account just to subscribe to a public deck.
- Falling back into "download an apkg and go through the import dialog".

## 3. Overall architecture

```
 Deck repository (GitHub)                    DeckDock hub                     Anki (add-on)
 ───────────────────────                     ────────────                     ────────────────
 free-form sources (YAML, rules, data)
   └─ generator (the DeckDock builder
      or a homemade generator)
        └─ dist/<edition>/deck.json + media/
             └─ CI: deckdock push ──token──▶ publishing API
                                              version storage                ◀── sync
                                              public directory ───────────────▶ applied
                                                                                note by note
```

**Four pieces:**
0. **Spec** of the compiled format (`deckdock/1`) and its JSON Schema.
1. **`deckdock` tool** (Python CLI): `init`, `validate`, `build`, `check`, then `push` in project 2. The **GitHub Action** is a thin wrapper around this tool.
2. **Hub**: publishing API, directory, sync, site.
3. **Anki add-on** v2, which replaces the current Deck Manager (code in `anki-deckdock`, published on AnkiWeb under id 932198090).

**Delivery order:**
- **Project 1**: spec + tool + template repository. This is the subject of this document, detailed in section 5.
- **Project 2**: the hub v1.
- **Project 3**: the add-on v2.

Projects 2 and 3 will each have their own design, built on this contract.

## 4. Chosen approaches

### 4.1 What the hub receives

| Option | Summary | Verdict |
|---|---|---|
| **A. Deck compiled to JSON** | Each repository keeps its generator and produces a standard JSON. A simple reference YAML format is provided in the template repository | **Chosen.** It is the only option that keeps generators like the geography one intact while getting rid of the apkg |
| B. Universal YAML read by the hub | The simplest for a beginner | Rejected: kills the generators and becomes a bloated contraption |
| C. apkg as the exchange format | Compatible with what exists | Rejected: binary, keeps the import dialog |

The apkg is **not** produced, even during the transition.

### 4.2 Repository organization

| Option | Verdict |
|---|---|
| **A. `deckdock` monorepo + separate `deckdock-template` repository** | **Chosen.** A format change touches the spec, the builder, the hub and the add-on in a single commit. Shared code is easily bundled into the add-on, which cannot install pip dependencies. The template repository must be a full repository for the "Use this template" button, and it serves as an end-to-end test of what is published |
| B. One repository per piece | Rejected: cross-versioning unmanageable solo |
| C. A single repository with `deckdock init` instead of the template | Rejected as the only path, but `deckdock init` exists *in addition* |

Both repositories are created locally next to `anki-deckdock`:
- `~/Documents/projets-perso/deckdock`
- `~/Documents/projets-perso/deckdock-template`

The old `anki-deck-manager` repository will be archived with a link to the new one when the v2 add-on is published.

**Monorepo layout:**

```
deckdock/
  spec/          # deckdock/1 format: doc + JSON Schema + valid and invalid examples
  cli/           # "deckdock" Python package (models, validation, YAML builder, CLI)
  action/        # composite GitHub Action (action.yml) that calls the CLI
  hub/           # project 2
  addon/         # project 3 (migration of the anki-deckdock code)
  docs/          # specs, research, user docs
```

**Licenses per folder:**
- `spec/`, `cli/` and `action/`: MIT;
- `hub/` and `addon/`: AGPL-3.0-or-later;
- `deckdock-template`: MIT for the tooling, and example content under CC0.

## 5. Project 1 in detail: spec, tool and template repository

### 5.1 Compiled format `deckdock/1`

**One file per edition** (an edition = a language or a variant of the same deck), with its media next to it:

```
dist/
  fr/
    deck.json
    media/
      carte-bordeaux.png
  en/
    deck.json
    media/…
```

**Example `deck.json`:**

```json
{
  "format": "deckdock/1",
  "deck": {
    "id": "wine-theory",
    "edition": "fr",
    "name": "Théorie du vin (WSET 3)",
    "description": "Short Markdown",
    "language": "fr",
    "homepage": "https://github.com/…",
    "license": "CC-BY-SA-4.0",
    "version": "2026-11-24T10:12:00Z+3f2a9c1",
    "generator": "deckdock 0.1.0"
  },
  "notetypes": [
    {
      "id": "mcq",
      "name": "DeckDock QCM",
      "kind": "standard",
      "fields": ["Question", "Choix", "Explication"],
      "templates": [
        { "name": "Carte 1", "front": "<html…>", "back": "<html…>" }
      ],
      "css": "…"
    }
  ],
  "notes": [
    {
      "guid": "a1B2c3D4e5",
      "notetype": "mcq",
      "deck": "France::Bordeaux",
      "fields": { "Question": "<p>…</p>", "Choix": "…", "Explication": "…" },
      "tags": ["france", "bordeaux"]
    }
  ],
  "media": [
    { "filename": "carte-bordeaux.png", "sha256": "…", "size": 48213 }
  ]
}
```

**Format rules:**

- **Identity.**
  - `deck.id` is a slug chosen by the author, stable forever. The pair (`deck.id`, `deck.edition`) identifies an update stream. Global uniqueness (owner prefix, etc.) will be assigned by the hub in project 2.
  - `notes[].guid` is the Anki GUID: a non-empty string, unique in the file, **stable across versions**. It is the update key, and keeping it preserves scheduling.
  - `notetypes[].id` is a stable slug specific to the deck. The numeric Anki ids will be derived on the add-on side (project 3).
- **Fields.**
  - `fields` is an object whose keys are exactly the notetype's fields.
  - Values are **HTML**: Markdown and other sources are already rendered at build.
  - The order of the fields is that of `notetypes[].fields`.
- **Notetypes.**
  - `kind` is `standard` or `cloze`.
  - Templates use Anki syntax (`{{Champ}}`, `{{cloze:Texte}}`, `{{FrontSide}}`).
  - JS is allowed in templates, which the shuffled MCQ requires.
- **Subdecks.** `deck` is the path relative to the root deck, with `::` as the separator. It can be empty (`""`), which designates the root. The root's display name is `deck.name`.
- **Media.**
  - Every file referenced in a field, a template or the CSS must be listed in `media`, and every listed file must exist in `media/`.
  - Names are unique within the edition and have no path.
  - `sha256` is used for deduplication and verification.
- **Version.** `deck.version` is an opaque string generated by CI (ISO date + short commit sha). No manual tag. Sorting versions is the hub's business (order of receipt).
- **Compatibility.** `format` carries the major version. Adding an optional field stays in `deckdock/1`, a breaking change moves to `deckdock/2`. `deckdock check` rejects unknown keys at the first level of each object, to catch typos.
- **GUID uniqueness.** A GUID is unique **within a file**. The same GUID may appear in several editions of the same deck, like the diving deck, where a combined level reuses the notes of levels N2 and N3. In an Anki collection, a GUID is globally unique, so the add-on (project 3) will prevent subscribing to two editions that share GUIDs, or will offer to switch from one to the other.
- **Languages.** `deck.language` is a **list** of BCP-47 codes: `["fr"]`, or `["fr", "en"]` for a bilingual edition. `deck.edition` is a free slug (`fr`, `en`, `bilingual`, `n2`…).
- **Linking to what exists (`anki_id`).** `notetypes[].anki_id` and `deck.anki_id` are **optional** integers. When they are provided, the add-on reuses exactly that Anki notetype and root deck. This lets decks already installed by apkg (fixed genanki ids) be taken over without changing notetype. Without them, the add-on derives the ids deterministically. `notetypes[].name` and the field names must then stay identical to what exists.
- **Deck options.** `deck.options` is **optional** and contains a study preset (`new_per_day`, `reviews_per_day`; other keys may be added). The add-on applies it only on first installation and never overwrites it afterwards. This is needed for the diving deck, which currently ships a preset.
- **v1 limits.** 50,000 notes per edition, 10 MB per media file, 500 MB of media per edition. These numbers are initial safeguards, adjustable.

The spec lives in `spec/deckdock-1.md`, with `spec/deckdock-1.schema.json` (generated from the pydantic models in `cli/` and committed) and `spec/examples/`.

### 5.2 Simple YAML format (template repository)

**`deckdock.yaml` at the root:**

```yaml
# yaml-language-server: $schema=https://…/deckdock-source.schema.json
id: hello-deck
name:
  fr: Mon premier deck
  en: My first deck
description:
  fr: Un exemple.
  en: An example.
editions: [fr, en]        # a single language → editions: [fr]
license: CC0-1.0
```

**`cards/*.yaml`, one file per topic:**

```yaml
cards:
  - id: hello-001                 # permanent, kebab-case, never renamed
    type: basic                   # basic | reversed | cloze | mcq
    deck: Bases                   # optional subdeck, "A::B"
    tags: [exemple]
    fr: { front: "Bonjour ?", back: "**Hello**" }
    en: { front: "Hello?", back: "**Bonjour**" }

  - id: hello-002
    type: cloze
    fr: { text: "La capitale de la France est {{c1::Paris}}." }

  - id: hello-003
    type: mcq
    fr:
      question: "2 + 2 ?"
      choices:
        - { text: "3" }
        - { text: "4", correct: true }
      explanation: "Arithmétique."
```

**YAML format rules:**
- **Single-language edition.** Content blocks can be written directly without a language key (`front:` / `back:` at the card level).
- **Card missing from an edition.** A card with no block for a language is omitted from that edition (current behavior of the wine deck).
- **Content.**
  - Content is in **Markdown** (CommonMark, inline HTML allowed), rendered to HTML at build.
  - Images are written `![](media/fichier.png)` and are rewritten to the Anki file name.
- **GUID.** The GUID is derived deterministically from (`deckdock.yaml:id`, `card.id`, edition), with an algorithm documented in the YAML spec.
- **Drafts.** `status: draft` excludes a card from the build.
- **Provided notetypes.** These are the four DeckDock notetypes (basic, reversed, cloze, MCQ with shuffled choices), with a sober style, a dark mode and labels translated per edition.
- **Schema.** A JSON Schema of the source YAML (`deckdock-source.schema.json`) provides autocompletion and validation in the editor.

### 5.3 `deckdock` CLI

| Command | Role |
|---|---|
| `deckdock init [dossier]` | Generates a Hello World project identical to the template repository |
| `deckdock validate` | Validates the YAML sources: schema, unique and well-formed ids, media present, well-formed clozes, MCQs with exactly one correct answer. Messages with file:line |
| `deckdock build [--out dist]` | YAML to `dist/<édition>/deck.json` + `media/`. Deterministic build: same sources, same output (except `version`) |
| `deckdock check <dist>` | Validates any compiled deck against the spec, **whatever the generator**. This is the command that homemade generators (wine, geography, diving) call in their CI |
| `deckdock push` | Project 2: sends `dist/` to the hub with `DECKDOCK_TOKEN` |

- **Tech.** Python ≥ 3.13, `uv`, pydantic v2 (models, from which the JSON Schemas come), PyYAML, a Markdown library (builder's choice), pytest. Distribution: PyPI under the name `deckdock`, usable via `uvx deckdock`.
- **Reusable library.** The compiled-format models and `check` form a Python module that can be imported without heavy dependencies, so that a homemade generator can build the JSON with these models. The add-on (project 3) will bundle this same module.

### 5.4 `deckdock-template` repository

```
deckdock.yaml
cards/hello.yaml               # 3 cards: basic, cloze, MCQ, in FR and EN
media/hello.png
AGENTS.md (+ CLAUDE.md → link)  # how to add and review cards with an agent
CONTENT_GUIDELINES.md          # card quality rules
README.md                      # 3-step quick start, "Available on DeckDock" badge (later)
.github/
  workflows/deck.yml           # PR: validate + build + check + artifact; main: same + push (inactive until the hub exists)
  ISSUE_TEMPLATE/card-problem.yml
  PULL_REQUEST_TEMPLATE.md
.editorconfig
.pre-commit-config.yaml        # deckdock validate locally
```

- **Target journey.** "Use this template", edit `deckdock.yaml`, add cards, push. CI is green, and the JSON is available as an artifact. In project 2, adding the `DECKDOCK_TOKEN` secret is all it takes to publish.
- **Tool version.** The workflow uses a **pinned** version of the tool, via the Action `uses: NayanChauveau/deckdock/action@v1` which installs `deckdock`.

### 5.5 Migrating the existing decks (end of project 1)

The three generators **add** a `deckdock/1` output (built with the shared module's models) **next to** their genanki output, then run `deckdock check` in CI. They keep:
- their current GUIDs;
- their current notetypes, declared with `anki_id`;
- their root deck ids;
- the diving deck's options preset.

The apkg files and GitHub releases keep being published until the v2 add-on is released, so as not to cut off updates for current subscribers. genanki will be removed in project 3. This choice does not contradict the "no apkg" rule: the YAML builder and the template repository never produce one.

**Success criterion:** for each deck and each edition, a script compares the JSON to the current apkg. It must find the same GUIDs, the same notetype ids and names, the same field names and order, and the same root deck ids.

## 6. What is left to the builder

- Choice of Markdown library, internal package structure, lint and typing tools (ruff and basedpyright, as in the existing decks).
- Exact GUID derivation algorithm in the YAML builder, as long as it is deterministic, documented and produces Anki-compatible GUIDs.
- Visual design of the four notetypes.
- Exact content of `AGENTS.md` and `CONTENT_GUIDELINES.md` (one can start from those of the existing decks).
- Split of the monorepo CI workflows (triggered per changed folder).

## 7. Decisions by the design's author, to be checked while reading

1. One `deck.json` **per edition**, rather than a multi-language file.
2. Fields as **already rendered HTML** in the compiled format, with Markdown reserved for the source YAML.
3. Subdecks expressed by a **`::` path on each note**, rather than a separate tree.
4. **Version generated by CI** (date + sha), with no manual tag.
5. **Four card types** in the simple YAML: basic, reversed, cloze, MCQ.
6. Licenses: MIT for the spec, the tool and the Action, AGPL for the hub and the add-on, MIT/CC0 for the template repository.
7. GUID unique per file, and not across editions; `deck.language` is a list.
8. Optional `anki_id` on notetypes and the root deck, to take over decks already installed by apkg.
9. Optional `deck.options`, applied only on first installation.
10. The existing decks keep their apkg files alongside the JSON until the v2 add-on.
11. Hosting: personal GitHub account `NayanChauveau` (`NayanChauveau/deckdock`, `NayanChauveau/deckdock-template`). The name `deckdock` is free on PyPI.

---

## 8. Revision of November 24, 2026: the compiler belongs to the deck repository

**Nayan's decision, after the `v1` release.** The only central thing is the **`deck.json` format** (`deckdock/1`), versioned and evolvable. How to compile belongs to each deck repository. The template repository provides an **example compiler**, which everyone modifies freely, alone or with agents.

**What this changes:**

- **`deckdock` (monorepo)** now only contains:
  - the `deckdock/1` spec, the JSON Schema and the examples;
  - the stdlib-only Python library (`deckdock.format` with its checks and types, `deckdock.guid`, `deckdock.issues`);
  - the CLI reduced to `deckdock check` (plus `push` in project 2);
  - the Action reduced to `check`.

  `init`, `validate`, `build`, Markdown rendering, the notetypes and the scaffold leave the monorepo. The CLI no longer has any third-party dependency. This is a **`v2`** release of `deckdock`, and `v1` stays in place.
- **`deckdock-template`** becomes a full Python project:
  - the example compiler in `compiler/`: reading and validating the YAML with `fichier:ligne`, Markdown rendering, four notetypes, writing `dist/`;
  - its tests;
  - the docs for the example YAML format;
  - a CI that tests the compiler, compiles, runs `deckdock check` via the `@v2` Action, then publishes the artifact.

  The compiler depends on the `deckdock` library (installed from Git at the `v2` tag) for types, GUIDs and checking.
- **The `deckdock-1.md` spec** gains a section "Writing your own compiler". It sets the obligations there: stable GUIDs, permanent `deck.id`, editions and card ids, and `deckdock check` must pass.
- **Unchanged:** the format, the future hub and the future add-on.
