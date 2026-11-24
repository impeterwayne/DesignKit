---
name: icon-search
description: >-
  Search wide, compare multiple icon candidates and collections, and map implementation-ready
  vector icons via Iconify (`iconify` MCP and CLI fallback) for Figma, Web/React/Tailwind/HTML,
  Android/Compose, and iOS/SwiftUI. Use when choosing an icon set, scouting multiple icon
  options before implementation, auditing icon consistency, or fetching and validating
  standalone SVGs before falling back to custom AI icon generation.
argument-hint: "[concept or screen] [--prefix <set>] [--stack <target>]"
license: MIT
---

# Icon Search

**Search wide, implement cohesive.** Always search multiple metaphors, candidates, and
collections before choosing — never grab the first search hit blindly — then lock into one
cohesive icon set for final implementation.

## When to Use

- Scouting multiple UI icon options (navigation, actions, status, media, commerce, files) for
  a design spec, Figma frame, HTML deliverable, or app screen before committing.
- Benchmarking 2–3 candidate icon libraries for a new project or matching an existing repo's set.
- Auditing an existing screen or asset folder for mixed families, stroke drift, or raw emoji
  standing in for icons.
- Resolving exact `<prefix>:<icon>` IDs and fetching/validating standalone SVGs into
  `assets/icons/<name>.svg`.

Use `python .agents/skills/design/scripts/icon/generate.py` **only** for custom brand marks,
mascots, or domain metaphors not covered by Iconify.

---

## Step 1 — Check Baseline, or Benchmark 2–3 Candidate Sets First

Check what the workspace or target repo already uses before searching:

- Web / JS: `package.json` (`lucide-react`, `@tabler/icons-react`, `@heroicons/react`,
  `@phosphor-icons/react`, `@iconify/*`), existing imports
- Android / Kotlin: `build.gradle*` (`material-icons-*`), `res/drawable/ic_*.xml`
- iOS / Swift: `Package.swift` / `Podfile`, SF Symbols or asset catalog SVGs
- DesignKit: `assets/icons/`, `docs/**/design-spec.md`, `design-system/*/MASTER.md`

- **If a baseline set exists:** treat it as the primary set (still compare multiple metaphors
  and variants inside it for every slot).
- **If no icon set is locked yet:** benchmark **2–3 candidate sets** (e.g., `lucide,ph,tabler`
  or `material-symbols,mdi,mingcute`) against the screen's 3–5 hardest or most distinctive
  concepts before choosing the winning family.

**Never mix UI icon families on the same screen.** Once the winner is chosen, keep one UI
family throughout; only separate UI icons from brand marks (`simple-icons`, `logos`) or
country flags (`circle-flags`).

| Prefix | Style | Grid | License | Best For |
| :--- | :--- | :--- | :--- | :--- |
| `lucide` | 2px outline, rounded | 24×24 | ISC | Modern web/SaaS, React/Tailwind, clean UI |
| `tabler` | 2px outline (or filled) | 24×24 | MIT | Dashboards, dense toolbars, broad coverage |
| `ph` | 6 weights (regular/bold/fill/duotone) | 256×256 | MIT | Expressive mobile/web with weight hierarchy |
| `material-symbols` | Variable weight/grade/fill | 24×24 | Apache-2.0 | Android/Compose, Material 3, cross-platform |
| `mdi` | Material filled/outline | 24×24 | Apache-2.0 | Legacy Material, enterprise, home/IoT |
| `heroicons` | 1.5px outline / 20px solid | 24×24 / 20×20 | MIT | Tailwind UI, concise editorial web apps |
| `solar` | Bold/linear/broken/bold-duotone | 24×24 | CC-BY-4.0 | Rich consumer apps (requires attribution) |
| `simple-icons` | Monochrome brand marks | 24×24 | CC0-1.0 | Third-party product/auth/social logos |

See [references/icon-sets.md](references/icon-sets.md) for the full catalog, synonym
cheatsheet, and per-stack implementation recipes.

---

## Step 2 — Search Multiple Candidates per Slot (Never Take Hit #1 Blindly)

1. **Primary (`iconify` MCP):**
   - For each slot, search the primary keyword **plus 2–3 semantic synonyms/metaphors** with
     `search_icons(query, prefix="<set>", limit=15)` (or `limit=20`) to collect **3–5 candidate
     icons** before deciding (`settings` → `gear` / `cog` / `sliders`; `delete` → `trash` /
     `bin` / `remove`; `analytics` → `chart` / `bar-chart` / `trending-up`).
   - Inspect a set's styles, categories, and license with `get_icon_set(prefix)`.
   - Avoid `get_all_icon_sets` (200+ collections) unless choosing an uncommon set not in
     [references/icon-sets.md](references/icon-sets.md).
   - **Verify top finalists:** call `get_icon` / `get_icon_data` on the **top 2–3 finalists**
     per slot (checking silhouette, stroke/fill weight, `viewBox`, and optical clarity) before
     recommending or writing a spec. Never invent `<prefix>:<icon>` names from memory.

2. **CLI Fallback & Multi-Query / Multi-Set Comparison (`scripts/search_icons.py`):**
   Use when `iconify` MCP is unavailable, to compare multiple synonyms or candidate sets side
   by side, or to fetch and validate standalone SVGs via `api.iconify.design`:
   ```bash
   python3 .agents/skills/icon-search/scripts/search_icons.py search flame fire zap --prefix lucide --limit 15
   python3 .agents/skills/icon-search/scripts/search_icons.py search settings gear --prefixes lucide,ph,tabler --limit 24
   python3 .agents/skills/icon-search/scripts/search_icons.py info lucide
   python3 .agents/skills/icon-search/scripts/search_icons.py fetch lucide:settings -o assets/icons/settings.svg
   python3 .agents/skills/icon-search/scripts/search_icons.py check assets/icons/settings.svg
   ```

---

## Step 3 — Quality & Implementation Rubric + Shortlist

Evaluate candidates against all six gates, then shortlist **1 recommended pick + 1–2 verified
runner-up alternatives** per slot with a 1-line trade-off note before finalizing implementation:

1. **Family & Variant Cohesion:** Same `<prefix>` and matching variant suffix (`-outline`,
   `-fill`, `-duotone`) across sibling controls (e.g., active vs inactive tab items).
2. **Optical Legibility (16–24px):** Avoid ultra-thin or hyper-detailed icons below 20px;
   prefer clean silhouettes (`<= 20` SVG primitives) that stay crisp at 16px and 24px.
3. **Consistent Square `viewBox`:** Standardize on square grids (`0 0 24 24`, or the set's
   native square `viewBox`). Do not mix different grids without scaling rules.
4. **`currentColor` Themeability:** Standard UI icons should inherit `currentColor` rather
   than hardcoding `#000000` or `#FFFFFF` fills/strokes, unless deliberately multi-color.
5. **Commercial License Fit:** Prefer `MIT`, `Apache-2.0`, `ISC`, or `CC0-1.0`. Flag `CC-BY-4.0`
   (e.g., `solar`) or `GPL` when attribution or copyleft matters.
6. **Accessibility & RTL Flags:** Mark directional icons (`arrow-left`, `chevron-right`,
   `reply`, `send`) for RTL mirroring (`autoMirrored` on Android, `.flipsForRightToLeftLayoutDirection()`
   on iOS, `rtl:rotate-180` on Web) and pair standalone interactive icons with an accessible label.

---

## Step 4 — Lock & Implement Cohesively

Once the best icon per slot is chosen from the verified shortlist, implement from the single
chosen set:

- **DesignKit Spec (`docs/<topic>/design-spec.md` Section 5):**
  Record the chosen icon as `iconify: <prefix>:<icon>` with target path `assets/icons/<name>.svg`,
  and optionally note the runner-up ID in the Notes column.
- **Figma / HTML / React / Android / iOS snippets:**
  Follow the target-stack formatting in [references/icon-sets.md](references/icon-sets.md).
  Never use Unicode characters or emoji as UI icons.

---

## Step 5 — Custom Icon Fallback

Only when Iconify lacks an adequate metaphor (after synonym expansion across candidates) or the
spec explicitly requests bespoke brand/illustrative art, fall back to:

```bash
python3 .agents/skills/design/scripts/icon/generate.py --prompt "<description>" --style outlined
```

Record the gap honestly rather than forcing an off-metaphor stock icon.
