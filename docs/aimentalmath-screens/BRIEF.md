# BRIEF — AIMentalMath screen design refinement

Harness: `D:\Quest\DesignKit\.agents` (rules, agents, skills, loop)
Reference repo: `D:\Quest\AIMentalMath` — **read-only**, passed via `--add-dir`
Book: `D:\Quest\AIMentalMath\books\how_to_calculate_quickly.epub`, indexed at
`books\generated\how_to_calculate_quickly.sqlite` (tables: `documents`, `document_headings`,
`nav_points`, `assets`)
Medium: **Figma**, via the `figma_mcp_design` MCP server. Specs and tokens live in DesignKit.

---

## 1. TASK

Refine the design of every AIMentalMath screen so that (a) redundant screens, components and
duplicated layout are removed, and (b) the information architecture and visual structure derive
from *How to Calculate Quickly* rather than from generic template scaffolding.

Deliver it as specs in DesignKit, then build the refined design in Figma. **AIMentalMath is a
read-only source of truth** — you read its code to understand the design that exists today, and
you never modify it.

## 2. EXPECTED OUTCOME

Written into `D:\Quest\DesignKit\docs\aimentalmath-screens\`:

| File | Content |
| :--- | :--- |
| `redundancy-audit.md` | Every duplicated or dead screen, component, layout block and token, with `path:line` and the specific removal or merge |
| `book-adaptation.md` | The book's structure (Plan of This Book → Addition → Subtraction → Multiplication → Division → Fractions → Decimals → Short Cuts → Table of Primes → Answers) mapped to app IA: which screen owns which chapter, what a drill session looks like, what the book's own progression implies for the design |
| `design-spec-<screen>.md` | One per screen, in the section format of `.agents\agents\design-analyzer.md` |
| `SUMMARY.md` | Verdict, the ranked changes, the Figma node ids produced, and what a follow-up implementation run must do |

Then in **Figma**: the refined primary drill screen built as a frame on a page named
`AIMentalMath — refined`, with auto-layout, tokens bound to variables or styles where the
document has them, and every created node bounds-checked with `get_node`.

Success is measured by: every claim carries `path:line`; every colour, space and type value maps
to an existing `core:designsystem` token or is listed as a token to add; the redundancy audit
names concrete deletions, not "consider consolidating"; the Figma frame reports node ids and a
passing bounds check.

## 3. MUST DO

1. Register the run with the `loop` skill **before** any other work:
   `python .agents\scripts\loop.py create-goals --session aimm-design --brief "<this brief>" --goals-json <file> --json`
   One goal per deliverable above. Every criterion binary, with the literal scenario command.
   Checkpoint each goal with real evidence as you finish it.
2. Read all five screens and their contracts and viewmodels:
   - `feature\flashcard\...\main\FlashcardScreen.kt` (+ `FlashcardContract.kt`, `FlashcardViewModel.kt`, `BookFlashcardQuestionGenerator.kt`)
   - `feature\pokedex\...\presentation\list\PokedexScreen.kt`
   - `feature\pokedex\...\presentation\detail\PokedexDetailScreen.kt`
   - `feature\feature2\...\presentation\Feature2Screen.kt`
   - `feature\feature3\...\main\Feature3Screen.kt`
3. Read the whole design system before judging any screen:
   `core\designsystem\` — `AppButton`, `AppChip`, `AppDivider`, `AppPageFrame`, `AppPanel`,
   `AppSectionHeader`, `AppText`, `Color`, `Spacing`, `Stroke`, `Theme`, `Typography`,
   `ErrorState`, `LoadingIndicator`. These are the tokens and components the spec must map to.
4. Read `docs\navigation.md` and `core\navigation\...\Route.kt` — the `Route` set is where
   redundant screens are visible as routes nobody needs.
5. Query the book from the SQLite index, not the epub. Ground the adaptation in what the book
   actually says: read `documents.text` for `The Plan of This Book` and at least the four
   arithmetic chapters, and use `document_headings` for the drill structure.
6. Dispatch `explore` (2-3 in parallel, as a barrier) for discovery, `design-analyzer` for the
   per-screen specs, and `oracle` once the specs exist, to review them before `SUMMARY.md`.
7. Treat `feature2` and `feature3` as suspects, not as givens: each is a screen plus a nav graph
   with no contract and no viewmodel. Say plainly whether they should exist.
8. For the Figma stage, follow `figma-design-workflow` exactly: `get_viewport` / `get_selection`
   to locate, `create_frame` + `set_auto_layout` + `reparent_nodes` to structure, `set_fills` /
   `set_strokes` / `create_text` to style, `bind_variable_to_node` / `apply_style_to_node` to
   bind, `get_node` to verify. Report the node ids.
9. Record every assumption as `assumed: <bound> — <rationale>, <reversible?>` in the spec.

## 4. MUST NOT DO

- Do **not** edit any file under `D:\Quest\AIMentalMath`. No Kotlin, no XML, no Gradle, no
  resources, not even a comment. Writes go into DesignKit's `docs\aimentalmath-screens\` and into
  Figma.
- Do not run Gradle, and do not attempt a build or an emulator.
- Do **not** call `get_document` on a real Figma file. `search_nodes` and `get_node(depth=2)`.
- Do not produce HTML. The medium here is Figma; HTML mode is for decks, banners and social
  images, which this run is not.
- Do not invent token values. Map to an existing `AppTheme` token or list it as a token to add.
- Do not rename or restructure anything in the book index.
- Do not commit, and do not stage anything.
- Do not write a spec for a screen you did not read in full.

## 5. CONTEXT

- The Compose design system already exists and is reasonably complete. Drift, not absence, is the
  expected finding: screens hardcoding a value the token set already has, or reimplementing
  `AppPanel` / `AppSectionHeader` inline.
- `feature2` / `feature3` names are template scaffolding. `flashcard` and `pokedex` are the two
  features with real content, and `pokedex` looks like starter-template heritage rather than
  something the book asks for — check that assumption against the code before asserting it.
- The book is a graded drill book: it teaches a method, then drills it in tables, then moves on.
  Its own progression is the strongest available argument about what the app's IA should be.
- **If the Figma MCP server is unreachable or no document is available**, do not fake it and do
  not substitute HTML: checkpoint that goal `inconclusive` with the reason, finish every other
  goal, and say so in `SUMMARY.md`.
- Always-on rules that apply to you: `.agents\rules\orchestrate.md` (this session plans and
  delegates; six-section dispatches; verify don't trust), `.agents\rules\design.md` (the code
  boundary), `.agents\rules\lean.md`, `.agents\rules\pipeline.md` (Figma as medium, the spec as
  contract).

## 6. SKILLS

Load before starting: `loop`, `lean`, `figma-design-workflow`, `design-system`, `ui-ux-pro-max`.
Dispatch `design-analyzer` for the per-screen specs, `explore` for discovery, `figma-builder` for
the Figma stage, `oracle` for the review pass. `asset-generator` is used only if a spec lists a
new icon or image to generate.
