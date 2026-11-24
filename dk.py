#!/usr/bin/env python3
"""
dk -- inject the Antigravity DesignKit agent harness into any project.

`kit/.agents/` (rules, skills, agents, hooks, plugins) lands at
`<target>/.agents/`, and `kit/AGENTS.md` carries the delegation rule at the
project root as a marker-delimited block so an existing `AGENTS.md` keeps its
own content and `undo` / `remove` takes back only the block it added.

Installed files are excluded individually in `.git/info/exclude` under a marked
block on `init` and `update`, leaving any overlapping or custom files in `.agents/`
tracked by git.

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
    return SOURCE_AGENTS / rel


def render(rel: str) -> bytes:
    return source_path(rel).read_bytes()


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


def plan_files(selection: dict, include_hooks: bool, include_mcp: bool) -> list[str]:
    plugin_dirs = mcp_plugin_dirs()
    wanted = set(wanted_mcp()) if include_mcp else set()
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
            pdir = plugin_dir_for_rel(rel)
            if pdir in plugin_dirs and not (include_mcp and (set(plugin_dirs[pdir]) & wanted)):
                continue
            if not selected(rel, selection):
                continue
            files.append(rel)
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


def source_block() -> str:
    src = SOURCE_ROOT / ROOT_DOC
    if not src.is_file():
        return ""
    return src.read_text(encoding="utf-8").strip()


def write_root_doc(target: Path, dry_run: bool) -> tuple[str, str | None]:
    """Install AGENTS.md at the target root. Returns (what happened, digest)."""
    block = source_block()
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
    """Build the marked block of individually excluded files for .git/info/exclude."""
    prefix_agents = f"/{prefix}.agents" if prefix else "/.agents"
    entries = set()
    for rel in rel_files:
        if rel == ROOT_DOC_KEY or rel.startswith(".."):
            continue
        entries.add(f"{prefix_agents}/{rel.replace(os.sep, '/')}")
    entries.add(f"{prefix_agents}/{MANIFEST_NAME}")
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


def do_install(args, updating: bool) -> int:
    target = Path(args.target).resolve()
    if not target.is_dir():
        die(f"target {target} is not a directory")
    target_agents = target / HARNESS_DIR
    if target_agents.resolve() == SOURCE_AGENTS.resolve():
        die("target is the kit source itself")

    manifest = read_manifest(target_agents)
    existing = target_agents.exists()

    if existing and not updating and not args.force:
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

    written, skipped, merged, unchanged_n = [], [], [], 0
    digests: dict[str, str] = {}

    for rel in files:
        src = SOURCE_AGENTS / rel
        dst = target_agents / rel
        data = render(rel)
        want = hashlib.sha256(data).hexdigest()
        if rel in protected:
            skipped.append(rel)
            digests[rel] = manifest["files"][rel] if manifest else want
            continue

        text = None
        if rel in MERGEABLE and dst.is_file() and manifest is None:
            text = merged_text(rel, src, dst)
            merged.append(rel)

        if not args.dry_run:
            dst.parent.mkdir(parents=True, exist_ok=True)
            if text is None:
                if dst.is_file() and sha256(dst) == want:
                    unchanged_n += 1
                    digests[rel] = want
                    continue
                dst.write_bytes(data)
                shutil.copymode(source_path(rel), dst)
            else:
                with dst.open("w", encoding="utf-8", newline="\n") as fh:
                    fh.write(text)
            digests[rel] = sha256(dst)
        else:
            digests[rel] = want
        written.append(rel)

    root_doc = None
    if not args.no_agents_md:
        root_doc, root_digest = write_root_doc(target, args.dry_run)
        if root_digest:
            digests[ROOT_DOC_KEY] = root_digest

    stale = []
    removed_mcp = False
    if manifest:
        shipped = set(files) | {ROOT_DOC_KEY}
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
        prune_empty_dirs(target_agents)

    if not args.dry_run:
        target_agents.mkdir(parents=True, exist_ok=True)
        write_manifest(target_agents, digests, args, {"mcp_servers": MCP_SERVERS})

    exclude_status = None
    exclude_n = 0
    if not args.no_git_exclude:
        all_exclude = set(files)
        if manifest:
            for rel in manifest.get("files", {}):
                if rel != ROOT_DOC_KEY and not rel.startswith("..") and (target_agents / rel).is_file():
                    all_exclude.add(rel)
        exclude_status, exclude_n = update_git_exclude(target, sorted(all_exclude), args.dry_run)

    verb = "would write" if args.dry_run else "wrote"
    print(f"dk {'update' if updating else 'init'} -> {target_agents}")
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
    if exclude_status:
        if exclude_status == "current":
            print("  git exclude  .git/info/exclude already current")
        else:
            print(f"  git exclude  {exclude_status} .git/info/exclude ({exclude_n} entries)")
    for rel in merged:
        print(f"  merged       {rel} (your entries kept, kit entries added)")
    for rel in skipped:
        print(f"  kept local   {rel} (edited since install; --overwrite-local to replace)")
    for rel in stale:
        print(f"  {'pruned' if args.prune and not args.dry_run else 'orphaned'}       {rel}"
              + ("" if args.prune else " (no longer in profile; --prune to delete)"))
    if not existing and not args.dry_run:
        print("\nNext: open the project in Antigravity. `AGENTS.md` and `.agents/rules/*.md`")
        print("load always; skills load on demand; hooks run with CWD = .agents/ and need")
        print("`python3` or `python` on PATH.")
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
          f"  profile {manifest.get('profile', '?')}"
          f"  commit {manifest.get('commit', '?')}")
    print(f"  source       {manifest.get('source', '?')}")
    if "mcp_servers" in manifest:
        print(f"  mcp          {mcp_summary(manifest.get('mcp_servers'))}")

    now = source_commit()
    if manifest.get("commit") not in (now, "unknown"):
        print(f"  SOURCE MOVED source is now {now} -- run `update`")

    outdated = []
    for rel, digest in manifest.get("files", {}).items():
        if rel == ROOT_DOC_KEY:
            continue
        if source_path(rel).is_file() and render_digest(rel) != digest and rel not in state["modified"]:
            outdated.append(rel)

    if ROOT_DOC_KEY in manifest.get("files", {}):
        root_dst = target / ROOT_DOC
        here = extract_block(root_dst.read_text(encoding="utf-8")) if root_dst.is_file() else ""
        if not here:
            print(f"  {ROOT_DOC:<12} block missing -- run `update` to restore it")
        elif here != source_block():
            print(f"  {ROOT_DOC:<12} block differs from source -- run `update`")
        else:
            print(f"  {ROOT_DOC:<12} block current")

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
            if rel == ROOT_DOC_KEY or rel.startswith(".."):
                continue
            p = target_agents / rel
            if p.is_file():
                files_to_delete.append(p)
    manifest_file = target_agents / MANIFEST_NAME
    if manifest_file.is_file() and manifest_file not in files_to_delete:
        files_to_delete.append(manifest_file)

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

    prune_empty_dirs(target_agents)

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
    note = sync_mcp_plugins(target, target_agents, manifest)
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
    argv = ["init", str(target), "--profile", manifest.get("profile", "full")]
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

def add_selection_flags(p: argparse.ArgumentParser) -> None:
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
                   help="skip updating .git/info/exclude")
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

    sub.add_parser("list", help="show available components, profiles, and MCP servers")
    sub.add_parser("crawl", add_help=False, help="crawl Behance, Dribbble, Pinterest, Google Fonts, and Mobbin via main.py")

    if argv and argv[0] == "crawl":
        return do_crawl(argv[1:])

    args = parser.parse_args(argv)

    if args.command == "init":
        return do_install(args, updating=False)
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
