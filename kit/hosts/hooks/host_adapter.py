#!/usr/bin/env python3
"""
Claude Code / Codex -> Antigravity hook adapter.

The hook scripts beside this file were written against Antigravity's hook contract
(`toolCall.args`, `conversationId`, `{"decision": ...}` verdicts, CWD = the harness
dir). Claude Code and Codex speak a different one -- nearly the same as each other.
Rather than fork the scripts, `dk init --platform claude|codex` wires every hook
through this file, which translates the payload in, runs the unchanged script
in-process, and translates the verdict out.

    host_adapter.py <claude|codex> <Event> <script.py> [script args...]
    host_adapter.py claude SessionStart

Mapping:
  PreToolUse    Claude Write/Edit/MultiEdit and Codex apply_patch (one call per file
                in the patch) -> write_to_file / replace_file_content args; Bash ->
                run_command {CommandLine}. A `deny` from any of them becomes
                permissionDecision deny. Pass verdicts ("ask") defer to the host's own
                permission flow -- auto-approving every write because a gate passed
                would be a policy change, not a port.
  Stop          `{"decision":"continue"}` becomes `{"decision":"block"}`, which both
                hosts read as "keep going" with `reason` as the next prompt.
  SessionStart  Claude only: exports AGY_CONVERSATION_ID = session_id through
                CLAUDE_ENV_FILE so loop.py names its ledger after the session the
                Stop gate sees. Codex has no equivalent; the Stop gate finds the loop
                through the transcript instead (stop_verifier.resolve_session).

A subagent's tool calls carry `agent_id` / `agent_type` on both hosts; that is how
write_guard tells the root session from a delegate here, instead of scanning
Antigravity's brain dirs.

Fails open on every error: says nothing a host would act on, and exits 0.
"""

from __future__ import annotations

import io
import json
import os
import re
import runpy
import sys
from pathlib import Path

# In-process imports must not litter the install with __pycache__.
sys.dont_write_bytecode = True

HOOKS_DIR = Path(__file__).resolve().parent
HARNESS_DIR = HOOKS_DIR.parent

# How each host names the Antigravity tools a hook reason may mention.
TOOL_NAMES = {
    "claude": {
        "view_file": "Read",
        "write_to_file": "Write",
        "multi_replace_file_content": "Edit",
        "replace_file_content": "Edit",
        "grep_search": "Grep",
        "list_dir": "Glob",
        "run_command": "Bash",
        "invoke_subagent": "Agent",
        "send_message": "SendMessage",
        "TypeName": "subagent_type",
    },
    "codex": {
        "view_file": "cat",
        "write_to_file": "apply_patch",
        "multi_replace_file_content": "apply_patch",
        "replace_file_content": "apply_patch",
        "grep_search": "rg",
        "list_dir": "ls",
        "run_command": "exec_command",
        "invoke_subagent": "spawn_agent",
        "TypeName": "agent_type",
    },
}
AGENTS_PATH_RE = re.compile(r"(?<![\w.])\.agents(?=[/`\s'\")]|$)")
PATCH_FILE_RE = re.compile(r"^\*\*\* (Add|Update|Delete) File: (.+?)\s*$|^\*\*\* Move to: (.+?)\s*$", re.M)


def for_host(host: str, text: str) -> str:
    """Rename Antigravity tools (and, for Claude, `.agents/` paths) in text the agent reads."""
    if host == "claude":
        text = AGENTS_PATH_RE.sub(".claude", text)
    names = TOOL_NAMES.get(host, {})
    if not names:
        return text
    pattern = re.compile(r"\b(" + "|".join(sorted(names, key=len, reverse=True)) + r")\b")
    return pattern.sub(lambda m: names[m.group(1)], text)


def conversation_id(payload: dict) -> str:
    if payload.get("agent_id"):
        return str(payload["agent_id"])
    return str(payload.get("session_id") or "")


def is_subagent(payload: dict) -> bool:
    return bool(payload.get("agent_id") or payload.get("agent_type"))


def patch_calls(patch: str, cwd: str) -> list[dict]:
    """One Antigravity write call per file a Codex apply_patch touches."""
    calls = []
    for m in PATCH_FILE_RE.finditer(patch or ""):
        op, path = (m.group(1), m.group(2)) if m.group(1) else ("Add", m.group(3))
        if cwd and not os.path.isabs(path):
            path = os.path.join(cwd, path)
        name = "write_to_file" if op == "Add" else "replace_file_content"
        content_key = "CodeContent" if op == "Add" else "ReplacementContent"
        calls.append({"name": name, "args": {"TargetFile": path, content_key: ""}})
    return calls


def tool_calls(payload: dict) -> list[dict]:
    name = payload.get("tool_name") or ""
    inp = payload.get("tool_input") or {}
    if not isinstance(inp, dict):
        inp = {}
    if name == "Write":
        return [{"name": "write_to_file",
                 "args": {"TargetFile": inp.get("file_path"), "CodeContent": inp.get("content", "")}}]
    if name == "Edit":
        return [{"name": "replace_file_content",
                 "args": {"TargetFile": inp.get("file_path"),
                          "ReplacementContent": inp.get("new_string", "")}}]
    if name == "MultiEdit":
        edits = inp.get("edits") or []
        return [{"name": "multi_replace_file_content",
                 "args": {"TargetFile": inp.get("file_path"),
                          "ReplacementContent": "\n".join(e.get("new_string", "") for e in edits)}}]
    if name == "apply_patch":
        return patch_calls(str(inp.get("command") or ""), str(payload.get("cwd") or ""))
    if name == "Bash":
        return [{"name": "run_command", "args": {"CommandLine": inp.get("command", "")}}]
    return [{"name": name, "args": inp}]


def agy_payload(payload: dict, event: str, call: dict | None = None) -> dict:
    project = os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or str(HARNESS_DIR.parent)
    out = {
        "conversationId": conversation_id(payload),
        "transcriptPath": payload.get("transcript_path"),
        "workspacePaths": [project],
    }
    if call is not None:
        out["toolCall"] = call
    if event == "Stop":
        out["terminationReason"] = "NO_TOOL_CALL"
        out["fullyIdle"] = True
    return out


def run_script(script: str, args: list[str], stdin_payload: dict) -> dict:
    """Run a hook script in-process with CWD = harness dir, as Antigravity would."""
    saved = sys.argv, sys.stdin, sys.stdout, os.getcwd()
    path = HOOKS_DIR / Path(script).name
    sys.argv = [str(path), *args]
    sys.stdin = io.StringIO(json.dumps(stdin_payload))
    sys.stdout = io.StringIO()
    try:
        os.chdir(HARNESS_DIR)
        try:
            runpy.run_path(str(path), run_name="__main__")
        except SystemExit:
            pass
        text = sys.stdout.getvalue().strip().splitlines()
    finally:
        sys.argv, sys.stdin, sys.stdout = saved[0], saved[1], saved[2]
        os.chdir(saved[3])
    try:
        return json.loads(text[-1]) if text else {}
    except ValueError:
        return {}


def on_pretooluse(host: str, payload: dict, script: str, args: list[str]) -> dict:
    if script == "write_guard.py" and is_subagent(payload):
        return {}
    for call in tool_calls(payload):
        verdict = run_script(script, args, agy_payload(payload, "PreToolUse", call))
        if verdict.get("decision") == "deny":
            return {"hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": for_host(host, str(verdict.get("reason") or "denied")),
            }}
    return {}


def on_stop(host: str, payload: dict, script: str, args: list[str]) -> dict:
    verdict = run_script(script, args, agy_payload(payload, "Stop"))
    if verdict.get("decision") == "continue":
        return {"decision": "block", "reason": for_host(host, str(verdict.get("reason") or ""))}
    return {}


def on_session_start(payload: dict) -> dict:
    env_file = os.environ.get("CLAUDE_ENV_FILE")
    session = re.sub(r"[^A-Za-z0-9._-]", "_", str(payload.get("session_id") or ""))
    if env_file and session:
        with open(env_file, "a", encoding="utf-8") as fh:
            fh.write(f"export AGY_CONVERSATION_ID={session}\n")
    return {}


def main(argv: list[str]) -> int:
    out: dict = {}
    try:
        host, event = (argv + ["", ""])[:2]
        script, args = (argv[2], argv[3:]) if len(argv) > 2 else ("", [])
        payload = json.loads(sys.stdin.read() or "{}")
        if not isinstance(payload, dict):
            payload = {}
        if event == "SessionStart":
            out = on_session_start(payload)
        elif event == "PreToolUse":
            out = on_pretooluse(host, payload, script, args)
        elif event == "Stop":
            out = on_stop(host, payload, script, args)
    except Exception as exc:  # fail open: our bug must not block the agent
        print(f"host_adapter: {type(exc).__name__}: {exc}", file=sys.stderr)
        out = {}
    if out:
        print(json.dumps(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
