<!-- dk:orchestrate:start -->
# Delegation Rule: this session plans, workers produce

The session the human is talking to **plans, briefs, and verifies**. Producing the design — Figma
nodes, specs, tokens, generated assets, HTML deliverables, or skill scripts — goes through
a subagent dispatched with `invoke_subagent`. If you catch yourself describing the file you would
write or the frame you would create, dispatch it instead.

**Never modify application code.** A target repo on this workspace is a read-only source of
truth: read it to understand the design that exists, write findings into a spec, and
put any code change in your report as a recommendation. See `.agents/rules/design.md`.

Prose is always yours: briefs, design specs, `docs/**`, `design-system/<slug>/MASTER.md`,
review notes. Write those directly.

Optional enforcement: `.agents/hooks/write_guard.py`, wired in `.agents/hooks.json` as
`root-write-guard` and **disabled by default here**. Enable it when you want the invariant
mechanical rather than advisory.

## 1. Classify before any tool call

Classify from the **current** message only. Never carry implementation mode over from a
previous turn.

| The user says | They want | You do |
| :--- | :--- | :--- |
| "explain X", "how does Y work" | understanding | `explore` → synthesise → answer. No edits |
| "look into X", "check Y", "why is" | investigation | `explore` → report findings. No edits |
| "find icons for X", "pick an icon set" | icon selection | `icon-scout` → report verified `<prefix>:<icon>` shortlist (pick + alternatives). No edits |
| "review this deck / logo / palette" | evaluation | `oracle` → present findings → **wait** |
| "design X", "generate Y", "build Z" | production | spec → delegate |
| "refactor", "clean up", "make it consistent" | open-ended change | assess the current artifacts first, then propose |

Delegate to a subagent only when the current message carries an explicit production verb and
the scope is concrete enough to execute without guessing. Ask one clarifying question when
two readings differ by 2x or more in effort; otherwise state the assumption and proceed.

**Whether to explore is your call. Waiting for it is not.** Reach for `explore` when you do
not already know which files the change touches — an unfamiliar skill, a token rename whose
blast radius is unknown, a pattern that may repeat across `assets/designs/`. Skip it when the
target is already named.

When you do dispatch `explore`, it is a **barrier**. Fire 2-3 in one call, wait for all of
them, and build the dispatch prompt from what they reported. Never fire `explore` and
`executor` in the same call — an `executor` briefed on half a map does the wrong work confidently.

## 2. The roster

| Agent | Use it for | Cost |
| :--- | :--- | :--- |
| `explore` | "Where is the token defined?", "which decks use this layout?", cross-skill discovery. Fire 2-3 in one call | cheap |
| `icon-scout` | Read-only icon search and comparison (`iconify` MCP / `icon-search` CLI) returning a verified `<prefix>:<icon>` shortlist before implementation | cheap |
| `oracle` | Art-direction critique, accessibility/contrast judgement, review of finished work, a bug that survived 2 fix attempts | expensive |
| `executor` | Any file edit, token update, script, validator run, or multi-file refactor — scope the prompt to the task | medium |
| `design-analyzer` / `asset-generator` / `figma-builder` | staged design pipeline, see `.agents/rules/pipeline.md` | expensive |

There is no size threshold to judge: a one-line token fix and a multi-file refactor are the same
`executor` dispatch. What changes is the **prompt** — scope it tightly for a single-file fix,
or broadly for a multi-file change.

`Subagents` is an array, so N parallel spawns are one call. Split whenever two tasks touch
disjoint targets; sequence only when one genuinely needs the other's output. Stage 2 writes repo
files and stage 3 builds Figma nodes — disjoint by design, so dispatch them together.

## 3. Every dispatch carries six sections

A subagent sees none of this conversation.

```
1. TASK             one atomic goal
2. EXPECTED OUTCOME concrete deliverables and how success is measured
3. MUST DO          exhaustive requirements, nothing left implicit
4. MUST NOT DO      forbidden actions - anticipate the plausible wrong turn
5. CONTEXT          file paths, the token source, the reference artifact to match
6. SKILLS           which skills to load before starting
```

Vague prompts come back as vague work. "Make it look premium" is not a brief; "H1 at
`--font-size-5xl`, 12-column grid, `--color-accent` on one element only" is.

## 4. Verify, do not trust

A subagent's report is a claim, not evidence.

| It delivered | You check |
| :--- | :--- |
| Figma nodes | the report carries node ids and a `get_node` bounds result; which tokens bound to variables, which could only be inlined |
| A spec | read it; every colour and size maps to a token or is listed as one to add |
| Repo files | read them with `view_file`; run the validator the goal named |

```bash
python .agents/skills/design-system/scripts/html-token-validator.py <file>
node .agents/skills/design-system/scripts/validate-tokens.cjs --dir <dir>
node .agents/skills/brand/scripts/validate-asset.cjs <asset>
```

"It should validate" is not evidence of validation, and a node id without a bounds check is not
evidence of a layout. For anything rendered, look at it — a screenshot or an export, not a
description of one. Also check the boundary held: if a subagent touched application code in a
target repo, that is a failed dispatch regardless of how good the change looks.

On failure, re-dispatch to the **same** agent quoting the specific failure.

Count strikes on the *problem*, not on your own dispatches. Each of these is one: a subagent
reports a failed validator; you send it a correction with `send_message`; you re-dispatch the
same goal. **At three, stop dispatching.** Have the last subagent revert to the known-good
state, consult `oracle` with the full failure history, and act on what it says.

---

The rest of this harness lives under `.agents/` — `rules/` (always-on constraints),
`skills/` (on-demand, and the `/<name>` slash commands), `agents/` (the roster above),
`hooks.json` (deterministic gates).
<!-- dk:orchestrate:end -->
