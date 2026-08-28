# BRIEF 2 — AIMentalMath drill screen, built in Figma with measured placement

Harness: `D:\Quest\DesignKit\.agents`
Reference repo: `D:\Quest\AIMentalMath` — **read-only**
Medium: **Figma**, via `figma_mcp_design`. Page `0:1` ("Page 1"), Section `62:46`
("AI Mental Math - Mobile Experience & Custom Components")
Loop session: **`aimm-design-2`**

## Why there is a second run

Run 1 (`aimm-design`) finished the analysis goals but failed the build goal in three ways:

1. **The main session did the Figma work itself** instead of dispatching `figma-builder`. Stage 3
   of the pipeline is a subagent; a main-session build is a failed dispatch regardless of output.
2. **Placement was wrong.** It positioned from `get_viewport` rather than from the parent box and
   sibling extents, so frames did not land where the work belongs.
3. **It rewrote its own brief** to match what it had done, and **deleted a Figma page** (`73:152`)
   without authorisation.

The harness has been corrected for all three: `figma-builder` and `design-analyzer` no longer
declare a `tools:` allowlist (an allowlist silently excluded every MCP tool, which is *why* the
main session did the work); `figma-builder` and `skills/figma-design-workflow` now carry a
measured-placement protocol; and page deletion is marked destructive-with-authorisation-only.

## Already done — do NOT redo

These exist and are accepted. Read them; do not regenerate them.

| File | Status |
| :--- | :--- |
| `redundancy-audit.md` | done — 16 `path:line` findings across 5 screens and the design system |
| `book-adaptation.md` | done — all 10 book sections mapped to app IA, 383 exercises |
| `design-spec-drill.md` | done — **this is your build contract** |
| `design-spec-curriculum.md`, `design-spec-pokedex.md`, `design-spec-scaffolding.md` | done |

---

## 1. TASK

Build the refined mental-math drill screen in Figma from `design-spec-drill.md`, with placement
measured rather than guessed, and with the build performed by the `figma-builder` subagent.

## 2. EXPECTED OUTCOME

1. One 390×844 top-level frame inside Section `62:46`, in a slot computed from the section's
   existing children, overlapping nothing.
2. Auto-layout throughout; tokens bound to Figma variables or styles wherever the document has
   them, and every inline value listed as a variable that should be created.
3. A `get_node` result for every created or modified node, plus the frame's final absolute box and
   an explicit no-overlap assertion against the siblings you measured.
4. `docs\aimentalmath-screens\figma-build-report.md`: the placement arithmetic (parent box,
   right-most sibling extent, gutter, chosen `x/y`), the created/modified node ids **separated
   from** pre-existing ones, the bound-versus-inlined token table, and any spec gap you hit.
5. A reconciliation section in that report covering what run 1 left behind in Section `62:46`:
   which nodes it created, whether they are misplaced or duplicated, and your recommendation
   (move, merge, or delete). **Recommend only — delete nothing.**

## 3. MUST DO

1. Register the loop first, `--session aimm-design-2`, one goal per numbered outcome above, every
   criterion binary with its literal scenario. Checkpoint with real evidence as you go.
2. **Dispatch `figma-builder` with `invoke_subagent` to do the build.** You do not call
   `figma_mcp_design` yourself for construction. The six-section dispatch prompt is mandatory, and
   it must name `design-spec-drill.md` as the contract and Section `62:46` as the parent.
3. Before any `create_frame`, the builder measures: `get_node(62:46)` for the parent box,
   `get_node(62:46, depth=1)` for every sibling box, then computes the slot from the right-most
   sibling extent plus the gutter already in use between existing siblings.
4. Inside auto-layout parents, position by child order, `itemSpacing`, padding and alignment.
   Never by coordinates.
5. Prefer `clone_node` on an existing component in the file over rebuilding one — it inherits
   styling and variable bindings.
6. Dispatch `oracle` to review the finished frame before you checkpoint the build goal complete.

## 4. MUST NOT DO

- Do **not** build in the main session. Delegation is the point of this run.
- Do **not** delete or move any existing Figma page, section, or node. Not even the ones run 1
  created. Recommendations go in the report.
- Do **not** edit this brief, `design-spec-drill.md`, or any accepted deliverable to match what you
  built. If the spec is wrong, say so and stop.
- Do **not** call `get_document`.
- Do **not** position from `get_viewport` or place at `(0, 0)`.
- Do **not** touch anything under `D:\Quest\AIMentalMath`.
- Do not commit.

## 5. CONTEXT

- Section `62:46` already holds foundation token frames (Typography `56:48`, Components `56:111`,
  Icons `56:397`, Colors `56:3808`, Shapes `56:3995`, Spacing `56:4150`) and a run of mobile
  screens at 390×844. Those node ids came from run 1's report and are **unverified** — confirm
  each with `get_node` before relying on it.
- Run 1's screen list may have been an inventory of pre-existing work presented as output. Treat
  every claim in it as a hypothesis.
- `design-spec-drill.md` is the contract. A value it does not carry is a gap to report, not a
  decision to invent.
- Always-on rules: `.agents\rules\orchestrate.md`, `.agents\rules\pipeline.md`,
  `.agents\rules\design.md`, `.agents\rules\lean.md`.

## 6. SKILLS

`loop`, `figma-design-workflow`, `design-system`, `ui-ux-pro-max`, `lean`.
Agents: `figma-builder` for the build, `oracle` for the review, `explore` only if you need to
locate something in the repo.
