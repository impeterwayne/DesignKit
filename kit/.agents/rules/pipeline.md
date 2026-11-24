---
trigger: always_on
---

# Design Pipeline Rule: Figma is the medium, three stages, disjoint targets

DesignKit exists to **design in Figma** through the `figma_mcp_design` MCP server. The design
lives in Figma; this repo holds the specs, the tokens, and the generated source assets.

Production runs as three staged agents. Each has one job and hands the next a file, not a
conversation. Never collapse them into one dispatch — the stages have different tool needs and
different failure modes.

```
design-analyzer   read-only   brief / reference / existing Figma node  ->  docs/<topic>/design-spec.md
asset-generator   writes      iconify MCP + generators from spec       ->  assets/**  (icons, logos, imagery, tokens)
figma-builder     builds      the spec + tokens                        ->  Figma nodes (verified with get_node)
```

Stages 2 and 3 target disjoint things — repo files versus Figma nodes — so dispatch them in the
**same** `invoke_subagent` call. Stage 1 is always a barrier before them.

## Token and context economy — the rule that decides whether a run survives

`figma_mcp_design` can return more than any context can hold. Every read is surgical:

| Need | Call |
| :--- | :--- |
| Where the user is working | `get_selection`, `get_viewport` |
| A specific node's structure | `get_node(node_id, depth=2)`, widening one level at a time |
| Layout/style context, compact | `get_design_context(node_id)` |
| Find a component by name or type | `search_nodes(query, type)` |
| Page inventory / switching | `get_pages`, `navigate_to_page` |

**Never `get_document` on a real file.** A full tree dump is how a run dies halfway through a
layout with nothing to show. If you think you need the whole document, you need
`search_nodes` instead.

For `iconify` MCP, use `search_icons(query, prefix, limit)` with a small `limit` (10–20) and
`get_icon_set(set)` rather than dumping `get_all_icon_sets` (200+ collections). Use `icon-scout`
with `skills/icon-search` when scouting icons for implementation across Figma, Web, Android, or iOS.

## When a Figma URL or node-id appears

1. Do not guess at the design. Dispatch `design-analyzer` first.
2. Parse the file key and `node-id`. URLs encode the colon as `%3A` or `-`
   (`node-id=123%3A456`, `node-id=123-456`); convert to `123:456` for MCP queries.
3. The analyzer inspects surgically and writes `docs/<topic>/design-spec.md` — a spec file, not
   a summary in chat: node tree with layout mode, measured spacing and sizes, the type ramp,
   every colour mapped to a token or variable (or flagged as one to create), the asset list, and
   the states and variants observed.
4. Only then dispatch stages 2 and 3 against that path.

## When the source is a brief or a reference instead

Same shape, different stage-1 input: `design-analyzer` reads the brief, searches
`ui-ux-pro-max` for the named style, and writes the same spec file. The stage contract does not
change just because Figma is not the source. Figma is still the target.

## Building in Figma

`figma-builder` follows the five stages in `figma-design-workflow`: locate context, structure and
auto-layout, style and shape, **bind tokens to variables or styles**, then verify bounds with
`get_node`. Two of those are routinely skipped and both are load-bearing:

- **Token binding.** `bind_variable_to_node` / `apply_style_to_node` where the document has
  them. Where it does not, use the literal token value and report the variable that should
  exist. A colour that traces to nothing is drift with extra steps.
- **Bounds verification.** A frame that collapsed to zero height does not announce itself. Every
  created or modified node gets a `get_node` check, and the report carries the node ids —
  separating what was created from what already existed.
- **Placement measured, never guessed.** Before the first `create_frame`: read the parent's
  absolute box, read the siblings' boxes, then compute the free slot from the right-most sibling
  extent plus the gutter already in use. `get_viewport` says where the human is looking, not where
  the work belongs, and `(0, 0)` is never the answer. Inside an auto-layout parent `x/y` are
  ignored — order, `itemSpacing`, padding and alignment are the position. Afterwards, assert the
  new frame does not intersect any sibling.

## The spec is the contract

- A stage-2 or stage-3 worker that cannot find a value in the spec must report the gap, not
  invent the value.
- If the spec turns out wrong mid-build, fix the spec first, then rebuild from it. Patching the
  output and leaving the spec stale means the next run reproduces the bug.
