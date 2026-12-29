# Hub interface redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give the public site of `deckdock-hub` a "clear and warm SaaS" interface, in light and dark, with shared navigation and a rebuilt home page, catalog, deck page, author space and guide, without touching the `/d/` service or the publish API.

**Architecture:** First take the theme mechanism (`src/core/ui/theme/`) and the server-rendered 404 from the starter, then lay a visual foundation (DeckDock tokens in `theme.css`, header/footer, shared components) and rebuild each page on top of it. The data changes little: the icon joins the versions' JSON `summary` (no migration), the catalog gains a sort. The guide is Markdown in the repository, rendered server-side.

**Tech Stack:** Next 16, React 19, Payload 3, Tailwind 4, shadcn/ui (CLI `pnpm ui:add`), node:test + Testing Library, Playwright + axe, Lighthouse.

**Spec:** `docs/superpowers/specs/2026-11-26-deckdock-hub-ux-redesign-design.md` (mockups: `docs/superpowers/specs/assets/2026-11-26-refonte-ux/*.html`).

**Working repository:** `/Users/nayanchauveau/Documents/projets-perso/deckdock-hub`, branch `feat/ux-redesign` created from an up-to-date `main`, into which `feat/vendor-0.3` (library 0.3.0) is merged first.

## Global Constraints

- Palette (spec): accent `#4f46e5` in light, `#6366f1` in dark; keyword gradient indigo → pink (`#4f46e5`→`#db2777` in light, `#818cf8`→`#f472b6` in dark); background `#fbfaff` / `#0f0e1a`; white cards with a soft shadow in light, thin border in dark; cards ~14 px radius, pill buttons; sans-serif font (system stack, no external font loading).
- Theme: default = system, ☀/☾ button (System → Light → Dark), choice remembered, no flash — mechanism taken **as is** from the starter (`src/core/ui/theme/*`, `ThemeScript` in `<head>`, `ThemeSync` in the layout); the hub only provides the palette.
- All public pages have the shared header and footer; FR · EN points to the same page in the other language.
- Bilingual fr/en everywhere (text, guide). The interface says "notes" (not "cards").
- No weakening of stage A: nonce CSP, preview isolation (`/preview/`, iframe `sandbox="allow-scripts"`, no card script), `/d/` and `/api/publish/` unchanged.
- WCAG 2.1 AA accessibility (axe with no violation) in light **and** dark, on desktop and at 390 px with no horizontal overflow; existing Lighthouse budget green.
- `homepage` is only displayed ("Source") if it is an `https` URL. The icon displayed is that of the edition in the visitor's language, otherwise of the first one; with no icon: the name's initial on a stable color derived from the deck identifier (palette readable in both themes).
- No new dependency without a reason written in the commit; shadcn components through `pnpm ui:add`.
- Respect `tests/architecture.test.ts` (the foundation does not import the modules).
- The hub's README keeps the list of modified starter files up to date.
- Local commits only after the owner's approval; no push without separate approval. Commits with the noreply address (already set).
- Fast loop: `pnpm test:unit` and `pnpm test --group=<group>`; `HUB_PYTHON=/opt/homebrew/bin/python3.14` locally for the real checker's tests.

## Review Focus

1. Deck whose edition in the visitor's language does not exist (deck only `en`, visitor `fr`): card, page and icon take the first edition, with no gap or empty text.
2. Long texts: 80-character deck name, single-line 2,000-character description, long handle, long edition address — nothing overflows at 390 px, in light as in dark.
3. Empty catalog, search with no result, pagination page beyond the last: polished empty states, no error.
4. Visitor signed in without a handle, signed in with a handle, not signed in, administrator: the header shows the right state (Sign in, handle menu) with no flash or hydration error.
5. Active maintenance (visitor blocked, admin signed in with banner) and 404 page: consistent header/footer, dark theme with no flash.

---

### Task 1: Branch base, theme and 404 from the starter

**Files:**
- Copy from `site-starter` (main `38f71fe` for the theme; local commit `e1a8f4d` of `fix/not-found-in-layout` for the 404): `src/core/ui/theme/{preference.ts,ThemeScript.tsx,ThemeToggle.tsx}`, `tests/theme.test.ts`, `tests/theme.ui.test.tsx`, `tests/theme-contrast.test.ts`, `src/core/i18n/messages.ts` (`theme` labels), the changes to `src/app/(frontend)/[locale]/layout.tsx`, `next.config.mjs` (`experimental.globalNotFound`), `global-not-found.tsx`, the `(legal)/` folder with its stubs, and the 404 tests.
- Delete: `src/app/(frontend)/[locale]/[...slug]/page.tsx` (replaced by the hub's `(legal)/legal-page.tsx`, which takes the current content of the hub's legal page, not the starter's).
- Read first: the note `~/Library/Application Support/Claude/side-session-notes/local_b04a039f-81c4-4654-980a-5abcac3589f9/404-server-render.md`.

- [ ] **Step 1:** `git switch -c feat/ux-redesign main && git merge --no-ff feat/vendor-0.3`.
- [ ] **Step 2: Tests first**: copy the starter's tests (theme, contrast, 404); `pnpm test:unit` — Expected: FAIL (modules missing; `.dark` missing from `theme.css`).
- [ ] **Step 3:** copy the mechanism and the 404; in `theme.css`, add a provisional `.dark` block (neutral values) so that the contrast test passes — the DeckDock palette comes in Task 2.
- [ ] **Step 4: Run** `pnpm test:unit` then `pnpm test --group=browser` — Expected: PASS; `/fr/page-inexistante` is no longer the error shell and is dark on load for a dark system.
- [ ] **Step 5: Commit** `feat: dark mode and server-rendered 404 from the starter`

### Task 2: DeckDock palette and typography

**Files:** Modify `src/styles/theme.css` (`:root` and `.dark` at the spec's values; `--radius` ~0.875rem; system fonts; card shadow), `src/styles/base.css` if needed; Delete from the public site the starter's editorial styles that became useless (`site.css`: hero, art, about) over the following tasks; Test `tests/theme-contrast.test.ts` (pairs of the DeckDock palette, including `primary-foreground` on `primary`, gradient text not required since it is decorative and doubled by the text).

- [ ] **Step 1:** add the expected values to the contrast test (`--primary` = `#4f46e5` in light, `#6366f1` in dark; `--background` = `#fbfaff` / `#0f0e1a`) — Expected: FAIL.
- [ ] **Step 2:** write the full palette (all color tokens in both blocks), additional tokens `--gradient-from`, `--gradient-to`, `--shadow-card`.
- [ ] **Step 3: Run** `pnpm test:unit` — Expected: PASS (AA contrasts in both themes).
- [ ] **Step 4: Commit** `feat(theme): DeckDock palette, light and dark`

### Task 3: Site shell (header, footer, states)

**Files:** Modify `src/site/SiteChrome.tsx` (redesign), `src/site/messages.ts` (DeckDock text: no more « Site d'exemple » ("Example site")); Create `src/site/PublicShell.tsx` (header + `<main>` + footer, `paths` prop for FR · EN); Modify all public pages to use it (`decks`, `d/...`, `compte/*`, `(legal)`, `not-found`, `error`, `MaintenancePage`); Test `tests/site-chrome.ui.test.tsx` (new), e2e.

**Interfaces:**
- Produces: `PublicShell({ locale, paths?, children })` (server); `SiteHeader({ locale, paths, viewer })` with `viewer: { signedIn: false } | { signedIn: true; handle: string | null }`; links Catalog `/{l}/decks`, Publish a deck `/{l}/guide/publier-avec-github` (or the en equivalent), Guide `/{l}/guide`, FR · EN selector, `ThemeToggle`, Sign in or handle menu (My decks, Account, Sign out); mobile menu (`aria-expanded` button, links in a column) below 768 px. The footer: "● DeckDock · open source", GitHub links (`NayanChauveau/deckdock`, `NayanChauveau/deckdock-hub`), Guide, legal notice, privacy.
- How the header knows the visitor: through an existing extension point of the accounts module (session) or a session read in `src/site`, without the foundation importing the modules.

- [ ] **Step 1: Write the failing tests**: rendering of `SiteHeader` signed out (« Connexion » ("Sign in") link), signed in without a handle (« Compte » ("Account") menu), with a handle ("demo" menu); FR · EN links to `paths`; e2e: all listed public pages have `header` and `footer`, a « Catalogue » ("Catalog") link leads to the catalog, axe light+dark with no violation, 390 px with no overflow, mobile menu openable with the keyboard.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement**.
- [ ] **Step 4: Run** `pnpm test:unit` and `pnpm test --group=browser` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(site): shared header and footer on every public page`

### Task 4: Shared components and deck icon

**Files:** Create `src/modules/decks/ui/components/{DeckIcon,DeckCard,StatusBadge,CopyField,Section}.tsx`; Modify `src/modules/decks/application/publish.ts` (the `summary` keeps `icon` when `deck.icon` is present), `domain/edition.ts` (`deckFacts` reads `icon`), `application/catalogue.ts` and `server.ts` (`CatalogueCard.icon`, `PublicEdition.icon`); Test `tests/decks.components.ui.test.tsx`, `tests/decks.publish.test.ts` (or the file that covers `publish`).

**Interfaces:**
- Produces: `DeckIcon({ icon?: string | null, name: string, deckId: string, size?: 'sm' | 'md' | 'lg' })` — emoji if present, otherwise initial (first grapheme of the name, uppercase) on `initialColor(deckId)`; `initialColor(deckId: string): string` (stable index into a palette of 8 tokens `--initial-1..8`, defined in light and dark in `theme.css`); `CopyField({ label, value, testId? })` (mono font, Copy button, `aria-live` announcement); `StatusBadge({ status: 'approved' | 'pending' | 'hidden' })`.

- [ ] **Step 1: Write the failing tests**: `initialColor` stable (same id → same color; different ids spread out); `DeckIcon` emoji vs initial ("é" for "écologie", emoji in the name ignored); publishing a `deck.json` with `icon` → `summary.icon`; catalog and `deckPage` return the `icon` of the edition in the visitor's language, otherwise of the first one (Review Focus 1).
- [ ] **Step 2–4:** FAIL → implement → `pnpm test:unit` PASS.
- [ ] **Step 5: Commit** `feat(decks): deck icon and shared components`

### Task 5: Home page in code

**Files:** Rewrite `src/app/(frontend)/[locale]/page.tsx` (the 4 blocks of the `accueil-structure.html` mockup); Create `src/site/home-content.ts` (fr/en text); the "Recent decks" section calls the catalog (3 to 6 most recent approved decks); Modify `site.config.json` (`contains` of the deployment test → a sentence from the new home page), `tests/test_site_config.py`, `tests/smoke_harness.py`, `tests/accounts.http.ts` if concerned; the Payload global `site-content` is no longer read by the home page (leave the collection in place, removing it is out of scope); home page SEO metadata in the code.

- [ ] **Step 1: Write the failing tests** (HTTP/e2e): `/fr` contains « Vos decks Anki, toujours à jour. » ("Your Anki decks, always up to date."), the 3 steps, the authors section with `NayanChauveau/deckdock/action@v0`; « Decks récents » ("Recent decks") shows an approved deck and not a pending deck; with no approved deck, the invitation to publish; `/en` in English.
- [ ] **Step 2–4:** FAIL → implement → PASS (`pnpm test --group=web,browser`).
- [ ] **Step 5: Commit** `feat(home): DeckDock home page`

### Task 6: Catalog

**Files:** Rewrite `src/modules/decks/ui/CataloguePage.tsx`; Modify `application/catalogue.ts` + `adapters/payload/catalogue-store.ts` (`sort` parameter: `'updated'` default | `'name'` | `'notes'`; `name` = name of the chosen edition, `notes` = maximum across editions; sort in SQL); messages; Test `tests/decks.catalogue.http.ts`, `tests/e2e/decks-catalogue.spec.ts`, unit test of `catalogue`.

- [ ] **Step 1: Write the failing tests**: `sort=name` orders by name, `sort=notes` by size, unknown value → `updated`; language pills = links (no button required), « Aucun deck trouvé » ("No deck found") state and page beyond the last (Review Focus 3); whole card clickable (a single link per card, accessible name = deck name); languages / notes / "… ago" pills; update the existing assertions (roles, `data-testid="catalogue-total"`).
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Commit** `feat(catalogue): search, language pills, sort and deck cards`

### Task 7: Deck page

**Files:** Rewrite `src/modules/decks/ui/DeckPage.tsx` (and `DeckNotFound.tsx`); Create `src/modules/decks/ui/PreviewCarousel.tsx` (client); Test `tests/decks.catalogue.http.ts`, `tests/e2e/decks-catalogue.spec.ts`.

- [ ] **Step 1: Write the failing tests**: header (icon, name, author, license, relative update time); « Suivre ce deck dans Anki » ("Follow this deck in Anki") block with one tab per edition (`?edition=` links), `CopyField` with `data-testid="address-<code>"`, « Installer le plugin » ("Install the add-on") link; « En bref » ("At a glance"): notes, languages, license, "Source" only if `homepage` is https (`http://…` and `javascript:` not displayed); carousel: one note at a time, front/back side by side, accessible previous/next buttons, iframes unchanged (`sandbox="allow-scripts"`, `src="/preview/..."`); on mobile the "Follow" block comes right after the deck header; history kept.
- [ ] **Step 2:** FAIL. **Step 3:** implement; check in Chromium (Playwright) that the preview cards and their images display (in the tool's built-in browser they were blocked client-side) and fix it if the hub is at fault.
- [ ] **Step 4:** PASS. **Step 5: Commit** `feat(deck-page): follow block, preview carousel and facts`

### Task 8: Sign-in, account and author space

**Files:** Modify `src/modules/accounts/ui/{SignInPage,SignInForm,AccountPage,AccountView,DeletedPage}.tsx` (centered card, "link sent" and "link expired" states); Create `src/modules/decks/ui/AuthorShell.tsx` (sidebar My decks / Account / Author guide; tabs below 768 px); Rewrite `AuthorDecksPage.tsx`, `AuthorDeckPage.tsx` (3-step guide as long as no version has been received, with `DECKDOCK_HUB_URL` prefilled = the hub's public URL and copyable; then versions, editions and addresses, token, removal); Test `tests/decks.ui.test.tsx`, `tests/accounts.ui.test.tsx`, `tests/e2e/decks-author.spec.ts`, `tests/e2e/accounts.spec.ts`.

- [ ] **Step 1: Write the failing tests**: list of decks with `DeckIcon`, identifier, editions, latest version and `StatusBadge` (reason shown for « Masqué » ("Hidden")); the 3-step guide only appears with no version received; all existing actions remain (handle, creation, regenerate/revoke the token, maintenance) — adapt the existing tests without losing any case.
- [ ] **Step 2–4:** FAIL → implement → PASS (`pnpm test:unit`, `--group=browser`).
- [ ] **Step 5: Commit** `feat(author): author space with sidebar and first-publish guide`

### Task 9: Guide

**Files:** Create `content/guide/{fr,en}/{comment-ca-marche|how-it-works,publier-avec-github|publish-with-github,publier-sans-github|publish-without-github,format}.md`; Create `src/site/guide/{load.ts,GuidePage.tsx,render.ts}` and the route `src/app/(frontend)/[locale]/guide/[[...slug]]/page.tsx`; sitemap; Test `tests/guide.test.ts`, `tests/e2e/guide.spec.ts`.

**Interfaces:**
- Produces: `guidePages(locale): { slug: string; title: string }[]` (table of contents order); `guidePage(locale, slug): { title: string; html: string; other: string } | null` (`other` = slug of the same page in the other language, for FR · EN); Markdown rendering **without raw HTML** (headings, lists, links, code with a Copy button, `> **Note**` callouts, images from `public/guide/`), headings with anchors.
- Rendering library: the builder's choice (justified in the commit), raw HTML disabled, external links `rel="noopener"`.

- [ ] **Step 1: Write the failing tests**: each page exists in fr and en, `other` points to the equivalent; a `<script>` or `<img onerror>` written in a test `.md` comes out escaped; unknown slug → 404; table of contents in order; the « Publier sans GitHub » ("Publish without GitHub") page contains `deckdock publish` and the `curl` example (`POST /api/publish/<edition>`); the « Publier avec GitHub » ("Publish with GitHub") page contains the screenshot placeholders marked `<!-- capture: ... -->` (not rendered).
- [ ] **Step 2:** FAIL. **Step 3:** write the content (for someone who has never coded: what GitHub is, "Use this template", editing a file on github.com, secret and variable, Actions tab, reading a check error; API: token, `deckdock publish`, `curl`, stage A responses and statuses; format: `deckdock.yaml` including `icon` and `homepage`, editions, media, versions, compatibility) and the rendering.
- [ ] **Step 4:** PASS. **Step 5: Commit** `feat(guide): author guide in fr and en`

### Task 10: Finishing touches, accessibility and documentation

**Files:** cross-cutting e2e; `README.md` (modified starter files, guide), the hub's `DESIGN_SYSTEM.md` (palette, components); cleanup of styles that became dead (`site.css`, `commerce.css` from the starter); Lighthouse budget.

- [ ] **Step 1: Write the failing tests**: axe WCAG 2.1 AA in light **and** dark on `/fr`, `/en`, `/fr/decks`, a deck page, `/fr/guide`, a guide page, `/fr/compte/connexion`, the author space (signed in), `/fr/mentions-legales`, `/fr/page-inexistante`; 390 px with no overflow on the same, with the long data of Review Focus 2; Review Focus 4 and 5 covered by one test each.
- [ ] **Step 2–3:** FAIL → fix.
- [ ] **Step 4: Run** `pnpm test` (all groups, including performance) — Expected: « Tous les tests sont passés » ("All tests passed").
- [ ] **Step 5: Commit** `test: accessibility and layout across the redesigned site; docs`
