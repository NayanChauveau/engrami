# Renaming DeckDock → Engrami (2026-11-30)

Owner's decision: an **in-depth** rename (brand and technical identifiers). Domain bought:
`engrami.app`. The repositories stay under the `NayanChauveau` account; no organization for now.
No real user apart from the owner: we may break test data, but **never** his Anki collection
or his local data (`.env`, dev database, Anki profile).

This table is the **contract** between the three repositories. Every session that renames sticks to it to the letter.

| Item | Before | After |
|---|---|---|
| Brand | DeckDock, "DeckDock Hub" | **Engrami** |
| Hub domain | `deckdock-hub.invalid` | `engrami.app` (root, https) |
| GitHub repositories (renamed **at the end**, with approval) | `deckdock`, `deckdock-hub`, `deckdock-template` | `engrami`, `engrami-hub`, `engrami-template` |
| Format | `deckdock/1` (`deckdock/2` in the texts) | `engrami/1` (`engrami/2`) |
| Spec | `spec/deckdock-1.md`, `spec/deckdock-1.schema.json` | `spec/engrami-1.md`, `spec/engrami-1.schema.json` |
| Python package and command | `deckdock` (`deckdock.format`, `deckdock.guid`, `deckdock` command) | `engrami` (`engrami.format`, `engrami.guid`, `engrami` command) |
| GitHub Action | `NayanChauveau/deckdock/action@v0` | `NayanChauveau/engrami/action@v0` (new tag `v0.4.0` + moving `v0` after the repository rename) |
| Environment variables | `DECKDOCK_TOKEN`, `DECKDOCK_HUB_URL`, `DECKDOCK_VERSION`, `DECKDOCK_PATH`, `DECKDOCK_MAX_BYTES`, `DECKDOCK_ADDON_SRC`, `DECKDOCK_REF`… | `ENGRAMI_*` (same suffix) |
| Publishing token | `ddk_…` | `enk_…` |
| Anki device token | `dda_…` | `ena_…` |
| Anki add-on: package | `deckdock_addon` | `engrami_addon` |
| Add-on: display name, menu | "DeckDock", Tools › DeckDock | "Engrami", Tools › Engrami |
| Add-on: collection config key | `deckdock` | `engrami` |
| Add-on: profile folder | `<profil>/deckdock/` | `<profil>/engrami/` |
| Add-on: version media files | `_deckdock_<deck>_<édition>.json` | `_engrami_<deck>_<édition>.json` |
| Hub: `site.config.json` | `deckdock-hub` everywhere (slug, logService, userAgent, `/srv/deckdock-hub`, `deckdock-hub-prod`, `ghcr.io/nayanchauveau/deckdock-hub`, volumes `deckdock-hub-prod-*`, database `deckdock_hub`, traefikName) | `engrami-hub` (and `engrami_hub` for the database); `displayName` `Engrami`; `domain` and `defaultHost` `engrami.app` |

## Compatibility (read the old, write the new)

- **Format**: the readers (`engrami check` validator, hub, add-on) accept `engrami/1` **and** the old
  `deckdock/1`; everything that writes produces `engrami/1`.
- **Environment variables** of the Action and the CLI: read `ENGRAMI_*`, then failing that `DECKDOCK_*`.
- **Add-on**: if the `engrami` key is missing, read `deckdock`; the first write goes into `engrami`, and
  the old key (synced by AnkiWeb) is left as is; the `deckdock` note type marker is
  recognized as `engrami`; the `deckdock-index/1` index stays accepted; move `<profil>/deckdock/` to `<profil>/engrami/` if it does not exist yet; read
  `_deckdock_*.json` if `_engrami_*.json` is missing, and only write the new name. Tested.
- **Tokens**: the hub only accepts the new prefixes (the dev tokens will be recreated).
- The `deck_manager` key of the old Deck Manager is **never** touched.

## What we do not rename

- **The GUID seed**: `card_guid` still derives from `"deckdock"`. Changing it would change all the GUIDs and
  make learners lose their progress. It is the only "deckdock" that must stay forever.

- The history: the dated plans and specs in `docs/superpowers/` and `docs/plans-agents/`, the commit messages.
  Only the living documents change (README, guides, AGENTS.md, spec, CONTRIBUTING, site texts).
- The paths of the local folders during the work (`~/Documents/projets-perso/deckdock*`).
