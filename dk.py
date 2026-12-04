#!/usr/bin/env python3
"""
dk -- inject the DesignKit agent harness into any project, for Antigravity, Claude
Code or Codex.

`kit/.agents/` (rules, skills, agents, hooks, plugins) lands at
`<target>/.agents/`, and `kit/AGENTS.md` carries the delegation rule at the
project root as a marker-delimited block so an existing `AGENTS.md` keeps its
own content and `undo` / `remove` takes back only the block it added.

Installed files are excluded individually in `.git/info/exclude` under a marked
block on `init` and `update`, leaving any overlapping or custom files in `.agents/`
tracked by git.

`--platform` picks the agent host; the kit is written once, for Antigravity, and
rendered for the others at install time:

    antigravity  .agents/ + AGENTS.md (the default)
    claude       .claude/ (agents, skills, rules, hooks) + CLAUDE.md; hooks wired into
                 .claude/settings.local.json (settings.json with --no-git-exclude);
                 MCP servers merged into .mcp.json
    codex        .agents/ (skills, rules, hooks, scripts) + AGENTS.md with the rules
                 inlined; agents as .codex/agents/*.toml, hooks in .codex/hooks.json,
                 MCP servers in a marked block of .codex/config.toml

Claude and Codex hooks run the unchanged scripts through hooks/host_adapter.py
(kit/hosts/). Tool names, and for Claude `.agents/` paths, are rewritten in prose.
Config files dk merges into keep the project's own entries, and undo takes back only
ours. update, status, undo and mcp act on whichever platform is installed (pass
--platform when several are). Antigravity and Codex share .agents/ and AGENTS.md,
so a project carries one of them; `update --platform X --prune` switches.

    python dk.py init      [target]  copy the kit into [target] (default: .)
    python dk.py update    [target]  re-copy, keeping locally edited files
    python dk.py status    [target]  what is installed, and what drifted
    python dk.py undo      [target]  cleanly reverses init, keeping non-dk files
    python dk.py undo-init [target]  alias for undo
    python dk.py remove    [target]  alias for undo
    python dk.py list                available components, profiles, and MCP servers
    python dk.py mcp [on|off <name>] show or toggle MCP servers (figma, iconify)
    python dk.py worktree add <path> [git args]
                                     git worktree add, then install the same kit
    python dk.py crawl [crawler args...]
                                     crawl Behance, Dribbble, Pinterest, Google Fonts, and Mobbin via main.py

Stdlib only. Run `python dk.py <command> --help` for flags.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
SOURCE_ROOT = REPO_ROOT / "kit"
SOURCE_AGENTS = SOURCE_ROOT / ".agents"
HARNESS_DIR = ".agents"
MANIFEST_NAME = ".dk.json"

ROOT_DOC = "AGENTS.md"
ROOT_DOC_KEY = "../" + ROOT_DOC
BLOCK_START = "<!-- dk:orchestrate:start -->"
BLOCK_END = "<!-- dk:orchestrate:end -->"
EXCLUDE_BLOCK_START = "# <!-- dk:exclude:start -->"
EXCLUDE_BLOCK_END = "# <!-- dk:exclude:end -->"

LOCAL_STATE_DIR = "state"

# Where the harness lands for each agent host, and which root doc carries the
# delegation rule. Rebound by select_platform() alongside ROOT_DOC / ROOT_DOC_KEY.
PLATFORMS = ("antigravity", "claude", "codex")
DEFAULT_PLATFORM = "antigravity"
PLATFORM = DEFAULT_PLATFORM
PLATFORM_LAYOUT = {
    "antigravity": (".agents", "AGENTS.md"),
    "claude": (".claude", "CLAUDE.md"),
    # Codex reads AGENTS.md and .agents/skills/ natively, so the harness stays in
    # .agents/; only what Codex registers itself (agents, hooks, MCP) lands in .codex/.
    "codex": (".agents", "AGENTS.md"),
}
# Files that exist only for the hosts dk renders for (not Antigravity), keyed by
# their path under the harness dir.
HOSTS_OVERLAY = SOURCE_ROOT / "hosts"
HOST_ADAPTER = "hooks/host_adapter.py"

# Antigravity tool names, and what each host calls the same tool. Used for agent
# tool lists and for prose the agent reads.
CLAUDE_TOOLS = {
    "view_file": "Read",
    "read_file": "Read",
    "write_to_file": "Write",
    "write_file": "Write",
    "replace_file_content": "Edit",
    "multi_replace_file_content": "Edit",
    "edit_file": "Edit",
    "grep_search": "Grep",
    "list_dir": "Glob",
    "run_command": "Bash",
    "invoke_subagent": "Agent",
}
CLAUDE_PROSE = {**CLAUDE_TOOLS, "send_message": "SendMessage",
                "manage_subagents": "background agents", "TypeName": "subagent_type"}
# Antigravity-only phrasing anywhere in the kit's Markdown, per host. Regexes, so a
# sentence the source wraps across lines still matches.
SUBAGENTS_ARRAY_RE = r"(?:The )?`Subagents`\s+(?:argument\s+)?is an array, so N parallel\s+spawns are one call\."
PROSE_EDITS = {
    "claude": (
        (SUBAGENTS_ARRAY_RE, "Several `Agent` calls in one message run in parallel, so N spawns are one turn."),
        (r"one call, since `Subagents` is\s+an array\.", "two `Agent` calls in one message."),
        (r"`agy --agent orchestrator`", "`claude --agent orchestrator`"),
    ),
    "codex": (
        (SUBAGENTS_ARRAY_RE, "Several `spawn_agent` calls in one turn run in parallel, so N spawns are one turn."),
        (r"one call, since `Subagents` is\s+an array\.", "two `spawn_agent` calls in one turn."),
        (r"Run as main agent: `agy --agent orchestrator`\.",
         "The Codex session itself is the orchestrator (`AGENTS.md`)."),
    ),
}
CLAUDE_SETTINGS = "settings.json"
CLAUDE_LOCAL_SETTINGS = "settings.local.json"
CLAUDE_MCP = ".mcp.json"
CLAUDE_EVENTS = {"PreToolUse": "PreToolUse", "Stop": "Stop"}
# Antigravity-only sentences in the root doc, and what Claude Code reads instead.
# Matched against the source text, before paths and tool names are rewritten.
AGY_HOOKS_PARAGRAPH = (
    "Optional enforcement: `.agents/hooks/write_guard.py`, wired in `.agents/hooks.json` as\n"
    "`root-write-guard` and **disabled by default here**. Enable it when you want the invariant\n"
    "mechanical rather than advisory."
)
AGY_LAYOUT_PARAGRAPH = (
    "The rest of this harness lives under `.agents/` — `rules/` (always-on constraints),\n"
    "`skills/` (on-demand, and the `/<name>` slash commands), `agents/` (the roster above),\n"
    "`hooks.json` (deterministic gates)."
)
CLAUDE_ROOT_DOC_EDITS = (
    (AGY_HOOKS_PARAGRAPH,
     "Optional enforcement: `.agents/hooks/write_guard.py` (`root-write-guard`), shipped but\n"
     "**not wired by default here**. Wire it as a `PreToolUse` hook on `Write|Edit|MultiEdit` in\n"
     "`.claude/settings.json`, through `.agents/hooks/host_adapter.py claude PreToolUse write_guard.py`,\n"
     "when you want the invariant mechanical rather than advisory."),
    (AGY_LAYOUT_PARAGRAPH,
     "The rest of this harness lives under `.agents/` — `rules/` (always-on constraints),\n"
     "`skills/` (on-demand, and the `/<name>` slash commands), `agents/` (the roster above;\n"
     "`claude --agent orchestrator` plans as the main session), `hooks/` (deterministic gates,\n"
     "wired in `settings.local.json`, or `settings.json` for a committed install)."),
)

# Codex: the harness stays in .agents/; these are what Codex registers itself.
CODEX_DIR = ".codex"
CODEX_HOOKS = "hooks.json"
CODEX_CONFIG = "config.toml"
# Codex has no read/grep/list tools -- the model uses the shell -- so prose names the
# command it would run. Hook matchers see shell as `Bash` and every edit as `apply_patch`.
CODEX_TOOLS = {
    "write_to_file": "apply_patch",
    "write_file": "apply_patch",
    "replace_file_content": "apply_patch",
    "multi_replace_file_content": "apply_patch",
    "edit_file": "apply_patch",
    "run_command": "Bash",
}
CODEX_PROSE = {
    "view_file": "cat",
    "read_file": "cat",
    "grep_search": "rg",
    "list_dir": "ls",
    "write_to_file": "apply_patch",
    "write_file": "apply_patch",
    "replace_file_content": "apply_patch",
    "multi_replace_file_content": "apply_patch",
    "edit_file": "apply_patch",
    "run_command": "exec_command",
    "invoke_subagent": "spawn_agent",
    "manage_subagents": "wait_agent",
    "TypeName": "agent_type",
}
CODEX_WRITE_TOOLS = {"write_to_file", "write_file", "replace_file_content",
                     "multi_replace_file_content", "edit_file"}
CODEX_ROOT_DOC_EDITS = (
    (AGY_HOOKS_PARAGRAPH,
     "Optional enforcement: `.agents/hooks/write_guard.py` (`root-write-guard`), shipped but\n"
     "**not wired by default here**. Wire it as a `PreToolUse` hook on `^apply_patch$` in\n"
     "`.codex/hooks.json`, through `.agents/hooks/host_adapter.py codex PreToolUse write_guard.py`,\n"
     "when you want the invariant mechanical rather than advisory."),
    (AGY_LAYOUT_PARAGRAPH,
     "The rest of this harness lives under `.agents/` — `rules/` (always-on constraints, carried\n"
     "below), `skills/` (on-demand; `$<name>` invokes one), `hooks/` and `scripts/` — and under\n"
     "`.codex/` — `agents/` (the roster above, spawned by `agent_type`), `hooks.json`\n"
     "(deterministic gates) and `config.toml` (MCP servers). This session is the orchestrator."),
)
CODEX_MCP_START = "# >>> dk:mcp -- managed by `dk`; change with `dk mcp on|off`"
CODEX_MCP_END = "# <<< dk:mcp"
# Codex reads at most this much of all AGENTS.md files combined (project_doc_max_bytes).
CODEX_DOC_LIMIT = 32 * 1024

NEXT_STEPS = {
    "antigravity": (
        "Next: open the project in Antigravity. `AGENTS.md` and `.agents/rules/*.md`",
        "load always; skills load on demand; hooks run with CWD = .agents/ and need",
        "`python3` or `python` on PATH.",
    ),
    "claude": (
        "Next: open the project in Claude Code. `CLAUDE.md` and `.claude/rules/*.md` load",
        "always; skills load on demand; `claude --agent orchestrator` plans as the main",
        "session. Approve the kit's MCP servers (.mcp.json) when Claude asks. Hooks need",
        "`python3` or `python` on PATH.",
    ),
    "codex": (
        "Next: open the project in Codex and trust it when asked -- Codex ignores .codex/",
        "(agents, hooks, MCP servers) in an untrusted project. Then approve the kit's hooks",
        "once in `/hooks`. `AGENTS.md` (rules inlined) loads always; skills in .agents/skills",
        "load on demand (`$<name>`); this session is the orchestrator. Hooks need `python3`",
        "or `python`, and git, on PATH.",
    ),
}


AGENTS_PATH_RE = re.compile(r"(?<![\w.])\.agents(?=[/`\s'\")]|$)")
TEXT_SUFFIXES = {".md", ".py", ".json", ".toml", ".yaml", ".yml", ".txt"}

MCP_ALIASES = {"figma": "figma_mcp_design", "iconify": "iconify"}
MCP_SERVERS: list[str] | None = None

EXCLUDES = (
    "state/*",
    "state",
    "**/__pycache__/*",
    "**/__pycache__",
    "*.pyc",
    MANIFEST_NAME,
)

MERGEABLE = ("hooks.json",)

PROFILES: dict[str, dict[str, list[str]]] = {
    "figma": {
        "skills": [
            "figma-design-workflow", "icon-search", "design-system", "ui-ux-pro-max",
            "brand", "design", "lean", "loop",
        ],
        "agents": [
            "orchestrator", "explore", "icon-scout", "oracle",
            "design-analyzer", "asset-generator", "figma-builder",
        ],
        "rules": ["design", "pipeline", "lean"],
    },
    "brand": {
        "skills": [
            "brand", "design", "design-system", "banner-design", "slides",
            "ui-styling", "ui-ux-pro-max", "icon-search", "lean", "loop",
        ],
        "agents": ["orchestrator", "explore", "icon-scout", "oracle", "executor"],
        "rules": ["design", "lean"],
    },
    "minimal": {
        "skills": ["lean", "loop", "design-system"],
        "agents": ["orchestrator", "explore", "oracle", "executor"],
        "rules": ["design", "lean"],
    },
}


# --------------------------------------------------------------------------
# source inspection
# --------------------------------------------------------------------------

def die(msg: str) -> None:
    print(f"dk: {msg}", file=sys.stderr)
    sys.exit(1)


def select_platform(platform: str) -> None:
    """Point the installer at one agent host."""
    global PLATFORM, HARNESS_DIR, ROOT_DOC, ROOT_DOC_KEY, EXCLUDE_BLOCK_START, EXCLUDE_BLOCK_END
    if platform not in PLATFORMS:
        die(f"unknown platform {platform!r} (have: {', '.join(PLATFORMS)})")
    PLATFORM = platform
    HARNESS_DIR, ROOT_DOC = PLATFORM_LAYOUT[platform]
    ROOT_DOC_KEY = "../" + ROOT_DOC
    # One exclude block per harness dir, so a Claude install beside an Antigravity or
    # Codex one keeps its own entries (those two share .agents/, never both at once).
    tag = "" if HARNESS_DIR == PLATFORM_LAYOUT[DEFAULT_PLATFORM][0] else f":{platform}"
    EXCLUDE_BLOCK_START = f"# <!-- dk:exclude{tag}:start -->"
    EXCLUDE_BLOCK_END = f"# <!-- dk:exclude{tag}:end -->"


def installed_platforms(target: Path) -> list[str]:
    found = []
    for harness in dict.fromkeys(d for d, _ in PLATFORM_LAYOUT.values()):
        manifest = read_manifest(target / harness)
        if manifest:
            found.append(manifest.get("platform", DEFAULT_PLATFORM))
    return found


def detect_platform(target: Path, given: str | None) -> str:
    """The platform a flag-less update/status/undo/mcp acts on: whichever is installed."""
    if given:
        return given
    installed = installed_platforms(target)
    if len(installed) > 1:
        die(f"{' and '.join(installed)} are installed in {target} -- pass --platform")
    return installed[0] if installed else DEFAULT_PLATFORM


def source_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, timeout=10,
        )
        if out.returncode == 0:
            return out.stdout.strip()
    except Exception:
        pass
    return "unknown"


def is_excluded(rel: str) -> bool:
    rel = rel.replace(os.sep, "/")
    for pat in EXCLUDES:
        if fnmatch.fnmatch(rel, pat) or fnmatch.fnmatch("**/" + rel, pat):
            return True
    return any(part == "__pycache__" for part in rel.split("/"))


def components(kind: str) -> list[str]:
    """Names available under kit/.agents/<kind>/ (dir name, or filename sans .md)."""
    root = SOURCE_AGENTS / kind
    if not root.is_dir():
        return []
    names = []
    for entry in sorted(root.iterdir()):
        if entry.name.startswith("."):
            continue
        if entry.is_dir():
            names.append(entry.name)
        elif entry.suffix == ".md":
            names.append(entry.stem)
    return names


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


# --------------------------------------------------------------------------
# rendering
# --------------------------------------------------------------------------

def source_path(rel: str) -> Path:
    overlay = HOSTS_OVERLAY / rel
    if PLATFORM != DEFAULT_PLATFORM and overlay.is_file():
        return overlay
    return SOURCE_AGENTS / rel


def split_frontmatter(text: str) -> tuple[dict, list[str], str]:
    """(scalar fields, raw frontmatter lines, body) of an Antigravity agent file.

    List fields (`tools:`, `skills:`) come back as Python lists; everything else as
    the raw string after the colon.
    """
    m = re.match(r"---\r?\n(.*?)\r?\n---\r?\n", text, re.S)
    if not m:
        return {}, [], text
    fields: dict = {}
    lines = m.group(1).splitlines()
    key, block = None, None
    for line in lines:
        km = re.match(r"^([A-Za-z_][\w-]*):(.*)$", line)
        if km:
            key, value = km.group(1), km.group(2).strip()
            block = value[0] if value[:1] in (">", "|") else None
            fields[key] = [v.strip() for v in value.split(",") if v.strip()] \
                if key in ("tools", "skills") else ("" if block else value)
        elif key in ("tools", "skills") and line.strip().startswith("-"):
            fields[key].append(line.strip()[1:].strip())
        elif block and line.strip():  # a `>` (folded) or `|` (literal) block scalar
            sep = "\n" if block == "|" else " "
            fields[key] = (fields[key] + sep if fields[key] else "") + line.strip()
    return fields, lines, text[m.end():]


def unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] == '"':
        try:
            return json.loads(value)
        except ValueError:
            return value[1:-1]
    return value


def prose_re(names: dict) -> re.Pattern:
    return re.compile(r"\b(" + "|".join(sorted(names, key=len, reverse=True)) + r")\b")


def host_prose(text: str) -> str:
    for pattern, new in PROSE_EDITS.get(PLATFORM, ()):
        text = re.sub(pattern, new, text)
    return text


def claude_text(text: str, prose: bool) -> str:
    """Repoint `.agents/` at `.claude/`; in prose, also rename Antigravity tools."""
    text = AGENTS_PATH_RE.sub(".claude", text)
    if prose:
        text = prose_re(CLAUDE_PROSE).sub(lambda m: CLAUDE_PROSE[m.group(1)], host_prose(text))
    return text


def claude_agent(text: str, name: str) -> str:
    """Rewrite an Antigravity agent's frontmatter into a Claude Code subagent's."""
    fields, lines, body = split_frontmatter(text)
    if not lines:
        return claude_text(text, prose=True)
    main_agent = fields.get("mainAgent", "").lower() == "true"
    kept, key = [], None
    for line in lines:
        km = re.match(r"^([A-Za-z_][\w-]*):(.*)$", line)
        if km:
            key = km.group(1)
            if key == "description" and main_agent:
                # A Claude subagent cannot dispatch subagents, so the planner has to
                # be the session itself -- say so where the router reads it.
                line = (f"description: \"Main-session planner: start it with `claude --agent {name}`. "
                        "Never dispatch it as a subagent -- it only plans and delegates, "
                        "and a subagent cannot delegate.\"")
        if key in ("tools", "subagent", "mainAgent") or (key == "description" and main_agent and not km):
            continue
        kept.append(line)
    tools = fields.get("tools") or []
    if tools:
        mapped = list(dict.fromkeys(CLAUDE_TOOLS.get(t, t) for t in tools))
        if "Grep" in mapped and "Glob" not in mapped:
            mapped.insert(mapped.index("Grep") + 1, "Glob")
        kept.append("tools: " + ", ".join(mapped))
    head = "---\n" + "\n".join(kept) + "\n---\n"
    return head + claude_text(body, prose=True)


def codex_text(text: str, prose: bool) -> str:
    """Codex keeps `.agents/`; in prose, rename Antigravity tools to what Codex uses."""
    if prose:
        text = prose_re(CODEX_PROSE).sub(lambda m: CODEX_PROSE[m.group(1)], host_prose(text))
    return text


def toml_string(value: str) -> str:
    """A TOML string: multi-line literal when it can be, else a JSON-escaped basic one."""
    if "\n" in value and "'''" not in value and not re.search(r"[\x00-\x08\x0b-\x1f\x7f]", value):
        return "'''\n" + value + "'''"
    return json.dumps(value, ensure_ascii=False)


def codex_agent(text: str, name: str) -> str:
    """An Antigravity agent as a Codex custom agent (`.codex/agents/<name>.toml`).

    Codex agent files take `name`, `description` and `developer_instructions` and
    can only switch capabilities off, so the agent's tool list and preloaded skills
    become instructions instead: a read-only agent is told it is one.
    """
    fields, _, body = split_frontmatter(text)
    tools = fields.get("tools") or []
    skills = fields.get("skills") or []
    preamble = []
    if tools and not (set(tools) & CODEX_WRITE_TOOLS):
        preamble.append("You are read-only: never edit or create files -- no `apply_patch`, "
                        "and no shell redirection into files. Read with the shell "
                        "(`cat`, `sed -n`, `rg`, `ls`).")
    if skills:
        preamble.append("Before starting, load these skills: "
                        + ", ".join(f"`${s}`" for s in skills) + ".")
    instructions = codex_text(body.strip(), prose=True)
    if preamble:
        instructions = "\n\n".join(preamble) + "\n\n" + instructions
    description = codex_text(unquote(str(fields.get("description", name))), prose=True)
    return (f"name = {json.dumps(str(fields.get('name') or name))}\n"
            f"description = {json.dumps(description, ensure_ascii=False)}\n"
            f"developer_instructions = {toml_string(instructions.rstrip() + chr(10))}\n")


def is_main_agent(rel: str) -> bool:
    """An agent that only works as the session itself (`mainAgent: true`)."""
    parts = rel.split("/")
    if parts[0] != "agents" or len(parts) != 2 or not rel.endswith(".md"):
        return False
    fields, _, _ = split_frontmatter((SOURCE_AGENTS / rel).read_text(encoding="utf-8"))
    return str(fields.get("mainAgent", "")).lower() == "true"


def render(rel: str) -> bytes:
    src = source_path(rel)
    data = src.read_bytes()
    if PLATFORM == DEFAULT_PLATFORM or src.suffix not in TEXT_SUFFIXES:
        return data
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return data
    parts = rel.split("/")
    is_agent = parts[0] == "agents" and len(parts) == 2 and rel.endswith(".md")
    if PLATFORM == "claude":
        text = claude_agent(text, parts[1][:-3]) if is_agent else \
            claude_text(text, prose=src.suffix == ".md")
    elif PLATFORM == "codex":
        text = codex_agent(text, parts[1][:-3]) if is_agent else \
            codex_text(text, prose=src.suffix == ".md")
    return text.encode("utf-8")


def render_digest(rel: str) -> str:
    return hashlib.sha256(render(rel)).hexdigest()


# --------------------------------------------------------------------------
# selection
# --------------------------------------------------------------------------

def resolve_selection(args) -> dict[str, set[str] | None]:
    """Map each component kind to the set of names to install, or None = all."""
    profile = PROFILES.get(args.profile) if args.profile != "full" else None
    if args.profile != "full" and profile is None:
        die(f"unknown profile {args.profile!r} (have: full, {', '.join(PROFILES)})")

    selection: dict[str, set[str] | None] = {}
    for kind in ("skills", "agents", "rules"):
        if getattr(args, "no_" + kind, False):
            selection[kind] = set()
            continue
        override = getattr(args, kind, None)
        if override:
            wanted = {n.strip() for n in override.split(",") if n.strip()}
            available = set(components(kind))
            missing = sorted(wanted - available)
            if missing:
                die(f"no such {kind}: {', '.join(missing)}")
            selection[kind] = wanted
        elif profile is not None:
            selection[kind] = set(profile.get(kind, []))
        else:
            selection[kind] = None
    return selection


def selected(rel: str, selection: dict) -> bool:
    """Does this path, relative to .agents/, survive the selection filter?"""
    parts = rel.replace(os.sep, "/").split("/")
    kind = parts[0]
    if kind not in selection or selection[kind] is None:
        return True
    if len(parts) < 2:
        return True
    name = parts[1][:-3] if parts[1].endswith(".md") and len(parts) == 2 else parts[1]
    return name in selection[kind]


def dest_rel(rel: str) -> str:
    """Where a kit file installs, relative to the harness dir (the manifest key)."""
    parts = rel.split("/")
    if PLATFORM == "codex" and parts[0] == "agents" and len(parts) == 2 and rel.endswith(".md"):
        return f"../{CODEX_DIR}/agents/{parts[1][:-3]}.toml"
    return rel


def source_rels() -> dict[str, str]:
    """Every installable kit file on this platform, keyed by where it installs."""
    everything = {"skills": None, "agents": None, "rules": None}
    global MCP_SERVERS
    saved, MCP_SERVERS = MCP_SERVERS, None
    try:
        return {dest_rel(r): r for r in plan_files(everything, True, True)}
    finally:
        MCP_SERVERS = saved


def plan_files(selection: dict, include_hooks: bool, include_mcp: bool) -> list[str]:
    """Kit files to install, as paths under kit/.agents/ (or the platform overlay)."""
    plugin_dirs = mcp_plugin_dirs()
    wanted = set(wanted_mcp()) if include_mcp else set()
    native = PLATFORM == DEFAULT_PLATFORM
    files = []
    for dirpath, dirnames, filenames in os.walk(SOURCE_AGENTS):
        dirnames[:] = [d for d in dirnames if not is_excluded(
            os.path.relpath(os.path.join(dirpath, d), SOURCE_AGENTS))]
        for fn in filenames:
            abs_path = Path(dirpath) / fn
            rel = os.path.relpath(abs_path, SOURCE_AGENTS).replace(os.sep, "/")
            if is_excluded(rel):
                continue
            if rel == "hooks.json" and not include_hooks:
                continue
            if rel.startswith("hooks/") and not include_hooks:
                continue
            if not native and (rel in MERGEABLE or rel.startswith("plugins/")):
                continue  # wired into the host's own hooks / MCP config, not copied
            if PLATFORM == "codex" and is_main_agent(rel):
                continue  # Codex cannot start a session as a custom agent; AGENTS.md
                # already makes the session the orchestrator
            pdir = plugin_dir_for_rel(rel)
            if pdir in plugin_dirs and not (include_mcp and (set(plugin_dirs[pdir]) & wanted)):
                continue
            if not selected(rel, selection):
                continue
            files.append(rel)
    if not native and include_hooks:
        files.append(HOST_ADAPTER)
    return sorted(files)


# --------------------------------------------------------------------------
# merging, root doc, and git exclude
# --------------------------------------------------------------------------

def load_json(path: Path) -> dict | None:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def write_json(path: Path, data: dict) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def merge_json(src: Path, dst: Path, key: str | None) -> str:
    """Merge src into an existing dst. Existing keys in dst win. Returns text."""
    try:
        target = json.loads(dst.read_text(encoding="utf-8"))
        incoming = json.loads(src.read_text(encoding="utf-8"))
    except Exception:
        return src.read_text(encoding="utf-8")
    if key:
        merged = dict(incoming.get(key, {}))
        merged.update(target.get(key, {}))
        out = dict(target)
        out[key] = merged
    else:
        out = dict(incoming)
        out.update(target)
    return json.dumps(out, indent=2, ensure_ascii=False) + "\n"


def splice_block(existing: str, block: str) -> str:
    """Put `block` into `existing`, replacing a previous block if one is there."""
    start = existing.find(BLOCK_START)
    end = existing.find(BLOCK_END)
    if start != -1 and end > start:
        tail = existing[end + len(BLOCK_END):]
        return existing[:start] + block.strip() + tail
    if not existing.strip():
        return block
    return existing.rstrip() + "\n\n" + block


def extract_block(text: str) -> str:
    """The block as it currently sits in a file, or "" if it is not there."""
    start = text.find(BLOCK_START)
    end = text.find(BLOCK_END)
    if start == -1 or end <= start:
        return ""
    return text[start:end + len(BLOCK_END)].strip()


def source_block(rules: list[str] | None = None) -> str:
    """The delegation rule as this platform's root doc carries it.

    Every platform splices the one rule in kit/AGENTS.md. Claude's copy speaks Claude
    Code's tool names and paths. Codex has no always-on rules directory, so its copy
    also carries `rules` (the installed rule names) inline.
    """
    src = SOURCE_ROOT / PLATFORM_LAYOUT[DEFAULT_PLATFORM][1]
    if not src.is_file():
        return ""
    text = src.read_text(encoding="utf-8").strip().replace("\r\n", "\n")
    if PLATFORM == "claude":
        for old, new in CLAUDE_ROOT_DOC_EDITS:
            text = text.replace(old, new)
        text = claude_text(text, prose=True)
    elif PLATFORM == "codex":
        for old, new in CODEX_ROOT_DOC_EDITS:
            text = text.replace(old, new)
        text = codex_text(text, prose=True)
        inlined = []
        for name in rules or []:
            path = SOURCE_AGENTS / "rules" / f"{name}.md"
            if path.is_file():
                body = path.read_text(encoding="utf-8").replace("\r\n", "\n")
                body = codex_text(re.sub(r"\A---\n.*?\n---\n", "", body, flags=re.S).strip(), prose=True)
                inlined.append(f"<!-- .agents/rules/{name}.md -->\n{demote_headings(body)}")
        if inlined:
            text = text.replace(BLOCK_END, "\n---\n\n# Always-on rules\n\n"
                                "Codex has no rules directory, so `.agents/rules/*.md` are "
                                "carried here. They bind every session and every subagent.\n\n"
                                + "\n\n".join(inlined) + "\n" + BLOCK_END)
    return text


def demote_headings(text: str) -> str:
    """Push a rule file's headings one level down so they nest under ours."""
    out, fence = [], False
    for line in text.split("\n"):
        if line.lstrip().startswith("```"):
            fence = not fence
        out.append("#" + line if not fence and re.match(r"#{1,5} ", line) else line)
    return "\n".join(out)


def installed_rules(manifest_files) -> list[str]:
    return sorted(Path(rel).stem for rel in manifest_files
                  if rel.startswith("rules/") and rel.endswith(".md") and rel.count("/") == 1)


def write_root_doc(target: Path, dry_run: bool, rules: list[str] | None = None) -> tuple[str, str | None]:
    """Install the root doc at the target root. Returns (what happened, digest)."""
    block = source_block(rules)
    if not block:
        return "missing", None
    dst = target / ROOT_DOC
    existing = dst.read_text(encoding="utf-8") if dst.is_file() else ""
    text = splice_block(existing, block + "\n")
    if not text.endswith("\n"):
        text += "\n"
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()

    if existing == text:
        return "current", digest
    if not dry_run:
        with dst.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    if not existing:
        return "created", digest
    return "updated" if BLOCK_START in existing else "appended", digest


def strip_block(existing: str) -> str:
    """Take our block back out, leaving whatever the project wrote around it."""
    start = existing.find(BLOCK_START)
    end = existing.find(BLOCK_END)
    if start == -1 or end <= start:
        return existing
    head = existing[:start].rstrip()
    tail = existing[end + len(BLOCK_END):].lstrip()
    if head and tail:
        return head + "\n\n" + tail
    return (head + tail).strip()


def git_exclude_file(target: Path) -> Path | None:
    """Resolve <target>/.git/info/exclude via git rev-parse or fallback."""
    try:
        out = subprocess.run(
            ["git", "-C", str(target), "rev-parse", "--git-path", "info/exclude"],
            capture_output=True, text=True, timeout=10,
        )
        if out.returncode == 0 and out.stdout.strip():
            p = Path(out.stdout.strip())
            return p if p.is_absolute() else (target / p).resolve()
    except Exception:
        pass
    fallback = target / ".git" / "info" / "exclude"
    if (target / ".git").is_dir() or fallback.is_file():
        return fallback.resolve()
    return None


def git_repo_prefix(target: Path) -> str:
    """Return repository-relative prefix for target (e.g. '' at root or 'sub/')."""
    try:
        out = subprocess.run(
            ["git", "-C", str(target), "rev-parse", "--show-prefix"],
            capture_output=True, text=True, timeout=10,
        )
        if out.returncode == 0:
            return out.stdout.strip()
    except Exception:
        pass
    return ""


def build_exclude_block(prefix: str, rel_files: list[str]) -> tuple[str, int]:
    """Build the marked block of individually excluded files for .git/info/exclude.

    `rel_files` are relative to the harness dir; a `../` one (Codex skills under
    `.agents/skills/`) is excluded at its project-relative path. The root doc never is:
    only our block inside it is ours.
    """
    entries = set()
    for rel in [*rel_files, MANIFEST_NAME]:
        rel = rel.replace(os.sep, "/")
        if rel == ROOT_DOC_KEY:
            continue
        project_rel = os.path.normpath(f"{HARNESS_DIR}/{rel}").replace(os.sep, "/")
        if project_rel.startswith(".."):
            continue
        entries.add(f"/{prefix}{project_rel}")
    lines = [EXCLUDE_BLOCK_START] + sorted(entries) + [EXCLUDE_BLOCK_END]
    return "\n".join(lines) + "\n", len(entries)


def splice_exclude_block(existing: str, block: str) -> str:
    """Put `block` into `existing`, replacing a previous exclude block if present."""
    start = existing.find(EXCLUDE_BLOCK_START)
    end = existing.find(EXCLUDE_BLOCK_END)
    if start != -1 and end > start:
        tail = existing[end + len(EXCLUDE_BLOCK_END):].lstrip("\r\n")
        head = existing[:start].rstrip()
        if head and tail:
            return head + "\n\n" + block.strip() + "\n\n" + tail
        if head:
            return head + "\n\n" + block.strip() + "\n"
        if tail:
            return block.strip() + "\n\n" + tail
        return block.strip() + "\n"
    if not existing.strip():
        return block.strip() + "\n"
    return existing.rstrip() + "\n\n" + block.strip() + "\n"


def strip_exclude_block(existing: str) -> str:
    """Remove our exclude block, leaving whatever else was in .git/info/exclude."""
    current = existing
    while True:
        start = current.find(EXCLUDE_BLOCK_START)
        end = current.find(EXCLUDE_BLOCK_END)
        if start == -1 or end <= start:
            break
        head = current[:start].rstrip()
        tail = current[end + len(EXCLUDE_BLOCK_END):].lstrip("\r\n")
        if head and tail:
            current = head + "\n\n" + tail
        elif head:
            current = head + "\n"
        else:
            current = tail
    return current


def update_git_exclude(
    target: Path,
    rel_files: list[str],
    dry_run: bool,
    only_if_present: bool = False,
) -> tuple[str | None, int]:
    """Update the dk exclude block in .git/info/exclude."""
    exclude_path = git_exclude_file(target)
    if not exclude_path:
        return None, 0
    existing_ex = exclude_path.read_text(encoding="utf-8") if exclude_path.is_file() else ""
    if only_if_present and EXCLUDE_BLOCK_START not in existing_ex:
        return None, 0
    prefix = git_repo_prefix(target)
    block, exclude_n = build_exclude_block(prefix, rel_files)
    new_ex = splice_exclude_block(existing_ex, block)
    if existing_ex == new_ex:
        return "current", exclude_n
    status = "would update" if dry_run else "updated"
    if not dry_run:
        exclude_path.parent.mkdir(parents=True, exist_ok=True)
        with exclude_path.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(new_ex)
    return status, exclude_n


def merged_text(rel: str, src: Path, dst: Path) -> str:
    if rel == "hooks.json":
        return merge_json(src, dst, None)
    return src.read_text(encoding="utf-8")


# --------------------------------------------------------------------------
# MCP servers (packaged as plugins under .agents/plugins/<name>/)
# --------------------------------------------------------------------------

def mcp_plugin_map() -> dict[str, tuple[str, dict]]:
    """Map each kit MCP server name to (plugin_dir_name, server_spec)."""
    plugins_root = SOURCE_AGENTS / "plugins"
    mapping: dict[str, tuple[str, dict]] = {}
    if not plugins_root.is_dir():
        return mapping
    for entry in sorted(plugins_root.iterdir()):
        if not entry.is_dir() or entry.name.startswith("."):
            continue
        cfg = load_json(entry / "mcp_config.json") or {}
        for name, spec in cfg.get("mcpServers", {}).items():
            mapping[name] = (entry.name, spec)
    return mapping


def source_mcp_servers() -> dict[str, dict]:
    return {name: spec for name, (_, spec) in mcp_plugin_map().items()}


def mcp_plugin_dirs() -> dict[str, list[str]]:
    """Map plugin_dir_name -> [server_names] for kit MCP plugins."""
    dirs: dict[str, list[str]] = {}
    for name, (pdir, _) in mcp_plugin_map().items():
        dirs.setdefault(pdir, []).append(name)
    return dirs


def plugin_dir_for_rel(rel: str) -> str | None:
    parts = rel.replace(os.sep, "/").split("/")
    if len(parts) >= 3 and parts[0] == "plugins":
        return parts[1]
    return None


def is_mcp_plugin_rel(rel: str) -> bool:
    pdir = plugin_dir_for_rel(rel)
    return pdir is not None and pdir in mcp_plugin_dirs()


def mcp_plugin_files(server_names: list[str]) -> list[str]:
    """Return sorted .agents/-relative file paths for the plugins backing `server_names`."""
    mapping = mcp_plugin_map()
    pdirs = sorted({mapping[n][0] for n in server_names if n in mapping})
    files: list[str] = []
    for pdir in pdirs:
        root = SOURCE_AGENTS / "plugins" / pdir
        if not root.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if not is_excluded(
                os.path.relpath(os.path.join(dirpath, d), SOURCE_AGENTS))]
            for fn in filenames:
                rel = os.path.relpath(Path(dirpath) / fn, SOURCE_AGENTS).replace(os.sep, "/")
                if not is_excluded(rel):
                    files.append(rel)
    return sorted(files)


def available_mcp_servers() -> list[str]:
    return list(source_mcp_servers())


def mcp_short(name: str) -> str:
    return {full: short for short, full in MCP_ALIASES.items()}.get(name, name)


def resolve_mcp_names(names: list[str]) -> list[str]:
    available = available_mcp_servers()
    resolved = []
    for raw in names:
        name = MCP_ALIASES.get(raw.strip().lower(), raw.strip())
        if name not in available:
            die(f"no such MCP server: {raw} (have: {', '.join(mcp_short(n) for n in available)})")
        resolved.append(name)
    return [n for n in available if n in resolved]


def default_mcp(selection: dict) -> list[str]:
    """Servers that something in this install actually uses."""
    agents = selection.get("agents")
    agents = set(components("agents")) if agents is None else agents
    servers = []
    for name in available_mcp_servers():
        if name == MCP_ALIASES["figma"] and agents & {"design-analyzer", "figma-builder"}:
            servers.append(name)
        elif name == MCP_ALIASES["iconify"] and agents & {"icon-scout", "design-analyzer", "asset-generator", "figma-builder"}:
            servers.append(name)
        elif name not in MCP_ALIASES.values():
            servers.append(name)
    return servers


def resolve_mcp(args, manifest: dict | None, selection: dict, updating: bool) -> list[str]:
    if args.no_mcp:
        return []
    if args.mcp is not None:
        names = [n.strip() for n in args.mcp.split(",") if n.strip()]
        return [] if names in ([], ["none"]) else resolve_mcp_names(names)
    if updating and manifest and "mcp_servers" in manifest:
        return [n for n in manifest["mcp_servers"] if n in available_mcp_servers()]
    return default_mcp(selection)


def wanted_mcp() -> list[str]:
    servers = available_mcp_servers() if MCP_SERVERS is None else MCP_SERVERS
    return [n for n in available_mcp_servers() if n in servers]


def describe_mcp_changes(changes: dict[str, list[str]], where: str) -> str:
    notes = [f"{verb} {', '.join(mcp_short(n) for n in names)}"
             for verb, names in changes.items() if names]
    return f"{'; '.join(notes)} in {where}" if notes else f"{where} already current"


def sync_mcp_plugins(target: Path, target_agents: Path, manifest: dict) -> str:
    """Install or remove kit MCP plugins under .agents/plugins/ and update manifest + git exclude."""
    wanted = set(wanted_mcp())
    changes: dict[str, list[str]] = {"added": [], "refreshed": [], "removed": []}
    files_map = manifest.setdefault("files", {})
    removed_any = False

    for server_name in source_mcp_servers():
        pfiles = mcp_plugin_files([server_name])
        if server_name in wanted:
            had_any = any((target_agents / rel).is_file() for rel in pfiles)
            changed = False
            for rel in pfiles:
                dst = target_agents / rel
                data = render(rel)
                want = hashlib.sha256(data).hexdigest()
                if not dst.is_file() or sha256(dst) != want:
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(data)
                    shutil.copymode(source_path(rel), dst)
                    changed = True
                files_map[rel] = sha256(dst)
            if not had_any:
                changes["added"].append(server_name)
            elif changed:
                changes["refreshed"].append(server_name)
        else:
            deleted = False
            for rel in pfiles:
                dst = target_agents / rel
                if rel in files_map or (dst.is_file() and sha256(dst) == render_digest(rel)):
                    if dst.is_file():
                        dst.unlink()
                        deleted = True
                    files_map.pop(rel, None)
            if deleted:
                changes["removed"].append(server_name)
                removed_any = True

    legacy_rel = "mcp_config.json"
    legacy_dst = target_agents / legacy_rel
    if legacy_rel in files_map:
        if not legacy_dst.is_file() or sha256(legacy_dst) == files_map[legacy_rel]:
            if legacy_dst.is_file():
                legacy_dst.unlink()
                removed_any = True
            files_map.pop(legacy_rel, None)

    if removed_any:
        prune_empty_dirs(target_agents)

    update_git_exclude(target, list(files_map.keys()), dry_run=False, only_if_present=True)
    return describe_mcp_changes(changes, "plugins/")


def sync_mcp_servers(servers: dict, wanted: list[str], ours: list[str]) -> tuple[dict, dict[str, list[str]]]:
    """`servers` with the kit's entries brought in line with `wanted`.

    A wanted server missing from the config is added; one already there is refreshed
    only when it is in `ours`, and an unwanted one is removed only when it is in
    `ours` -- a same-named entry the project wrote itself is never touched.
    """
    out = dict(servers)
    changes: dict[str, list[str]] = {"added": [], "refreshed": [], "removed": []}
    for name, spec in source_mcp_servers().items():
        if name in wanted:
            if name not in out:
                out[name] = spec
                changes["added"].append(name)
            elif name in ours and out[name] != spec:
                out[name] = spec
                changes["refreshed"].append(name)
        elif name in out and name in ours:
            del out[name]
            changes["removed"].append(name)
    return out, changes


def hook_commands() -> list[tuple[str, str | None, str, int]]:
    """Enabled hooks.json entries as (antigravity event, matcher, script, timeout)."""
    try:
        groups = json.loads((SOURCE_AGENTS / "hooks.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for cfg in groups.values():
        if not isinstance(cfg, dict) or not cfg.get("enabled"):
            continue
        for event, items in cfg.items():
            if not isinstance(items, list):
                continue
            for item in items:
                for hook in item.get("hooks", [item]):
                    # `python3 hooks/x.py || python hooks/x.py`: keep the script name
                    words = str(hook.get("command", "")).split("||")[0].split()[1:]
                    if words:
                        out.append((event, item.get("matcher"), Path(words[0]).name,
                                    int(hook.get("timeout", 10))))
    return out


def adapter_command(adapter: str, *args: str) -> str:
    """A hook command that runs `adapter` with python3, else python, else nothing.

    The trailing `|| true` keeps a missing interpreter or adapter from reading as a
    blocking exit code -- the adapter itself always exits 0 and speaks through JSON.
    """
    line = " ".join([adapter, *args])
    return f"python3 {line} || python {line} || true"


def claude_hooks() -> dict:
    """hooks.json, re-expressed as Claude Code settings hooks routed via the adapter."""
    adapter = f'"$CLAUDE_PROJECT_DIR/{HARNESS_DIR}/{HOST_ADAPTER}" claude'
    out: dict[str, list] = {"SessionStart": [{"hooks": [
        {"type": "command", "command": adapter_command(adapter, "SessionStart"), "timeout": 10}]}]}
    for agy_event, matcher, script, timeout in hook_commands():
        event = CLAUDE_EVENTS.get(agy_event)
        if not event:
            continue
        entry: dict = {"hooks": [{"type": "command", "timeout": timeout,
                                  "command": adapter_command(adapter, event, script)}]}
        if matcher:
            names = [CLAUDE_TOOLS.get(n, n) for n in matcher.split("|")]
            if "Edit" in names:
                names.append("MultiEdit")
            entry = {"matcher": "|".join(dict.fromkeys(names)), **entry}
        out.setdefault(event, []).append(entry)
    return out


def strip_adapter_hooks(settings: dict, adapter: str) -> dict:
    """Settings with every hook routed through `adapter` removed, emptied containers dropped."""
    hooks = settings.get("hooks")
    if not isinstance(hooks, dict):
        return dict(settings)
    kept_events = {}
    for event, entries in hooks.items():
        kept = []
        for entry in entries if isinstance(entries, list) else []:
            if not isinstance(entry, dict):
                kept.append(entry)
                continue
            inner = [h for h in entry.get("hooks", []) if adapter not in str(h.get("command", ""))]
            if inner:
                kept.append({**entry, "hooks": inner})
        if kept:
            kept_events[event] = kept
    out = {k: v for k, v in settings.items() if k != "hooks"}
    if kept_events:
        out["hooks"] = kept_events
    return out


def wire_hooks_file(path: Path, adapter: str, hooks: dict | None, dry_run: bool) -> str:
    """Replace our adapter-routed hooks in a JSON hooks file, leaving the project's intact.

    `hooks` None only takes ours out. The file is deleted when nothing else is left in it.
    """
    label = f"{path.parent.name}/{path.name}"
    current = load_json(path)
    if current is None:
        return f"skipped {label} (not valid JSON -- fix it and re-run `update`)"
    settings = strip_adapter_hooks(current, adapter)
    for event, entries in (hooks or {}).items():
        settings.setdefault("hooks", {}).setdefault(event, []).extend(entries)
    if settings == current:
        return f"{label} hooks already current" if hooks else ""
    if not dry_run:
        if settings:
            path.parent.mkdir(parents=True, exist_ok=True)
            write_json(path, settings)
        elif path.is_file():
            path.unlink()
    return f"wired hooks into {label}" if hooks else f"removed kit hooks from {label}"


def codex_hooks(target: Path) -> dict:
    """hooks.json, re-expressed as Codex hooks routed via the adapter.

    Codex runs hook commands with the session's cwd and exports no project dir, so
    the adapter is found from the repository top level (plus the target's prefix).
    """
    prefix = git_repo_prefix(target)
    root = '"$(git rev-parse --show-toplevel 2>/dev/null || pwd)'
    adapter = f'{root}/{prefix}{HARNESS_DIR}/{HOST_ADAPTER}" codex'
    out: dict[str, list] = {}
    for event, matcher, script, timeout in hook_commands():
        if event not in ("PreToolUse", "Stop"):
            continue
        entry: dict = {"hooks": [{"type": "command", "timeout": timeout,
                                  "command": adapter_command(adapter, event, script)}]}
        if matcher and event == "PreToolUse":
            names = dict.fromkeys(CODEX_TOOLS.get(n, n) for n in matcher.split("|"))
            entry = {"matcher": "^(" + "|".join(re.escape(n) for n in names) + ")$", **entry}
        out.setdefault(event, []).append(entry)
    return out


def toml_key(key: str) -> str:
    return key if re.fullmatch(r"[A-Za-z0-9_-]+", key) else json.dumps(key)


def toml_value(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return repr(value)
    if isinstance(value, list):
        return "[" + ", ".join(toml_value(v) for v in value) + "]"
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{toml_key(k)} = {toml_value(v)}" for k, v in value.items()) + " }"
    return json.dumps(str(value), ensure_ascii=False)


def codex_mcp_block(servers: dict) -> str:
    lines = [CODEX_MCP_START]
    for name, spec in servers.items():
        lines.append(f"[mcp_servers.{toml_key(name)}]")
        lines += [f"{toml_key(k)} = {toml_value(v)}" for k, v in spec.items()]
        lines.append("")
    lines.append(CODEX_MCP_END)
    return "\n".join(lines) + "\n"


def split_marked(text: str, start: str, end: str) -> tuple[str, str, str] | None:
    """(before, block, after) around a start/end marked block, or None."""
    a = text.find(start)
    b = text.find(end, a + 1) if a != -1 else -1
    if a == -1 or b == -1:
        return None
    b = text.find("\n", b)
    b = len(text) if b == -1 else b + 1
    return text[:a], text[a:b], text[b:]


def toml_mcp_names(text: str) -> set[str] | None:
    """MCP server names a config.toml defines, or None if it does not parse."""
    try:
        import tomllib
    except ImportError:  # Python < 3.11: good enough for the tables we look for
        names = re.findall(r'^\s*\[\s*mcp_servers\.(?:"([^"]+)"|([A-Za-z0-9_-]+))\s*[\].]', text, re.M)
        return {a or b for a, b in names}
    try:
        return set(tomllib.loads(text).get("mcp_servers", {}))
    except ValueError:
        return None


def merge_codex_mcp(target: Path, previously_added: list[str], wanted: list[str],
                    dry_run: bool) -> tuple[str, list[str]]:
    """Bring our servers in .codex/config.toml in line with `wanted`, as one marked block.

    A server the project defines itself, outside the block, is the project's and is
    left alone -- defining it twice would make the file invalid TOML.
    """
    path = target / CODEX_DIR / CODEX_CONFIG
    where = f"{CODEX_DIR}/{CODEX_CONFIG}"
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    parts = split_marked(text, CODEX_MCP_START, CODEX_MCP_END)
    before, old_block, after = parts if parts else (text, "", "")
    theirs = toml_mcp_names(before + after)
    if theirs is None:
        return f"skipped {where} (not valid TOML -- fix it and re-run `update`)", previously_added
    servers = {n: spec for n, spec in source_mcp_servers().items() if n in wanted and n not in theirs}
    block = codex_mcp_block(servers) if servers else ""
    had = toml_mcp_names(old_block) or set()
    changes = {"added": [n for n in servers if n not in had],
               "refreshed": [n for n in servers if n in had] if block != old_block else [],
               "removed": [n for n in had if n not in servers]}
    if block == old_block:
        return describe_mcp_changes({k: [] for k in changes}, where), sorted(servers)
    if parts and block:
        new_text = before + block + after
    elif parts:  # taking our block out: close the gap it leaves
        head, tail = before.rstrip(), after.lstrip("\n")
        new_text = head + ("\n\n" + tail if tail else "\n") if head else tail
    else:
        new_text = (before.rstrip() + "\n\n" if before.strip() else "") + block
    if not dry_run:
        if new_text.strip():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("w", encoding="utf-8", newline="\n") as fh:
                fh.write(new_text)
        elif path.is_file():
            path.unlink()
    return describe_mcp_changes(changes, where), sorted(servers)


def claude_settings_name(shared: bool) -> str:
    """A git-excluded install is local to this checkout, so its hooks are too."""
    return CLAUDE_SETTINGS if shared else CLAUDE_LOCAL_SETTINGS


def wire_claude_settings(target_agents: Path, include_hooks: bool, shared: bool,
                         dry_run: bool) -> list[str]:
    notes = []
    wanted = claude_settings_name(shared)
    for name in (CLAUDE_SETTINGS, CLAUDE_LOCAL_SETTINGS):
        hooks = claude_hooks() if include_hooks and name == wanted else None
        note = wire_hooks_file(target_agents / name, HOST_ADAPTER, hooks, dry_run)
        if note:
            notes.append(note)
    return notes


def merge_claude_mcp(target: Path, previously_added: list[str], wanted: list[str],
                     dry_run: bool) -> tuple[str, list[str]]:
    """Bring our servers in .mcp.json in line with `wanted`. The project's own entries win."""
    path = target / CLAUDE_MCP
    current = load_json(path)
    if current is None:
        return f"skipped {CLAUDE_MCP} (not valid JSON)", previously_added
    servers, changes = sync_mcp_servers(current.get("mcpServers", {}), wanted, previously_added)
    ours = sorted(n for n in servers if n in wanted and (n in previously_added or n in changes["added"]))
    if not any(changes.values()):
        return describe_mcp_changes(changes, CLAUDE_MCP), ours
    if not dry_run:
        rest = {k: v for k, v in current.items() if k != "mcpServers"}
        if servers:
            rest["mcpServers"] = servers
        if rest:
            write_json(path, rest)
        elif path.is_file():
            path.unlink()
    return describe_mcp_changes(changes, CLAUDE_MCP), ours


def mcp_summary(enabled: list[str] | None) -> str:
    active = available_mcp_servers() if enabled is None else enabled
    return ", ".join(
        f"{mcp_short(name)} {'on' if name in active else 'off'}"
        for name in available_mcp_servers()
    )


# --------------------------------------------------------------------------
# manifest
# --------------------------------------------------------------------------

def read_manifest(target_agents: Path) -> dict | None:
    path = target_agents / MANIFEST_NAME
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def write_manifest(target_agents: Path, files: dict[str, str], args,
                   extra: dict | None = None) -> None:
    manifest = {
        "source": str(SOURCE_ROOT),
        "commit": source_commit(),
        "platform": PLATFORM,
        "profile": args.profile,
        "installed_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        **(extra or {}),
        "files": files,
    }
    write_json(target_agents / MANIFEST_NAME, manifest)


def classify(target_agents: Path, manifest: dict | None) -> dict[str, list[str]]:
    """Split installed files into unchanged / modified-locally / deleted."""
    result = {"unchanged": [], "modified": [], "deleted": []}
    if not manifest:
        return result
    for rel, digest in sorted(manifest.get("files", {}).items()):
        path = target_agents / rel
        if not path.is_file():
            result["deleted"].append(rel)
        elif sha256(path) == digest:
            result["unchanged"].append(rel)
        else:
            result["modified"].append(rel)
    return result


# --------------------------------------------------------------------------
# commands
# --------------------------------------------------------------------------

def prune_empty_dirs(root: Path) -> None:
    """Remove directories left empty by a prune. Never removes `root` itself."""
    dirs = [d for d, _, _ in os.walk(root)]
    for dirpath in sorted(dirs, key=len, reverse=True):
        path = Path(dirpath)
        if path == root:
            continue
        try:
            next(path.iterdir())
        except StopIteration:
            path.rmdir()
        except OSError:
            pass


def prune_harness_dirs(target: Path, codex_too: bool | None = None) -> None:
    """Drop directories our deletions emptied: the harness dir's, and Codex's .codex/."""
    prune_empty_dirs(target / HARNESS_DIR)
    codex = target / CODEX_DIR
    if (PLATFORM == "codex" if codex_too is None else codex_too) and codex.is_dir():
        prune_empty_dirs(codex)
        try:
            codex.rmdir()  # only succeeds when nothing at all is left in it
        except OSError:
            pass


def config_paths() -> list[str]:
    """Host config files dk merges into, project-relative. Never the root doc."""
    if PLATFORM == "claude":
        return [f"{HARNESS_DIR}/{CLAUDE_SETTINGS}", f"{HARNESS_DIR}/{CLAUDE_LOCAL_SETTINGS}", CLAUDE_MCP]
    if PLATFORM == "codex":
        return [f"{CODEX_DIR}/{CODEX_HOOKS}", f"{CODEX_DIR}/{CODEX_CONFIG}"]
    return []


def wire_platform(target: Path, target_agents: Path, manifest: dict | None, args,
                  dry_run: bool) -> tuple[list[str], dict]:
    """Hooks and MCP servers into the host's own config. Returns (notes, manifest extras)."""
    notes: list[str] = []
    extra: dict = {}
    mcp_added = (manifest or {}).get("mcp_added", [])
    wanted = wanted_mcp() if not args.no_mcp else []
    if PLATFORM == "claude":
        notes += wire_claude_settings(target_agents, not args.no_hooks, args.no_git_exclude, dry_run)
        note, mcp_added = merge_claude_mcp(target, mcp_added, wanted, dry_run)
    else:
        note = wire_hooks_file(target / CODEX_DIR / CODEX_HOOKS, HOST_ADAPTER,
                               None if args.no_hooks else codex_hooks(target), dry_run)
        if note:
            notes.append(note)
        note, mcp_added = merge_codex_mcp(target, mcp_added, wanted, dry_run)
    notes.append(note)
    extra["mcp_added"] = mcp_added
    return [n for n in notes if n], extra


def unwire_platform(target: Path, target_agents: Path, manifest: dict | None,
                    dry_run: bool) -> list[str]:
    """Take our hooks and MCP servers back out of the host's config; the rest is kept."""
    notes: list[str] = []
    added = (manifest or {}).get("mcp_added", [])
    if PLATFORM == "claude":
        for name in (CLAUDE_SETTINGS, CLAUDE_LOCAL_SETTINGS):
            notes.append(wire_hooks_file(target_agents / name, HOST_ADAPTER, None, dry_run))
        note, _ = merge_claude_mcp(target, added, [], dry_run)
    elif PLATFORM == "codex":
        notes.append(wire_hooks_file(target / CODEX_DIR / CODEX_HOOKS, HOST_ADAPTER, None, dry_run))
        note, _ = merge_codex_mcp(target, added, [], dry_run)
    else:
        return []
    if not note.endswith("already current"):
        notes.append(note)
    return [n for n in notes if n]


def hooks_wiring(target: Path, target_agents: Path) -> list[tuple[str, bool]]:
    """For a host whose hooks dk wires into its config: (where, whether ours are there)."""
    if PLATFORM == DEFAULT_PLATFORM or not (target_agents / HOST_ADAPTER).is_file():
        return []
    if PLATFORM == "claude":
        paths = [f"{HARNESS_DIR}/{CLAUDE_LOCAL_SETTINGS}", f"{HARNESS_DIR}/{CLAUDE_SETTINGS}"]
    else:
        paths = [f"{CODEX_DIR}/{CODEX_HOOKS}"]
    for path in paths:
        current = load_json(target / path) or {}
        if strip_adapter_hooks(current, HOST_ADAPTER) != current:
            return [(path, True)]
    return [(paths[0], False)]


def exclude_entries(files, created: list[str]) -> list[str]:
    """What the exclude block lists, relative to the harness dir: our files and the
    config files we created -- never the root doc, of which only our block is ours."""
    entries = {rel for rel in files if rel != ROOT_DOC_KEY}
    entries |= {os.path.relpath(p, HARNESS_DIR).replace(os.sep, "/") for p in created}
    return sorted(entries)


def track_created(target: Path, before: set[str], manifest: dict | None) -> list[str]:
    """Config files dk brought into being (and so may git-exclude and delete), still present."""
    created = set((manifest or {}).get("created", [])) | {p for p in config_paths() if p not in before}
    return sorted(p for p in created if (target / p).is_file())


def do_install(args, updating: bool) -> int:
    target = Path(args.target).resolve()
    if not target.is_dir():
        die(f"target {target} is not a directory")
    target_agents = target / HARNESS_DIR
    if target_agents.resolve() == SOURCE_AGENTS.resolve():
        die("target is the kit source itself")

    manifest = read_manifest(target_agents)
    # A project's .claude/ (settings.local.json) or .agents/ (Codex's own skills)
    # usually predates us, so there only an existing install blocks init; files that
    # clash are kept, below.
    native = PLATFORM == DEFAULT_PLATFORM
    existing = target_agents.exists() if native else bool(manifest)
    previous = (manifest or {}).get("platform", DEFAULT_PLATFORM) if manifest else None

    if existing and not updating and not args.force:
        if previous and previous != PLATFORM:
            die(f"{target_agents} holds the {previous} install -- {previous} and {PLATFORM} "
                f"share {HARNESS_DIR}/ and {ROOT_DOC}, so one project carries one of them; "
                f"switch with `dk update --platform {PLATFORM} --prune`")
        die(f"{target_agents} already exists -- use `update`, or `init --force`")

    state = classify(target_agents, manifest)
    protected = set(state["modified"]) if (updating and not args.overwrite_local) else set()

    global MCP_SERVERS
    selection = resolve_selection(args)
    MCP_SERVERS = resolve_mcp(args, manifest, selection, updating)
    files = plan_files(selection, include_hooks=not args.no_hooks,
                       include_mcp=not args.no_mcp)
    if not files:
        die("selection is empty -- nothing to install")

    written, skipped, merged, theirs, unchanged_n = [], [], [], [], 0
    digests: dict[str, str] = {}

    for rel in files:
        key = dest_rel(rel)
        src = source_path(rel)
        dst = target_agents / key
        data = render(rel)
        want = hashlib.sha256(data).hexdigest()
        if key in protected:
            skipped.append(key)
            digests[key] = manifest["files"][key] if manifest else want
            continue
        if (not native and manifest is None and not args.force
                and dst.is_file() and sha256(dst) != want):
            theirs.append(key)  # the project's own file, never recorded as ours
            continue

        text = None
        if rel in MERGEABLE and dst.is_file() and manifest is None:
            text = merged_text(rel, src, dst)
            merged.append(key)

        if not args.dry_run:
            dst.parent.mkdir(parents=True, exist_ok=True)
            if text is None:
                if dst.is_file() and sha256(dst) == want:
                    unchanged_n += 1
                    digests[key] = want
                    continue
                dst.write_bytes(data)
                shutil.copymode(src, dst)
            else:
                with dst.open("w", encoding="utf-8", newline="\n") as fh:
                    fh.write(text)
            digests[key] = sha256(dst)
        else:
            digests[key] = want
        written.append(key)

    root_doc = None
    if not args.no_agents_md:
        root_doc, root_digest = write_root_doc(target, args.dry_run, installed_rules(files))
        if root_digest:
            digests[ROOT_DOC_KEY] = root_digest
    doc_size = (target / ROOT_DOC).stat().st_size if (target / ROOT_DOC).is_file() else 0
    oversized = PLATFORM == "codex" and doc_size > CODEX_DOC_LIMIT

    stale = []
    removed_mcp = False
    if manifest:
        shipped = set(digests) | {ROOT_DOC_KEY}
        for rel in manifest.get("files", {}):
            if rel not in shipped and (target_agents / rel).is_file():
                if is_mcp_plugin_rel(rel) or rel == "mcp_config.json":
                    if rel not in protected:
                        if not args.dry_run:
                            (target_agents / rel).unlink()
                        removed_mcp = True
                elif rel not in state["modified"]:
                    stale.append(rel)
                    if not args.dry_run and args.prune:
                        (target_agents / rel).unlink()

    if ((stale and args.prune) or removed_mcp) and not args.dry_run:
        prune_harness_dirs(target, "codex" in (PLATFORM, previous))

    notes, extra = [], {"mcp_servers": MCP_SERVERS}
    created: list[str] = []
    if previous and previous != PLATFORM and PLATFORM_LAYOUT[previous][0] == HARNESS_DIR:
        # Switching hosts in place (Codex <-> Antigravity): take the old host's wiring out.
        current = PLATFORM
        select_platform(previous)
        try:
            notes += unwire_platform(target, target_agents, manifest, args.dry_run)
            if not args.dry_run and args.prune:
                prune_harness_dirs(target)
        finally:
            select_platform(current)
    if not native:
        before = {p for p in config_paths() if (target / p).is_file()}
        more_notes, more = wire_platform(target, target_agents, manifest, args, args.dry_run)
        notes += more_notes
        extra.update(more)
        if not args.dry_run:
            created = track_created(target, before, manifest)
            extra["created"] = created

    if not args.dry_run:
        target_agents.mkdir(parents=True, exist_ok=True)
        write_manifest(target_agents, digests, args, extra)

    exclude_status = None
    exclude_n = 0
    if not args.no_git_exclude:
        installed = [rel for rel in (manifest or {}).get("files", {}) if (target_agents / rel).is_file()]
        exclude_status, exclude_n = update_git_exclude(
            target, exclude_entries([*digests, *installed], created), args.dry_run)

    verb = "would write" if args.dry_run else "wrote"
    print(f"dk {'update' if updating else 'init'} -> {target_agents}")
    print(f"  platform     {PLATFORM}")
    print(f"  profile      {args.profile}  (source {source_commit()})")
    if not args.no_mcp:
        print(f"  mcp          {mcp_summary(MCP_SERVERS)}")
    print(f"  {verb:<12} {len(written)} file(s)"
          + (f", {unchanged_n} already current" if unchanged_n else ""))
    if root_doc == "created":
        print(f"  {verb:<12} {ROOT_DOC} (delegation rule, project root)")
    elif root_doc == "appended":
        print(f"  appended     {ROOT_DOC} (your content kept; ours is the marked block)")
    elif root_doc == "updated":
        print(f"  refreshed    {ROOT_DOC} (marked block only; the rest is untouched)")
    elif root_doc == "current":
        print(f"  {ROOT_DOC:<12} already current")
    if oversized:
        print(f"  WARNING      {ROOT_DOC} is {doc_size // 1024} KiB; Codex reads {CODEX_DOC_LIMIT // 1024} KiB "
              f"of it by default -- set `project_doc_max_bytes` in {CODEX_DIR}/{CODEX_CONFIG}")
    if exclude_status:
        if exclude_status == "current":
            print("  git exclude  .git/info/exclude already current")
        else:
            print(f"  git exclude  {exclude_status} .git/info/exclude ({exclude_n} entries)")
    for rel in merged:
        print(f"  merged       {rel} (your entries kept, kit entries added)")
    for note in notes:
        print(f"  config       {'(dry run) ' if args.dry_run else ''}{note}")
    for rel in theirs:
        print(f"  kept yours   {rel} (already in the project; --force to replace)")
    for rel in skipped:
        print(f"  kept local   {rel} (edited since install; --overwrite-local to replace)")
    for rel in stale:
        print(f"  {'pruned' if args.prune and not args.dry_run else 'orphaned'}       {rel}"
              + ("" if args.prune else " (no longer in profile; --prune to delete)"))
    if not existing and not args.dry_run:
        print()
        for line in NEXT_STEPS[PLATFORM]:
            print(line)
    return 0


def do_status(args) -> int:
    target = Path(args.target).resolve()
    target_agents = target / HARNESS_DIR
    if not target_agents.is_dir():
        print(f"dk: no {HARNESS_DIR}/ in {target}")
        return 1
    manifest = read_manifest(target_agents)
    print(f"dk status -> {target_agents}")
    if not manifest:
        print(f"  no manifest -- {HARNESS_DIR}/ exists but was not installed by this CLI")
        return 1

    state = classify(target_agents, manifest)
    print(f"  installed    {manifest.get('installed_at', '?')}"
          f"  platform {manifest.get('platform', DEFAULT_PLATFORM)}"
          f"  profile {manifest.get('profile', '?')}"
          f"  commit {manifest.get('commit', '?')}")
    print(f"  source       {manifest.get('source', '?')}")
    if "mcp_servers" in manifest:
        print(f"  mcp          {mcp_summary(manifest.get('mcp_servers'))}")

    now = source_commit()
    if manifest.get("commit") not in (now, "unknown"):
        print(f"  SOURCE MOVED source is now {now} -- run `update`")

    outdated = []
    sources = source_rels()
    for rel, digest in manifest.get("files", {}).items():
        if rel == ROOT_DOC_KEY or rel not in sources:
            continue
        if render_digest(sources[rel]) != digest and rel not in state["modified"]:
            outdated.append(rel)

    if ROOT_DOC_KEY in manifest.get("files", {}):
        root_dst = target / ROOT_DOC
        here = extract_block(root_dst.read_text(encoding="utf-8")) if root_dst.is_file() else ""
        if not here:
            print(f"  {ROOT_DOC:<12} block missing -- run `update` to restore it")
        elif here != source_block(installed_rules(manifest.get("files", {}))):
            print(f"  {ROOT_DOC:<12} block differs from source -- run `update`")
        else:
            print(f"  {ROOT_DOC:<12} block current")
    for path, wired in hooks_wiring(target, target_agents):
        print(f"  {'hooks':<12} " + (f"wired in {path}" if wired else f"not wired in {path} -- run `update`"))

    print(f"  {len(state['unchanged'])} unchanged, {len(state['modified'])} edited locally,"
          f" {len(state['deleted'])} deleted, {len(outdated)} stale vs source")
    for label, items in (("edited locally", state["modified"]),
                         ("deleted", state["deleted"]),
                         ("stale vs source", outdated)):
        for rel in items[:20]:
            print(f"    {label:<16} {rel}")
        if len(items) > 20:
            print(f"    {label:<16} ... and {len(items) - 20} more")
    return 0


def do_remove(args) -> int:
    target = Path(args.target).resolve()
    target_agents = target / HARNESS_DIR
    if not target_agents.is_dir():
        die(f"no {HARNESS_DIR}/ in {target}")
    manifest = read_manifest(target_agents)
    if manifest is None and not args.force:
        die(f"{target_agents} has no dk manifest -- refusing to delete "
            "a directory this CLI did not install (use --force)")

    state = classify(target_agents, manifest)
    if state["modified"] and not args.force:
        print(f"dk: {len(state['modified'])} file(s) edited since install:")
        for rel in state["modified"][:20]:
            print(f"    {rel}")
        die("refusing to delete local edits -- re-run with --force")

    root_dst = target / ROOT_DOC
    root_action = None
    if root_dst.is_file():
        before = root_dst.read_text(encoding="utf-8")
        if BLOCK_START in before:
            rest = strip_block(before)
            root_action = "delete" if not rest else "unsplice"

    exclude_path = git_exclude_file(target)
    exclude_action = None
    if exclude_path and exclude_path.is_file():
        ex_content = exclude_path.read_text(encoding="utf-8")
        if EXCLUDE_BLOCK_START in ex_content:
            exclude_action = "strip"

    files_to_delete: list[Path] = []
    if manifest:
        for rel in manifest.get("files", {}):
            if rel == ROOT_DOC_KEY:
                continue
            p = target_agents / rel
            if p.is_file():
                files_to_delete.append(p)
    manifest_file = target_agents / MANIFEST_NAME
    if manifest_file.is_file() and manifest_file not in files_to_delete:
        files_to_delete.append(manifest_file)

    host_notes = unwire_platform(target, target_agents, manifest, args.dry_run)

    all_agent_files = {p.resolve() for p in target_agents.rglob("*") if p.is_file()}
    delete_set = {p.resolve() for p in files_to_delete}
    remaining_files = all_agent_files - delete_set

    if args.dry_run:
        if remaining_files:
            print(f"dk: would delete {len(files_to_delete)} kit file(s) and preserve {target_agents} ({len(remaining_files)} non-kit file(s) remain)")
        else:
            print(f"dk: would delete {len(files_to_delete)} file(s) and remove {target_agents}")
        if exclude_action == "strip":
            print(f"dk: would remove exclude block from {exclude_path}")
        for note in host_notes:
            print(f"dk: would have {note}")
        if root_action == "delete":
            print(f"dk: would delete {root_dst} (only our block is in it)")
        elif root_action == "unsplice":
            print(f"dk: would remove our block from {root_dst}, keeping your content")
        return 0

    for path in files_to_delete:
        try:
            path.unlink()
        except OSError:
            pass

    prune_harness_dirs(target)

    has_remaining = False
    try:
        next(target_agents.iterdir())
        has_remaining = True
    except (StopIteration, OSError):
        pass

    if has_remaining:
        print(f"dk: removed {len(files_to_delete)} kit file(s); preserved {target_agents} (contains other files)")
    else:
        try:
            target_agents.rmdir()
            print(f"dk: removed {target_agents}")
        except OSError:
            print(f"dk: removed {len(files_to_delete)} kit file(s)")

    if exclude_action == "strip" and exclude_path and exclude_path.is_file():
        ex_content = exclude_path.read_text(encoding="utf-8")
        stripped = strip_exclude_block(ex_content)
        if stripped != ex_content:
            with exclude_path.open("w", encoding="utf-8", newline="\n") as fh:
                fh.write(stripped)
            print(f"dk: removed exclude block from {exclude_path}")
    for note in host_notes:
        print(f"dk: {note}")

    if root_action == "delete":
        root_dst.unlink()
        print(f"dk: removed {root_dst}")
    elif root_action == "unsplice":
        kept = strip_block(root_dst.read_text(encoding="utf-8")) + "\n"
        with root_dst.open("w", encoding="utf-8", newline="\n") as fh:
            fh.write(kept)
        print(f"dk: removed our block from {root_dst}, kept your content")
    return 0


def do_mcp(args) -> int:
    """Show the kit MCP servers, or switch one on or off."""
    target = Path(args.target).resolve()
    target_agents = target / HARNESS_DIR
    manifest = read_manifest(target_agents)
    if not manifest:
        die(f"no kit found at {target} -- run 'dk init' first")
    enabled = manifest.get("mcp_servers")
    enabled = available_mcp_servers() if enabled is None else enabled

    if args.action is None:
        for name in source_mcp_servers():
            short = mcp_short(name)
            print(f"  {short:<10} {'on ' if name in enabled else 'off'}  "
                  f"`dk mcp {'off' if name in enabled else 'on'} {short}`")
        return 0

    if not args.names:
        die(f"name a server to switch {args.action}: {', '.join(mcp_short(n) for n in available_mcp_servers())}")
    names = resolve_mcp_names(args.names)
    wanted = [n for n in available_mcp_servers()
              if (n in enabled and n not in names) or (n in names and args.action == "on")]
    manifest["mcp_servers"] = wanted
    global MCP_SERVERS
    MCP_SERVERS = wanted
    before = {p for p in config_paths() if (target / p).is_file()}
    if PLATFORM == "claude":
        note, manifest["mcp_added"] = merge_claude_mcp(target, manifest.get("mcp_added", []), wanted, False)
    elif PLATFORM == "codex":
        note, manifest["mcp_added"] = merge_codex_mcp(target, manifest.get("mcp_added", []), wanted, False)
    else:
        note = sync_mcp_plugins(target, target_agents, manifest)
    if PLATFORM != DEFAULT_PLATFORM:
        manifest["created"] = track_created(target, before, manifest)
        update_git_exclude(target, exclude_entries(manifest["files"], manifest["created"]),
                           dry_run=False, only_if_present=True)
    write_json(target_agents / MANIFEST_NAME, manifest)
    print(f"{', '.join(mcp_short(n) for n in names)} {args.action}: {note}")
    print("restart the agent session to load the change")
    return 0


def do_worktree(args) -> int:
    """`git worktree add`, then install the same kit into the new worktree."""
    source = Path(args.source).resolve()
    manifest = read_manifest(source / HARNESS_DIR)
    if not manifest:
        die(f"no kit installed at {source} -- run this from a worktree that has one")
    prefix = git_repo_prefix(source)
    proc = subprocess.run(["git", "-C", str(source), "worktree", "add", args.path, *args.git_args])
    if proc.returncode != 0:
        return proc.returncode
    worktree = Path(args.path)
    if not worktree.is_absolute():
        worktree = (Path.cwd() / worktree).resolve()
    target = worktree / prefix if prefix else worktree
    optional = manifest.get("mcp_servers")
    argv = ["init", str(target), "--platform", manifest.get("platform", DEFAULT_PLATFORM),
            "--profile", manifest.get("profile", "full")]
    if optional is not None:
        argv += ["--mcp", ",".join(mcp_short(n) for n in optional) or "none"]
    return main(argv)


def do_list(args) -> int:
    print(f"dk source {SOURCE_AGENTS}  (commit {source_commit()})\n")
    for kind in ("rules", "agents", "skills"):
        names = components(kind)
        print(f"{kind} ({len(names)})")
        line = "  "
        for name in names:
            if len(line) + len(name) > 78:
                print(line)
                line = "  "
            line += name + "  "
        if line.strip():
            print(line)
        print()
    try:
        hooks = json.loads((SOURCE_AGENTS / "hooks.json").read_text(encoding="utf-8"))
        print(f"hooks ({len(hooks)})")
        for name, cfg in hooks.items():
            flag = "on " if cfg.get("enabled") else "off"
            events = [k for k in cfg if k not in ("_comment", "enabled")]
            print(f"  [{flag}] {name:<24} {', '.join(events)}")
        print()
    except Exception:
        pass
    print(f"root files ({1 if (SOURCE_ROOT / ROOT_DOC).is_file() else 0})")
    print(f"  {ROOT_DOC:<10} delegation rule, spliced into the target's root file")
    print()
    print("platforms (--platform)")
    print(f"  {'antigravity':<12} .agents/ + AGENTS.md (default)")
    print(f"  {'claude':<12} .claude/ + CLAUDE.md; hooks in .claude/settings*.json, MCP in .mcp.json")
    print(f"  {'codex':<12} .agents/ (skills, rules, hooks) + .codex/agents/*.toml + AGENTS.md (rules")
    print(f"  {'':<12} inlined); hooks in .codex/hooks.json, MCP in .codex/config.toml")
    print()
    print("profiles")
    print(f"  {'full':<10} everything above (default)")
    for name, spec in PROFILES.items():
        counts = ", ".join(f"{len(v)} {k}" for k, v in spec.items())
        print(f"  {name:<10} {counts}")
    print()
    print("mcp servers")
    for name, (pdir, _) in mcp_plugin_map().items():
        short = mcp_short(name)
        rule = ("on when design-analyzer or figma-builder ships" if short == "figma"
                else "on when icon-scout, design-analyzer, asset-generator, or figma-builder ships" if short == "iconify"
                else "on by default")
        print(f"  {short:<10} {rule} (plugins/{pdir})")
    return 0


def _has_crawl_flag(args: list[str], short: str, long: str) -> bool:
    for arg in args:
        if arg == short or arg == long or arg.startswith(long + "="):
            return True
        if short and arg.startswith(short) and len(arg) > len(short) and not arg.startswith("--"):
            return True
    return False


def build_crawl_cmd(crawl_args: list[str], cwd: Path | None = None) -> list[str]:
    """Build the command to invoke main.py, defaulting --output-dir to <cwd>/output."""
    crawler_entry = REPO_ROOT / "main.py"
    if not crawler_entry.is_file():
        die(f"no {crawler_entry} -- crawler not found")
    args = list(crawl_args)
    asking_help = "-h" in args or "--help" in args
    if not asking_help and not _has_crawl_flag(args, "-o", "--output-dir"):
        out_dir = ((cwd or Path.cwd()) / "output").resolve()
        args.extend(["--output-dir", str(out_dir)])
    return [sys.executable, str(crawler_entry), *args]


def do_crawl(crawl_args: list[str]) -> int:
    """Delegate crawling to main.py with inherited stdio."""
    proc = subprocess.run(build_crawl_cmd(crawl_args))
    return proc.returncode


# --------------------------------------------------------------------------
# argument parsing
# --------------------------------------------------------------------------

def add_platform_flag(p: argparse.ArgumentParser) -> None:
    p.add_argument("--platform", default=None, choices=PLATFORMS,
                   help=f"agent host: {', '.join(PLATFORMS)} (default: {DEFAULT_PLATFORM} "
                        "on init, whichever is installed otherwise)")


def add_selection_flags(p: argparse.ArgumentParser) -> None:
    add_platform_flag(p)
    p.add_argument("--profile", default="full",
                   help="full (default), " + ", ".join(PROFILES))
    p.add_argument("--skills", help="comma-separated skill names (overrides profile)")
    p.add_argument("--agents", help="comma-separated agent names (overrides profile)")
    p.add_argument("--rules", help="comma-separated rule names (overrides profile)")
    p.add_argument("--no-skills", action="store_true")
    p.add_argument("--no-agents", action="store_true")
    p.add_argument("--no-rules", action="store_true")
    p.add_argument("--no-hooks", action="store_true", help="skip hooks.json and hooks/")
    p.add_argument("--mcp", default=None,
                   help="MCP servers to enable, comma-separated: figma, iconify, or none "
                        "(default: servers used by the selected agents)")
    p.add_argument("--no-mcp", action="store_true", help="skip MCP config entirely")
    p.add_argument("--no-agents-md", action="store_true",
                   help=f"skip {ROOT_DOC} (leaves the project root untouched)")
    p.add_argument("--no-git-exclude", action="store_true",
                   help="skip updating .git/info/exclude -- for an install you commit "
                        "(Claude: hooks go in settings.json instead of settings.local.json)")
    p.add_argument("-n", "--dry-run", action="store_true", help="print the plan only")


def main(argv: list[str]) -> int:
    if not SOURCE_AGENTS.is_dir():
        die(f"no {SOURCE_AGENTS} -- run this from the DesignKit repo")

    parser = argparse.ArgumentParser(
        prog="dk", description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="copy kit/ into a project")
    p_init.add_argument("target", nargs="?", default=".",
                        help="target directory (default: .)")
    p_init.add_argument("--force", action="store_true",
                        help="proceed even if .agents/ already exists")
    p_init.add_argument("--prune", action="store_true", help=argparse.SUPPRESS)
    p_init.add_argument("--overwrite-local", action="store_true", help=argparse.SUPPRESS)
    add_selection_flags(p_init)

    p_up = sub.add_parser("update", help="re-copy, keeping locally edited files")
    p_up.add_argument("target", nargs="?", default=".",
                      help="target directory (default: .)")
    p_up.add_argument("--overwrite-local", action="store_true",
                      help="replace files you edited since install")
    p_up.add_argument("--prune", action="store_true",
                      help="delete files the new profile no longer ships")
    p_up.add_argument("--force", action="store_true", help=argparse.SUPPRESS)
    add_selection_flags(p_up)

    p_st = sub.add_parser("status", help="show what is installed and what drifted")
    p_st.add_argument("target", nargs="?", default=".",
                      help="target directory (default: .)")
    add_platform_flag(p_st)

    for cmd in ("remove", "undo", "undo-init"):
        p_cmd = sub.add_parser(
            cmd,
            help="delete the installed kit (reverses init)",
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )
        p_cmd.add_argument("target", nargs="?", default=".",
                           help="target directory (default: .)")
        p_cmd.add_argument("--force", action="store_true",
                           help="delete even with local edits or no manifest")
        p_cmd.add_argument("-n", "--dry-run", action="store_true",
                           help="print what would be removed")
        add_platform_flag(p_cmd)

    p_wt = sub.add_parser(
        "worktree",
        help="git worktree add, then install the same kit into it",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Create a git worktree and install the kit this one has -- same\n"
                    "profile and MCP configuration.\n\n"
                    "Examples:\n"
                    "  dk worktree add ../app-redesign -b design/redesign\n"
                    "  dk worktree add ../app-hotfix origin/main\n",
    )
    p_wt.add_argument("--from", dest="source", default=".",
                      help="the installed project to copy the setup from (default: .)")
    add_platform_flag(p_wt)
    p_wt.add_argument("action", choices=["add"])
    p_wt.add_argument("path", help="where to create the worktree")
    p_wt.add_argument("git_args", nargs=argparse.REMAINDER,
                      help="passed to `git worktree add` after the path (e.g. -b <branch>)")

    p_mcp = sub.add_parser(
        "mcp",
        help="show the kit MCP servers, or switch one on or off",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Show or switch the kit MCP servers (figma, iconify).\n"
                    "Restart the agent session after a change.\n\n"
                    "Examples:\n"
                    "  dk mcp                  list servers and whether they are on\n"
                    "  dk mcp off figma        stop loading the figma server\n"
                    "  dk mcp on figma iconify\n",
    )
    p_mcp.add_argument("action", nargs="?", choices=["on", "off"], default=None)
    p_mcp.add_argument("names", nargs="*", help="servers to switch (figma, iconify)")
    p_mcp.add_argument("--target", default=".", help="target directory (default: .)")
    add_platform_flag(p_mcp)

    sub.add_parser("list", help="show available components, profiles, and MCP servers")
    sub.add_parser("crawl", add_help=False, help="crawl Behance, Dribbble, Pinterest, Google Fonts, and Mobbin via main.py")

    if argv and argv[0] == "crawl":
        return do_crawl(argv[1:])

    args = parser.parse_args(argv)

    if args.command == "init":
        select_platform(args.platform or DEFAULT_PLATFORM)
        return do_install(args, updating=False)
    if args.command in ("update", "status", "remove", "undo", "undo-init", "mcp"):
        select_platform(detect_platform(Path(args.target).resolve(), args.platform))
    if args.command == "worktree":
        select_platform(detect_platform(Path(args.source).resolve(), args.platform))
    if args.command == "mcp":
        return do_mcp(args)
    if args.command == "worktree":
        return do_worktree(args)
    if args.command == "update":
        target_agents = Path(args.target).resolve() / HARNESS_DIR
        prev = read_manifest(target_agents)
        gave_profile = any(a == "--profile" or a.startswith("--profile=") for a in argv)
        if prev and not gave_profile:
            args.profile = prev.get("profile", "full")
        return do_install(args, updating=True)
    if args.command == "status":
        prev = read_manifest(Path(args.target).resolve() / HARNESS_DIR)
        global MCP_SERVERS
        MCP_SERVERS = (prev or {}).get("mcp_servers")
        return do_status(args)
    if args.command in ("remove", "undo", "undo-init"):
        return do_remove(args)
    if args.command == "list":
        return do_list(args)
    return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        raise SystemExit(130)
