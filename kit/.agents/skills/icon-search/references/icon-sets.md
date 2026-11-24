# Icon Sets Catalog, Synonyms & Implementation Recipes

Reference companion for `icon-search`. Use this to pick a single cohesive Iconify
collection, expand search terms on misses, and format icons cleanly for the target stack.

---

## 1. Curated Iconify Collections

### General UI Sets (Pick ONE per project)

| Prefix | Collection Name | Style / Stroke | Native Grid | License | Approx. Size | Native Packages & Best Fit |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `lucide` | Lucide | 2px outline, round caps/joins | 24×24 | ISC | 1,500+ | `lucide-react`, `lucide-vue-next`, `lucide-static`. Best all-round default for SaaS, web apps, shadcn/Tailwind. |
| `tabler` | Tabler Icons | 2px outline + `-filled` variants | 24×24 | MIT | 5,500+ | `@tabler/icons-react`, `@tabler/icons`. Huge coverage for dashboards, analytics, admin tables, dev tools. |
| `ph` | Phosphor Icons | 6 weights (`-thin`, `-light`, regular, `-bold`, `-fill`, `-duotone`) | 256×256 | MIT | 9,000+ | `@phosphor-icons/react`, `phosphor-swift`. Best when active/inactive states need outline ↔ fill or duotone hierarchy. |
| `heroicons` | Heroicons | 1.5px outline (24), solid (24/20/16) | 24×24 / 20×20 | MIT | 300+ | `@heroicons/react`, `@heroicons/vue`. Crisp, minimal Tailwind ecosystem UI; smaller catalog. |
| `material-symbols` | Material Symbols | Rounded/Sharp/Outlined, weight & fill variants | 24×24 | Apache-2.0 | 3,000+ | Google Material Symbols (Compose `Icons.Rounded.*`, Web font/SVG). Best for Android, M3, cross-platform. |
| `mdi` | Material Design Icons | Classic Material filled & `-outline` | 24×24 | Apache-2.0 | 7,400+ | `@mdi/js`, `@mdi/react`. Deep coverage for enterprise, smart home/IoT, utility actions. |
| `solar` | Solar | Linear, Bold, Outline, Broken, Bold-Duotone | 24×24 | CC-BY-4.0 | 7,400+ | Expressive consumer mobile/fintech apps. **Requires attribution** (`CC-BY-4.0`) in product credits. |
| `mingcute` | MingCute Icon | `-line` / `-fill`, friendly rounded geometry | 24×24 | Apache-2.0 | 3,000+ | Friendly consumer, wellness, ed-tech, and mobile UI with clean line + fill pairs. |
| `ri` | Remix Icon | `-line` / `-fill`, neutral geometric | 24×24 | Apache-2.0 | 2,800+ | `remixicon`. Clean line/fill state pairs for editorial, CMS, and enterprise tools. |
| `pixelarticons` | Pixelarticons | Crisp 1px pixel grid | 24×24 | MIT | 480+ | Retro, gaming, neo-brutalist, and pixel-art themes. |

### Specialized Auxiliary Sets (Safe alongside one UI set)

| Prefix | Collection Name | Use Only For | Native Grid | License |
| :--- | :--- | :--- | :--- | :--- |
| `simple-icons` | Simple Icons | Monochrome brand, OAuth, social, and tech stack logos | 24×24 | CC0-1.0 |
| `logos` | SVG Logos | Multi-color brand/technology wordmarks & emblems | Varies | CC0-1.0 |
| `circle-flags` | Circle Flags | Country and language picker flags | 512×512 | MIT |

---

## 2. UI Concept → Synonym Expansion Cheatsheet

When `search_icons` returns too few or off-target matches, try these synonyms:

| UI Intent | Search Synonyms to Try |
| :--- | :--- |
| Settings / Preferences | `settings`, `gear`, `cog`, `sliders`, `adjustments`, `tune` |
| Delete / Remove | `trash`, `bin`, `delete`, `x`, `close`, `eraser` |
| Edit / Rename | `pencil`, `edit`, `pen`, `square-pen`, `write` |
| Search / Filter | `search`, `magnifying-glass`, `filter`, `funnel`, `sliders-horizontal` |
| Add / Create | `plus`, `add`, `circle-plus`, `square-plus`, `file-plus` |
| Profile / Account | `user`, `person`, `account`, `circle-user`, `badge` |
| Notifications / Alerts | `bell`, `notification`, `alert-triangle`, `warning`, `info`, `circle-alert` |
| Analytics / Progress | `bar-chart`, `chart`, `trending-up`, `activity`, `gauge`, `trophy` |
| Navigation / Back | `arrow-left`, `chevron-left`, `home`, `menu`, `bars`, `compass` |
| Save / Bookmark | `bookmark`, `save`, `floppy`, `heart`, `star`, `pin` |
| Share / Export | `share`, `upload`, `download`, `external-link`, `send`, `export` |
| Lock / Security | `lock`, `shield`, `key`, `eye`, `eye-off`, `fingerprint` |
| Streak / Energy / AI | `flame`, `fire`, `zap`, `bolt`, `sparkles`, `wand` |

---

## 3. Implementation Recipes by Stack

### A. DesignKit Spec (`docs/<topic>/design-spec.md` Section 5)

Record every verified icon so Stage 2 (`asset-generator`) and Stage 3 (`figma-builder`) can
consume it without guessing:

```markdown
| Asset Name | Kind | Target Path | Source | Notes |
| :--- | :--- | :--- | :--- | :--- |
| `ic-nav-home` | icon | `assets/icons/ic-nav-home.svg` | `iconify: lucide:home` | 24×24, `currentColor`, active uses fill variant or accent tint |
| `ic-action-back` | icon | `assets/icons/ic-action-back.svg` | `iconify: lucide:arrow-left` | 24×24, RTL-mirrored |
```

### B. Figma (`figma_mcp_design`)

- Stage 2 downloads standalone SVGs to `assets/icons/<name>.svg` using `iconify` MCP or
  `python3 .agents/skills/icon-search/scripts/search_icons.py fetch <prefix>:<icon> -o assets/icons/<name>.svg`.
- Never place Unicode characters or emoji (e.g. `⚙`, `🔍`, `←`) inside text nodes as icons.
- Bind icon fill/stroke color to the spec's semantic token variable (e.g. `icon/primary`,
  `icon/on-accent`) rather than leaving raw `#000000` unlinked.

### C. Web / HTML / CSS (DesignKit HTML Deliverables)

- Inline `<svg>` cleanly with `width="24" height="24"` (or token-driven CSS size), `fill="none"`,
  `stroke="currentColor"`, and `aria-hidden="true"` when paired with visible label text:
  ```html
  <button type="button" class="icon-btn" aria-label="Settings">
    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor"
         stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
      <!-- path from assets/icons/settings.svg -->
    </svg>
  </button>
  ```
- Color via CSS `color: var(--color-text-primary);` — never hardcode hex inside the SVG.

### D. React / Tailwind

- **Native package (preferred when installed in `package.json`):**
  - `lucide-react`: `import { Settings } from "lucide-react"; <Settings className="size-5 text-foreground" aria-hidden="true" />`
  - `@tabler/icons-react`: `import { IconSettings } from "@tabler/icons-react";`
- **Iconify React (`@iconify/react`):**
  - `import { Icon } from "@iconify/react"; <Icon icon="lucide:settings" className="size-5" aria-hidden="true" />`

### E. Android / Jetpack Compose

- **Material Symbols / Icons:** map to `Icons.Rounded.<Name>` or `Icons.Outlined.<Name>` if
  already in `material-icons-extended`.
- **Custom VectorDrawable (`res/drawable/ic_<name>.xml`):** import the validated
  `assets/icons/<name>.svg` in Android Studio Vector Asset or convert to `<vector>` with
  `android:viewportWidth="24" android:viewportHeight="24"` and `android:tint="?attr/colorOnSurface"`.
- Set `android:autoMirrored="true"` on directional icons (`arrow-left`, `chevron-right`, `reply`).
- Pass `contentDescription = stringResource(...)` for standalone buttons, or `null` when decorative.

### F. iOS / SwiftUI

- If native Apple UI uses SF Symbols, map the Iconify concept to its SF Symbol equivalent
  (e.g. `lucide:settings` → `gearshape`, `lucide:search` → `magnifyingglass`) and note the
  SF Symbol name alongside the Iconify ID for Figma parity.
- When using exported `assets/icons/<name>.svg` in an Asset Catalog (`.xcassets`), enable
  **Preserve Vector Data** and **Render As: Template Image**, or in SwiftUI apply
  `.renderingMode(.template).foregroundStyle(...)`.
- Apply `.flipsForRightToLeftLayoutDirection(true)` to directional icons.
