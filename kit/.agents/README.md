# DesignKit agents harness

Injected into target projects via `dk init` (`dk.py`), following the AndroidHarnessAGY (`aha`)
layout, contracts, and goal loop.

**What this harness is for:** designing in **Figma** through the `figma_mcp_design` MCP server,
with specs, tokens, and generated source assets kept in the workspace. It **never modifies
application code** — a target app repo on the workspace (symlinked, or added with `--add-dir`) is
a read-only source of truth. Findings go into a design spec; code changes are recommendations, not
edits. Skill scripts under `.agents/skills/**/scripts/` are harness tooling and are ordinary work.

```
AGENTS.md            delegation rule spliced at project root (dk:orchestrate markers)
.agents/
├── agents/          8 custom agent definitions (Antigravity .md + YAML frontmatter)
├── rules/           always-on prompt context (design.md, pipeline.md, lean.md)
├── scripts/loop.py  durable goal loop CLI
├── hooks/           lifecycle hook handlers
├── hooks.json       hook wiring
├── skills/          11 skills (9 domain + lean + loop)
├── plugins/         MCP server plugins (figma, iconify)
└── state/           loop ledgers, hook caches (untracked)
```

## Agents

| Agent | Role | Writes | Shell |
| :--- | :--- | :--- | :--- |
| `orchestrator` | `mainAgent` — plans, delegates, verifies | no | no |
| `explore` | read-only search, fire 2-3 in parallel | no | read-only |
| `icon-scout` | read-only icon search & selection (`iconify` MCP / `icon-search` CLI) | no | read-only |
| `oracle` | design critique, accessibility, review, hard debugging | no | no |
| `executor` | any file edit, token update, script, validator, or refactor | yes | yes |
| `design-analyzer` | pipeline stage 1 — brief/reference/Figma node → `docs/<topic>/design-spec.md` | spec only | no |
| `asset-generator` | pipeline stage 2 — `iconify` MCP icons + generated assets and tokens into `assets/` | yes | yes |
| `figma-builder` | pipeline stage 3 — builds the design in Figma, token-bound, bounds-verified | Figma + HTML mode | yes |

Run as main agent: `agy --agent orchestrator`. Dispatch as subagent: `invoke_subagent` with
`TypeName` = the agent's `name:`. Stage 2 writes repo files and stage 3 builds Figma nodes —
disjoint targets, so dispatch them in one call.

## The pipeline

```
design-analyzer   read-only   brief / reference / existing Figma node  ->  docs/<topic>/design-spec.md
asset-generator   writes      iconify MCP + generators from spec       ->  assets/**  (icons, logos, imagery, tokens)
figma-builder     builds      the spec + tokens                        ->  Figma nodes (verified with get_node)
```

`figma-builder` follows the five stages in `skills/figma-design-workflow`: locate context,
structure and auto-layout, style and shape, **bind tokens to variables or styles**, verify bounds
with `get_node`. The last two are the ones that get skipped and both are load-bearing. HTML is a
secondary mode, for decks, banners, infographics and social images only.

**Never `get_document` on a real file.** `search_nodes` and `get_node(depth=2)` instead — a full
tree dump is how a run dies halfway through a layout.

## Rules (always on)

| File | Carries |
| :--- | :--- |
| `AGENTS.md` (project root) | this session plans, workers produce; classification table, roster, six-section dispatch, verify-don't-trust |
| `rules/pipeline.md` | Figma as the medium, the three-stage contract, MCP token economy, the spec as contract |
| `rules/design.md` | the code boundary, tokens as source of truth, the gate per deliverable, output layout, MCP hygiene |
| `rules/lean.md` | YAGNI ladder, anti-patterns, non-negotiables |

## The loop

```bash
python .agents/scripts/loop.py create-goals --brief "<request>" --goals-json goals.json --json
python .agents/scripts/loop.py checkpoint --goal-id g1 --status complete --evidence "..." --command "..." --exit-code 0 --json
python .agents/scripts/loop.py status --json          # first thing after any context loss
python .agents/scripts/loop.py reconstruct --check    # proves the ledger is sufficient
```

`state/loop/<session>/ledger.jsonl` is append-only and authoritative; `goals.json` is a
rebuildable cache. Full contract in `skills/loop/SKILL.md`.

## Hooks

| Hook | Event | Default | Purpose |
| :--- | :--- | :--- | :--- |
| `stop-verifier` | `Stop` | **enabled** | holds a registered loop open until its goals hold; validates the record, never re-runs the work |
| `root-write-guard` | `PreToolUse` | **disabled** | enforcement half of `AGENTS.md` — denies source writes from the root session |

Both fail open and carry an off switch that needs no config edit:

```bash
python .agents/hooks/stop_verifier.py --status   # also --off / --on / --clear
python .agents/hooks/write_guard.py --status     # also --off / --on
```

Enable `root-write-guard` in `hooks.json` once the subagent roster is doing the writing. It gates
`py js cjs ts html css svg json csv yaml sh ps1`; Markdown, `hooks.json`, `mcp_config.json`, `plugin.json`,
`package.json`, `tsconfig.json`, `goals.json` and `requirements.txt` are never gated.

## Self-tests

Every module ships its fixture suite:

```bash
python .agents/scripts/loop.py --self-test        # 35 fixtures
python .agents/hooks/stop_verifier.py --self-test # 52 fixtures
python .agents/hooks/write_guard.py --self-test   # 36 fixtures
python .agents/skills/icon-search/scripts/search_icons.py --self-test
```
