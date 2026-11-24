---
trigger: always_on
---

# DesignKit Workspace Rule: Boundaries, Tokens & Output

## 1. What this workspace is for — and the boundary that follows

DesignKit designs. It works in **Figma** through the `figma_mcp_design` MCP server, and it keeps
the specs, tokens, and generated source assets that the design is built from.

**It does not modify application code.** Not in this repo, not in a target repo, not "just this
one string". When a target repo is on the workspace (symlinked, or added with `--add-dir`), it is
a **read-only source of truth**: read the screens, the design system, the routes and the docs to
understand what exists today, then write your findings into DesignKit as a spec. A code change is
a recommendation in your report, never an edit.

The one exception is the kit's own skill scripts under `.agents/skills/**/scripts/`. That is
harness tooling and is ordinary work.

## 2. Tokens are the single source of truth
- `assets/design-tokens.json` holds the three-layer definition (primitive → semantic → component);
  `assets/design-tokens.css` is generated from it, never hand-edited:
  `node .agents/skills/design-system/scripts/generate-tokens.cjs --config assets/design-tokens.json -o assets/design-tokens.css`
- In Figma, tokens bind to **variables or styles** — `bind_variable_to_node`,
  `apply_style_to_node`. Where the document has neither yet, use the literal token value and
  report the variable that should be created. A colour that traces to nothing is drift.
- In HTML deliverables, every artifact imports `assets/design-tokens.css` and uses `var(--token)`
  exclusively. No raw hex, no raw `px` for spacing, no inline font stacks.
- A project-level design system persisted by `ui-ux-pro-max --persist` lives at
  `design-system/<project-slug>/MASTER.md`, with page deviations under `pages/`. Read MASTER.md
  before designing a page; never overwrite it without explicit authorisation.

## 3. Nothing ships unverified
| Deliverable | Gate |
| :--- | :--- |
| Figma nodes | `get_node` on every created/modified node: size, position, auto-layout resolved, text resize mode set. Report the node ids |
| HTML (slides, infographics, social, banners) | `python .agents/skills/design-system/scripts/html-token-validator.py <file>` → exit 0 |
| Source tree using tokens | `node .agents/skills/design-system/scripts/validate-tokens.cjs --dir <dir>` |
| Marketing / brand asset file | `node .agents/skills/brand/scripts/validate-asset.cjs <path>` |
| Brand palette drift | `node .agents/skills/brand/scripts/sync-brand-to-tokens.cjs` |

A bounds check or a validator run with its exit code recorded is evidence. A visual claim without
a render or a `get_node` is not.

## 4. Output layout
- **Figma** — the design itself. Report page name and node ids so the next run can find it.
- `docs/<topic>/design-spec.md` — the spec a build is executed from. Prose and tables, committed.
- `assets/icons|logos|images/` — Iconify-sourced and generated source assets, imported into Figma
- `assets/design-tokens.{json,css}` — token source and generated CSS
- `assets/designs/<type>/<name>-<yymmdd>.html` — HTML deliverables, when the artifact is a deck,
  banner, infographic or social image rather than app UI
- `output/` — crawler output only (`markdown/`, `media/`, exports). Never write a deliverable
  there; it is regenerated data.

## 5. Accessibility and craft floor
- Body text at AA contrast against its actual background, computed from the token values.
- One accent per composition carries emphasis; if everything is emphasised nothing is.
- Type scale and spacing come from the token scale — no off-scale one-offs to make a line fit.
- Reference-first: when the user names a style, search it
  (`python .agents/skills/ui-ux-pro-max/scripts/search.py "<style>"`) before inventing an
  interpretation of it.

## 6. MCP hygiene (Figma & Iconify)
- **Figma (`figma_mcp_design`):**
  - Never `get_document` on a real file. `search_nodes` and `get_node(depth=2)` instead.
  - Normalised RGB (0.0–1.0), converted carefully from hex.
  - Standard web or Google fonts, so they actually load.
  - No Unicode characters or emoji standing in for icons — vector shapes or a generated/Iconify asset.
  - Reparent children into an auto-layout parent; never stack coordinate offsets inside one.
- **Iconify (`iconify` & `skills/icon-search`):**
  - Prefer `iconify` MCP over custom SVG generation for standard UI icons; follow `skills/icon-search`
    (with `scripts/search_icons.py` as CLI fallback and local SVG validator).
  - Use one consistent icon set per design; scope `search_icons` with `prefix` and a small `limit`
    (e.g., 10–20), and avoid dumping `get_all_icon_sets` unless choosing a new set.

## 7. Secrets
Cookies under `cookies/` are secrets — never echo their contents, never commit new ones. API
keys used by a generator are read from the environment, never written into a file or a report.
