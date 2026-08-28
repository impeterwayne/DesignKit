---
name: figma-design-workflow
description: >-
  High-efficiency workflow for inspecting, building, and modifying Figma designs using Figma MCP tools.
  Combines surgical node traversal, auto-layout construction, design token binding from UI/UX Pro Max, and layout validation.
---

# Figma MCP Design Workflow

Use this skill when inspecting, modifying, or creating UI layouts, components, design tokens, and interactions in Figma via Figma MCP tools.

---

## 1. Token & Context Economy (Avoid Token Waste)

- **NEVER fetch the entire document tree** with `get_document` on large files.
- **Surgical Inspection:**
  - `get_selection`: Find what the user currently has selected in Figma.
  - `get_viewport`: Locate the user's current canvas viewport to position new frames nearby.
  - `get_node(node_id, depth=2)`: Query only the target node and its immediate children.
  - `search_nodes(query, type)`: Locate specific components (e.g., buttons, header, card) by name or type.
  - `get_design_context(node_id)`: Retrieve layout, constraints, and styling context in a compact format.

---

## 2. Standard Execution Pipeline

Follow this 5-stage pipeline for reliable, deterministic Figma MCP operations:

```
[1. Locate Context] ──► [2. Structure & Auto-Layout] ──► [3. Style & Shape] ──► [4. Token Binding] ──► [5. Validation]
```

### Stage 1: Context & Positioning
1. Identify the target parent (page, section, or frame) and verify the page with `get_pages`,
   switching via `navigate_to_page` if needed.
2. **Measure, do not guess, the placement:**
   - `get_node(parent)` → record the parent's absolute box `x, y, width, height`.
   - `get_node(parent, depth=1)` → record every sibling's box. These are the occupied rectangles.
   - Compute the free slot: for a row of screens, `x = max(sibling.x + sibling.width) + GUTTER` at
     the row's shared `y`. Measure the gutter already used between siblings; do not invent one.
     With no siblings, use the parent's padding.
3. `get_viewport` / `get_selection` tell you where the *human is looking* or what they have
   selected. That is useful context, **not** a placement decision. Never derive `(x, y)` from the
   viewport, and never place at `(0, 0)`.
4. Remember that `x/y` only apply to a node placed directly on a page or section. **Inside an
   auto-layout parent, coordinates are ignored** — child order, `itemSpacing`, padding and
   alignment are the position.

### Stage 2: Structure & Auto-Layout
1. **Container Frame:** Create parent container using `create_frame(name, x, y, width, height)`.
2. **Auto-Layout Configuration:**
   - Call `set_auto_layout` with:
     - `layoutMode`: `"HORIZONTAL"` | `"VERTICAL"` | `"NONE"`
     - `paddingTop`, `paddingBottom`, `paddingLeft`, `paddingRight`
     - `itemSpacing` (gap between elements)
     - `primaryAxisAlignItems`: `"MIN"` | `"CENTER"` | `"MAX"` | `"SPACE_BETWEEN"`
     - `counterAxisAlignItems`: `"MIN"` | `"CENTER"` | `"MAX"`
     - `layoutWrap`: `"NO_WRAP"` | `"WRAP"`
3. **Child Elements & Nesting:**
   - Create child elements (`create_rectangle`, `create_ellipse`, `create_text`, `create_frame`).
   - Use `reparent_nodes(node_ids, new_parent_id)` to place children inside their auto-layout parents.

### Stage 3: Visual Styling & Typography
1. **Fills & Colors:** Use `set_fills` with RGB/RGBA normalized values `(0.0 - 1.0)`.
2. **Strokes & Borders:** Use `set_strokes` with weight, color, and alignment.
3. **Corner Radius:**
   - Cards/Panels: 8px - 16px.
   - Pills/Badges/Circular Buttons: `cornerRadius = 999` or `size / 2`.
4. **Typography:**
   - Call `create_text(text, x, y, options)`.
   - Set font family, weight, and size consistent with the typography scale.

### Stage 4: Design System & Token Binding (UI/UX Pro Max Integration)
1. Query design tokens from `ui-ux-pro-max` (or local `foundation_tokens.json`):
   ```bash
   python .agents/skills/ui-ux-pro-max/scripts/search.py "<product/domain>" --design-system
   ```
2. Bind semantic variables or styles where available in the Figma document:
   - `bind_variable_to_node(node_id, variable_id, field)`
   - `apply_style_to_node(node_id, style_id, style_type)`

### Stage 5: Bounds & Visual Verification
1. Inspect modified nodes using `get_node(node_id)` to confirm sizing, positioning, and auto-layout bounds.
2. Ensure text nodes have appropriate resizing behavior (`"AUTO_WIDTH"`, `"AUTO_HEIGHT"`, or `"FIXED"`).
3. Read the new top-level frame's absolute box and assert it does **not** intersect any sibling
   rectangle recorded in Stage 1. Overlap is a failure — move the frame and re-verify.
4. Report node ids, separating what you **created or modified** from what already existed. Listing
   pre-existing nodes as your own output is a false report.

---

## 3. Common Component Recipes

### A. Circular Button (e.g. Numeric Keypad, Action Button)
- **Geometry:** Width == Height (e.g. 64x64 or 72x72).
- **Corner Radius:** `cornerRadius = width / 2` or `999`.
- **Auto-Layout:**
  - `layoutMode: "HORIZONTAL"`
  - `primaryAxisAlignItems: "CENTER"`
  - `counterAxisAlignItems: "CENTER"`
- **Content:** Centered text or vector icon.

### B. Responsive Card / Bento Grid
- **Geometry:** Full width with responsive constraints (`layoutAlign: "STRETCH"`).
- **Padding:** 16px - 24px consistent padding.
- **Corner Radius:** 12px - 20px with subtle border stroke (`#E2E8F0` or dark equivalent).
- **Shadow:** Elevation 1 or 2 soft drop shadow.

### C. Numeric Keypad Grid (e.g., Mental Math Calculator)
- **Container:** Vertical Auto-Layout with 12px - 16px gap.
- **Rows (4 rows):** Horizontal Auto-Layout frames with `primaryAxisAlignItems: "CENTER"`, `itemSpacing: 12px`.
- **Row 1:** [1] [2] [3]
- **Row 2:** [4] [5] [6]
- **Row 3:** [7] [8] [9]
- **Row 4:** [Clear] [0] [Submit/Delete]
- **Buttons:** Circular or uniform rounded squircle frames with centered typography.

---

## 3b. Tools observed on this server beyond the recipes above

Confirmed live against `figma_mcp_design` on 2026-08-28, in addition to the tools named above:

| Tool | Use |
| :--- | :--- |
| `set_corner_radius(node_id, radius)` | radius as its own call, rather than a `create_frame` option |
| `set_effects(node_id, effects)` | drop shadows and other effects |
| `clone_node(node_id, ...)` | duplicate an existing node (icons, pills) instead of rebuilding it |
| `bind_variable_to_node(node_id, variable_id, field)` | confirmed working from a subagent |
| `navigate_to_page(page_id)` / page deletion | **destructive — never delete a page without explicit authorisation in the dispatch** |

Prefer `clone_node` over rebuilding a component that already exists in the file: it inherits the
original's styling and variable bindings, which is both cheaper and less drift-prone.

## 4. MCP Error Prevention Checklist

- [ ] **Check coordinates:** Never spawn frames at `(0, 0)`, and never position from `get_viewport`. Compute the slot from the parent box and the sibling extents (Stage 1), then after building assert the new frame does not intersect any sibling.
- [ ] **Avoid layout collapse:** When setting auto-layout on existing children, reparent them cleanly instead of stacking coordinate offsets.
- [ ] **Verify color format:** Figma API expects RGB channels normalized between `0.0` and `1.0` (e.g., `#8B5CF6` $\to$ `{ r: 0.545, g: 0.361, b: 0.965 }`).
- [ ] **Ensure font availability:** Use standard web/Google fonts (e.g. Inter, Roboto, Plus Jakarta Sans, Atkinson Hyperlegible) to prevent font loading errors.
- [ ] **No Unicode for Icons:** Do NOT use Unicode characters/emojis for icons or visual symbols in text nodes; use dedicated vector icons/shapes.
