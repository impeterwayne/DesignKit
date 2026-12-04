import json
import os
import re
import site
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DK_SCRIPT = REPO_ROOT / "dk.py"
KIT_ROOT = REPO_ROOT / "kit"
KIT_AGENTS = KIT_ROOT / ".agents"

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
import dk  # noqa: E402


def run_dk(*args, cwd=None) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(DK_SCRIPT), *args]
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


class TestDkExcludeAndUndo(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.target = Path(self.temp_dir.name)
        subprocess.run(["git", "init"], cwd=self.target, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Tester"], cwd=self.target, check=True)
        subprocess.run(["git", "config", "user.email", "tester@example.com"], cwd=self.target, check=True)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_init_with_overlapping_files_and_git_exclude(self):
        custom_file = self.target / ".agents" / "custom" / "my_tool.py"
        custom_file.parent.mkdir(parents=True, exist_ok=True)
        custom_file.write_text("print('custom')", encoding="utf-8")

        exclude_file = self.target / ".git" / "info" / "exclude"
        exclude_file.parent.mkdir(parents=True, exist_ok=True)
        exclude_file.write_text("# Pre-existing comment\n*.user_ignore\n", encoding="utf-8")

        res = run_dk("init", "--force", "--profile", "minimal", cwd=self.target)
        self.assertEqual(res.returncode, 0, f"dk init failed: {res.stderr}")

        target_agents = self.target / ".agents"
        self.assertTrue((target_agents / ".dk.json").is_file())
        self.assertTrue(custom_file.is_file())

        exclude_text = exclude_file.read_text(encoding="utf-8")
        self.assertIn("# Pre-existing comment", exclude_text)
        self.assertIn("*.user_ignore", exclude_text)
        self.assertIn("# <!-- dk:exclude:start -->", exclude_text)
        self.assertIn("# <!-- dk:exclude:end -->", exclude_text)
        self.assertIn("/.agents/.dk.json", exclude_text)

        self.assertNotIn("\n/.agents/\n", exclude_text)
        self.assertNotIn("\n.agents/\n", exclude_text)
        self.assertNotIn("\n/.agents\n", exclude_text)
        self.assertNotIn("my_tool.py", exclude_text)

        git_status = subprocess.run(
            ["git", "status", "--porcelain", "-uall"], cwd=self.target, capture_output=True, text=True, check=True
        ).stdout
        self.assertIn(".agents/custom/my_tool.py", git_status)
        self.assertNotIn(".agents/rules/", git_status)
        self.assertNotIn(".agents/.dk.json", git_status)

        ci_kit = subprocess.run(["git", "check-ignore", ".agents/.dk.json"], cwd=self.target, capture_output=True)
        self.assertEqual(ci_kit.returncode, 0)
        ci_custom = subprocess.run(["git", "check-ignore", ".agents/custom/my_tool.py"], cwd=self.target, capture_output=True)
        self.assertEqual(ci_custom.returncode, 1)

        res_dry = run_dk("undo", "--dry-run", cwd=self.target)
        self.assertEqual(res_dry.returncode, 0)
        self.assertIn("would delete", res_dry.stdout)
        self.assertIn("preserve", res_dry.stdout)
        self.assertTrue((target_agents / ".dk.json").is_file())
        self.assertTrue(custom_file.is_file())

        res_undo = run_dk("undo", cwd=self.target)
        self.assertEqual(res_undo.returncode, 0, f"dk undo failed: {res_undo.stderr}")
        self.assertIn("preserved", res_undo.stdout)

        self.assertFalse((target_agents / ".dk.json").is_file())
        self.assertFalse((target_agents / "rules" / "lean.md").is_file())
        self.assertTrue(custom_file.is_file())
        self.assertTrue(target_agents.is_dir())

        clean_exclude = exclude_file.read_text(encoding="utf-8")
        self.assertNotIn("# <!-- dk:exclude:start -->", clean_exclude)
        self.assertNotIn("# <!-- dk:exclude:end -->", clean_exclude)
        self.assertNotIn("/.agents/.dk.json", clean_exclude)
        self.assertIn("# Pre-existing comment", clean_exclude)
        self.assertIn("*.user_ignore", clean_exclude)
        self.assertFalse((self.target / "AGENTS.md").exists())

    def test_undo_init_alias_and_clean_removal_when_no_overlap(self):
        res_init = run_dk("init", str(self.target), "--profile", "minimal")
        self.assertEqual(res_init.returncode, 0, res_init.stderr)
        self.assertTrue((self.target / ".agents").is_dir())

        res_undo = run_dk("undo-init", str(self.target))
        self.assertEqual(res_undo.returncode, 0, res_undo.stderr)
        self.assertFalse((self.target / ".agents").exists())

    def test_agents_md_splicing_refresh_and_unsplicing(self):
        root_doc = self.target / "AGENTS.md"
        user_content = "# My Project Notes\nDo not break this."
        root_doc.write_text(user_content, encoding="utf-8")

        res_init = run_dk("init", "--profile", "minimal", cwd=self.target)
        self.assertEqual(res_init.returncode, 0, res_init.stderr)
        spliced = root_doc.read_text(encoding="utf-8")
        self.assertIn("# My Project Notes", spliced)
        self.assertIn("<!-- dk:orchestrate:start -->", spliced)
        self.assertIn("<!-- dk:orchestrate:end -->", spliced)

        # Simulate stale block and confirm update refreshes only the marked block.
        root_doc.write_text(
            user_content + "\n\n<!-- dk:orchestrate:start -->\nstale\n<!-- dk:orchestrate:end -->\n",
            encoding="utf-8",
        )
        res_up = run_dk("update", cwd=self.target)
        self.assertEqual(res_up.returncode, 0, res_up.stderr)
        refreshed = root_doc.read_text(encoding="utf-8")
        self.assertIn("# My Project Notes", refreshed)
        self.assertNotIn("\nstale\n", refreshed)

        res_undo = run_dk("undo", cwd=self.target)
        self.assertEqual(res_undo.returncode, 0, res_undo.stderr)
        self.assertEqual(root_doc.read_text(encoding="utf-8").strip(), user_content)

    def test_local_modifications_protection_on_update_and_undo(self):
        res_init = run_dk("init", str(self.target), "--profile", "minimal")
        self.assertEqual(res_init.returncode, 0, res_init.stderr)

        manifest = json.loads((self.target / ".agents" / ".dk.json").read_text(encoding="utf-8"))
        first_rel = next(k for k in manifest["files"] if not k.startswith(".."))
        installed_file = self.target / ".agents" / first_rel
        installed_file.write_text("local modification", encoding="utf-8")

        res_up = run_dk("update", str(self.target))
        self.assertEqual(res_up.returncode, 0, res_up.stderr)
        self.assertIn("kept local", res_up.stdout)
        self.assertEqual(installed_file.read_text(encoding="utf-8"), "local modification")

        res_undo = run_dk("undo", str(self.target))
        self.assertNotEqual(res_undo.returncode, 0)
        self.assertIn("refusing to delete local edits", res_undo.stderr)
        self.assertTrue(installed_file.is_file())

        res_up_ow = run_dk("update", str(self.target), "--overwrite-local")
        self.assertEqual(res_up_ow.returncode, 0, res_up_ow.stderr)
        self.assertNotEqual(installed_file.read_text(encoding="utf-8"), "local modification")

        installed_file.write_text("local modification 2", encoding="utf-8")
        res_force = run_dk("remove", str(self.target), "--force")
        self.assertEqual(res_force.returncode, 0, res_force.stderr)
        self.assertFalse((self.target / ".agents").exists())

    def test_selection_and_skip_flags(self):
        res_dry = run_dk("init", "--dry-run", "--profile", "minimal", cwd=self.target)
        self.assertEqual(res_dry.returncode, 0, res_dry.stderr)
        self.assertFalse((self.target / ".agents").exists())

        res = run_dk(
            "init", "--no-git-exclude", "--no-hooks", "--no-mcp", "--no-agents-md",
            "--skills", "lean", "--agents", "executor", "--rules", "lean",
            cwd=self.target,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertFalse((self.target / "AGENTS.md").exists())
        self.assertFalse((self.target / ".agents" / "hooks.json").exists())
        self.assertFalse((self.target / ".agents" / "hooks").exists())
        self.assertFalse((self.target / ".agents" / "mcp_config.json").exists())
        self.assertFalse((self.target / ".agents" / "plugins").exists())
        self.assertEqual([p.name for p in (self.target / ".agents" / "skills").iterdir()], ["lean"])
        self.assertEqual([p.name for p in (self.target / ".agents" / "agents").iterdir()], ["executor.md"])
        self.assertEqual([p.name for p in (self.target / ".agents" / "rules").iterdir()], ["lean.md"])
        exclude_file = self.target / ".git" / "info" / "exclude"
        if exclude_file.is_file():
            self.assertNotIn("dk:exclude", exclude_file.read_text(encoding="utf-8"))


class TestProfilesMcpAndWorktree(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.target = Path(self.temp_dir.name)
        subprocess.run(["git", "init"], cwd=self.target, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Tester"], cwd=self.target, check=True)
        subprocess.run(["git", "config", "user.email", "tester@example.com"], cwd=self.target, check=True)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _manifest(self, root=None):
        base = root or self.target
        return json.loads((base / ".agents" / ".dk.json").read_text(encoding="utf-8"))

    def _servers(self, root=None):
        base = root or self.target
        plugins_dir = base / ".agents" / "plugins"
        if not plugins_dir.is_dir():
            return {}
        servers = {}
        for cfg in sorted(plugins_dir.glob("*/mcp_config.json")):
            servers.update(json.loads(cfg.read_text(encoding="utf-8")).get("mcpServers", {}))
        return servers

    def test_profiles_update_carryover_and_prune(self):
        res_full = run_dk("init", "--no-git-exclude", cwd=self.target)
        self.assertEqual(res_full.returncode, 0, res_full.stderr)
        self.assertEqual(len(list((self.target / ".agents" / "agents").iterdir())), 8)
        self.assertEqual(len(list((self.target / ".agents" / "skills").iterdir())), 11)

        res_figma = run_dk("update", "--profile", "figma", "--prune", "--no-git-exclude", cwd=self.target)
        self.assertEqual(res_figma.returncode, 0, res_figma.stderr)
        self.assertEqual(self._manifest()["profile"], "figma")
        # Flag-less update carries figma forward.
        res_up = run_dk("update", "--no-git-exclude", cwd=self.target)
        self.assertEqual(res_up.returncode, 0, res_up.stderr)
        self.assertEqual(self._manifest()["profile"], "figma")
        agents = {p.stem for p in (self.target / ".agents" / "agents").iterdir()}
        self.assertEqual(
            agents,
            {"orchestrator", "explore", "icon-scout", "oracle", "design-analyzer", "asset-generator", "figma-builder"},
        )
        rules = {p.stem for p in (self.target / ".agents" / "rules").iterdir()}
        self.assertEqual(rules, {"design", "pipeline", "lean"})

        res_brand = run_dk("update", "--profile", "brand", "--prune", "--no-git-exclude", cwd=self.target)
        self.assertEqual(res_brand.returncode, 0, res_brand.stderr)
        self.assertEqual(self._manifest()["profile"], "brand")
        agents_brand = {p.stem for p in (self.target / ".agents" / "agents").iterdir()}
        self.assertEqual(agents_brand, {"orchestrator", "explore", "icon-scout", "oracle", "executor"})
        self.assertFalse((self.target / ".agents" / "rules" / "pipeline.md").exists())

    def test_mcp_defaults_toggles_and_status(self):
        res_minimal = run_dk("init", "--profile", "minimal", "--no-git-exclude", cwd=self.target)
        self.assertEqual(res_minimal.returncode, 0, res_minimal.stderr)
        self.assertEqual(self._servers(), {})
        self.assertEqual(self._manifest()["mcp_servers"], [])
        self.assertFalse((self.target / ".agents" / "mcp_config.json").exists())

        # Turning an MCP plugin on after a profile with 0 MCP plugins works.
        res_minimal_on = run_dk("mcp", "on", "figma", cwd=self.target)
        self.assertEqual(res_minimal_on.returncode, 0, res_minimal_on.stderr)
        self.assertEqual(set(self._servers()), {"figma_mcp_design"})
        self.assertTrue((self.target / ".agents" / "plugins" / "figma" / "plugin.json").is_file())

        # Brand profile ships icon-scout, so iconify MCP enables by default.
        res_brand = run_dk("init", "--force", "--profile", "brand", "--no-git-exclude", cwd=self.target)
        self.assertEqual(res_brand.returncode, 0, res_brand.stderr)
        self.assertEqual(set(self._servers()), {"iconify"})
        self.assertEqual(self._manifest()["mcp_servers"], ["iconify"])

        # Explicit --agents icon-scout also defaults to iconify MCP.
        res_scout = run_dk("init", "--force", "--agents", "icon-scout", "--no-git-exclude", cwd=self.target)
        self.assertEqual(res_scout.returncode, 0, res_scout.stderr)
        self.assertEqual(set(self._servers()), {"iconify"})

        res_figma = run_dk("init", "--force", "--profile", "figma", "--no-git-exclude", cwd=self.target)
        self.assertEqual(res_figma.returncode, 0, res_figma.stderr)
        self.assertEqual(set(self._servers()), {"figma_mcp_design", "iconify"})
        self.assertFalse((self.target / ".agents" / "mcp_config.json").exists())
        figma_plugin = json.loads((self.target / ".agents" / "plugins" / "figma" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(figma_plugin["name"], "figma")
        self.assertTrue((self.target / ".agents" / "plugins" / "figma" / "mcp_config.json").is_file())

        res_only_figma = run_dk("init", "--force", "--mcp", "figma", "--no-git-exclude", cwd=self.target)
        self.assertEqual(res_only_figma.returncode, 0, res_only_figma.stderr)
        self.assertEqual(set(self._servers()), {"figma_mcp_design"})
        self.assertEqual(
            self._servers()["figma_mcp_design"],
            {"command": "npx", "args": ["-y", "@impeterwayne/figma_mcp_design@latest"]},
        )
        self.assertFalse((self.target / ".agents" / "plugins" / "iconify").exists())

        res_none = run_dk("init", "--force", "--mcp", "none", "--no-git-exclude", cwd=self.target)
        self.assertEqual(res_none.returncode, 0, res_none.stderr)
        self.assertEqual(self._servers(), {})
        self.assertFalse((self.target / ".agents" / "plugins" / "figma").exists())

        # Toggle MCP on a clean install (with git exclude) and confirm status + git status stay clean.
        res_init = run_dk("init", "--force", cwd=self.target)
        self.assertEqual(res_init.returncode, 0, res_init.stderr)
        res_off = run_dk("mcp", "off", "figma", cwd=self.target)
        self.assertEqual(res_off.returncode, 0, res_off.stderr)
        self.assertEqual(set(self._servers()), {"iconify"})
        self.assertFalse((self.target / ".agents" / "plugins" / "figma").exists())
        self.assertIn("figma      off", run_dk("mcp", cwd=self.target).stdout)
        status_out = run_dk("status", cwd=self.target).stdout
        self.assertIn("0 edited locally", status_out)
        self.assertIn("0 stale vs source", status_out)
        git_status = subprocess.run(
            ["git", "status", "--porcelain", "-uall"], cwd=self.target, capture_output=True, text=True, check=True
        ).stdout
        self.assertNotIn(".agents/plugins/", git_status)

        # Preserve user MCP plugins across toggles and updates.
        mine_dir = self.target / ".agents" / "plugins" / "mine"
        mine_dir.mkdir(parents=True, exist_ok=True)
        (mine_dir / "plugin.json").write_text(json.dumps({"name": "mine"}), encoding="utf-8")
        (mine_dir / "mcp_config.json").write_text(json.dumps({"mcpServers": {"mine": {"command": "x"}}}), encoding="utf-8")

        run_dk("update", cwd=self.target)
        self.assertEqual(set(self._servers()), {"mine", "iconify"})

        res_on = run_dk("mcp", "on", "figma", cwd=self.target)
        self.assertEqual(res_on.returncode, 0, res_on.stderr)
        self.assertEqual(set(self._servers()), {"mine", "figma_mcp_design", "iconify"})
        git_status_after_on = subprocess.run(
            ["git", "status", "--porcelain", "-uall"], cwd=self.target, capture_output=True, text=True, check=True
        ).stdout
        self.assertNotIn(".agents/plugins/figma/", git_status_after_on)

        # Legacy migration: unmodified top-level mcp_config.json is removed on update.
        legacy_cfg = self.target / ".agents" / "mcp_config.json"
        legacy_cfg.write_text('{"mcpServers": {}}\n', encoding="utf-8")
        manifest_path = self.target / ".agents" / ".dk.json"
        manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest_data["files"]["mcp_config.json"] = dk.sha256(legacy_cfg)
        manifest_path.write_text(json.dumps(manifest_data), encoding="utf-8")
        res_mig = run_dk("update", cwd=self.target)
        self.assertEqual(res_mig.returncode, 0, res_mig.stderr)
        self.assertFalse(legacy_cfg.exists())
        self.assertEqual(set(self._servers()), {"mine", "figma_mcp_design", "iconify"})

        self.assertNotEqual(run_dk("mcp", "on", "bogus", cwd=self.target).returncode, 0)

    def test_list_repo_root_allowed_and_refuse_kit_source(self):
        res_list = run_dk("list")
        self.assertEqual(res_list.returncode, 0, res_list.stderr)
        self.assertIn("agents (8)", res_list.stdout)
        self.assertIn("skills (11)", res_list.stdout)
        self.assertIn("rules (3)", res_list.stdout)
        self.assertIn("icon-scout", res_list.stdout)
        self.assertIn("icon-search", res_list.stdout)

        res_kit = run_dk("init", str(KIT_ROOT))
        self.assertNotEqual(res_kit.returncode, 0)
        self.assertIn("target is the kit source itself", res_kit.stderr)

        res_root = run_dk("init", "--dry-run", "--force", cwd=REPO_ROOT)
        self.assertEqual(res_root.returncode, 0, res_root.stderr)
        self.assertIn(f"dk init -> {REPO_ROOT / '.agents'}", res_root.stdout)

    def test_worktree_add_installs_same_profile_and_mcp(self):
        (self.target / "README.md").write_text("init\n", encoding="utf-8")
        subprocess.run(["git", "add", "README.md"], cwd=self.target, check=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=self.target, capture_output=True, check=True)

        self.assertEqual(
            run_dk("init", "--profile", "figma", "--mcp", "iconify", cwd=self.target).returncode,
            0,
        )
        wt_path = self.target.parent / f"{self.target.name}-wt"
        try:
            res_wt = run_dk("worktree", "add", str(wt_path), "-b", "feature/design", cwd=self.target)
            self.assertEqual(res_wt.returncode, 0, res_wt.stderr)
            self.assertEqual(self._manifest(wt_path)["profile"], "figma")
            self.assertEqual(set(self._servers(wt_path)), {"iconify"})
        finally:
            subprocess.run(["git", "-C", str(self.target), "worktree", "remove", "--force", str(wt_path)],
                           capture_output=True)


class TestKitPayloadIntegrity(unittest.TestCase):
    def test_payload_structure_and_roster(self):
        tracked_agents = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "ls-files", ".agents"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        self.assertEqual(tracked_agents, "", "root .agents/ must be moved into kit/.agents/ and not tracked")
        if (REPO_ROOT / ".agents").exists():
            self.assertTrue((REPO_ROOT / ".agents" / ".dk.json").is_file(), "root .agents/ must only come from dk init")
        self.assertTrue((KIT_ROOT / "AGENTS.md").is_file())
        agents_text = (KIT_ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("<!-- dk:orchestrate:start -->", agents_text)
        self.assertIn("<!-- dk:orchestrate:end -->", agents_text)
        self.assertFalse((KIT_AGENTS / "rules" / "orchestrate.md").exists())

        agents = {p.stem for p in (KIT_AGENTS / "agents").iterdir() if p.suffix == ".md"}
        self.assertEqual(
            agents,
            {"orchestrator", "explore", "icon-scout", "oracle", "executor", "design-analyzer", "asset-generator", "figma-builder"},
        )
        self.assertFalse((KIT_AGENTS / "agents" / "worker-quick.md").exists())
        self.assertFalse((KIT_AGENTS / "agents" / "worker-deep.md").exists())

        for skill_rel in (
            "SKILL.md",
            "references/icon-sets.md",
            "scripts/search_icons.py",
        ):
            self.assertTrue(
                (KIT_AGENTS / "skills" / "icon-search" / skill_rel).is_file(),
                f"missing icon-search/{skill_rel}",
            )

        self.assertFalse((KIT_AGENTS / "mcp_config.json").exists())
        for plugin_name in ("figma", "iconify"):
            for fname in ("plugin.json", "mcp_config.json"):
                p = KIT_AGENTS / "plugins" / plugin_name / fname
                self.assertTrue(p.is_file(), f"missing {p}")
                json.loads(p.read_text(encoding="utf-8"))

        for path in KIT_ROOT.rglob("*"):
            if path.is_file() and path.suffix in {".md", ".py", ".json"}:
                content = path.read_text(encoding="utf-8", errors="ignore")
                self.assertNotIn("worker-quick", content, str(path))
                self.assertNotIn("worker-deep", content, str(path))

    def test_kit_self_tests_pass(self):
        for script in (
            KIT_AGENTS / "scripts" / "loop.py",
            KIT_AGENTS / "hooks" / "stop_verifier.py",
            KIT_AGENTS / "hooks" / "write_guard.py",
            KIT_AGENTS / "skills" / "icon-search" / "scripts" / "search_icons.py",
        ):
            res = subprocess.run([sys.executable, str(script), "--self-test"], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, f"{script}:\n{res.stdout}{res.stderr}")


ANTIGRAVITY_TOOLS = (
    "view_file", "write_to_file", "replace_file_content", "multi_replace_file_content",
    "grep_search", "list_dir", "run_command", "invoke_subagent", "TypeName",
)
GOALS = [{
    "id": "g1", "objective": "o", "deliverables": ["a.html"],
    "criteria": [{"pass_condition": "exit 0", "scenario": "true", "expected_evidence": "exit code 0"}],
    "constraints": [], "stop_when": "done",
}]


class HostPlatformBase(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.target = Path(self.temp_dir.name)
        subprocess.run(["git", "init"], cwd=self.target, capture_output=True, check=True)
        # Hooks run in-process from the adapter; a fresh HOME keeps write_guard from
        # reading this machine's Antigravity transcripts.
        self.home = self.target / "_home"
        self.home.mkdir()
        self.env = {**os.environ, "HOME": str(self.home), "USERPROFILE": str(self.home)}

    def tearDown(self):
        self.temp_dir.cleanup()

    def dk(self, *args, ok=True):
        res = run_dk(*args, cwd=self.target)
        if ok:
            self.assertEqual(res.returncode, 0, f"dk {' '.join(args)}:\n{res.stdout}{res.stderr}")
        return res

    def hook(self, adapter: Path, *argv, payload: dict, env: dict | None = None) -> dict:
        res = subprocess.run([sys.executable, str(adapter), *argv], input=json.dumps(payload),
                             cwd=self.target, capture_output=True, text=True, env=env or self.env)
        self.assertEqual(res.returncode, 0, res.stderr)
        return json.loads(res.stdout) if res.stdout.strip() else {}

    def open_loop(self, loop_py: Path, session: str) -> None:
        goals = self.target / "_goals.json"
        goals.write_text(json.dumps(GOALS), encoding="utf-8")
        res = subprocess.run([sys.executable, str(loop_py), "create-goals", "--session", session,
                              "--brief", "t", "--goals-json", str(goals), "--json"],
                             cwd=self.target, capture_output=True, text=True, env=self.env)
        self.assertEqual(res.returncode, 0, res.stderr)

    def excluded(self, rel: str) -> bool:
        return subprocess.run(["git", "check-ignore", "-q", rel], cwd=self.target).returncode == 0

    def assert_prose_rewritten(self, root: Path, forbidden: str) -> None:
        for path in root.rglob("*.md"):
            text = path.read_text(encoding="utf-8")
            for tool in ANTIGRAVITY_TOOLS:
                self.assertNotRegex(text, rf"\b{tool}\b", f"{path} still says {tool}")
            self.assertNotIn("agy --agent", text, str(path))
            self.assertNotRegex(text, forbidden, str(path))


class TestClaudePlatform(HostPlatformBase):
    def test_layout_rendering_and_exclusion(self):
        res = self.dk("init", "--platform", "claude")
        self.assertIn("platform     claude", res.stdout)
        claude = self.target / ".claude"
        self.assertEqual(json.loads((claude / ".dk.json").read_text(encoding="utf-8"))["platform"], "claude")
        for rel in ("skills/lean/SKILL.md", "rules/design.md", "agents/oracle.md",
                    "hooks/host_adapter.py", "hooks/stop_verifier.py", "scripts/loop.py"):
            self.assertTrue((claude / rel).is_file(), rel)
        self.assertFalse((claude / "hooks.json").exists())
        self.assertFalse((claude / "plugins").exists())
        self.assertFalse((self.target / ".agents").exists())
        self.assertFalse((self.target / "AGENTS.md").exists())

        claude_md = (self.target / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("<!-- dk:orchestrate:start -->", claude_md)
        self.assertIn("`.claude/rules/design.md`", claude_md)
        self.assertIn("Several `Agent` calls in one message run in parallel", claude_md)
        self.assert_prose_rewritten(claude, r"(?<![\w.~])\.agents/")
        self.assertNotRegex(claude_md, r"(?<![\w.])\.agents/")

        oracle = (claude / "agents" / "oracle.md").read_text(encoding="utf-8")
        self.assertIn("tools: Read, Grep, Glob\n", oracle)
        self.assertNotIn("subagent:", oracle)
        orchestrator = (claude / "agents" / "orchestrator.md").read_text(encoding="utf-8")
        self.assertIn("claude --agent orchestrator", orchestrator)
        self.assertIn("tools: Read, Grep, Glob, Agent\n", orchestrator)
        self.assertNotIn("mainAgent", orchestrator)

        settings = json.loads((claude / "settings.local.json").read_text(encoding="utf-8"))
        commands = [h["command"] for entries in settings["hooks"].values() for e in entries for h in e["hooks"]]
        self.assertTrue(any("host_adapter.py\" claude SessionStart" in c for c in commands))
        self.assertTrue(any("host_adapter.py\" claude Stop stop_verifier.py" in c for c in commands))
        self.assertFalse(any("write_guard" in c for c in commands))  # disabled in hooks.json
        self.assertTrue(all(c.endswith("|| true") for c in commands))
        self.assertFalse((claude / "settings.json").exists())
        mcp = json.loads((self.target / ".mcp.json").read_text(encoding="utf-8"))
        self.assertEqual(set(mcp["mcpServers"]), {"figma_mcp_design", "iconify"})

        for rel in (".claude/agents/oracle.md", ".claude/settings.local.json", ".mcp.json", ".claude/.dk.json"):
            self.assertTrue(self.excluded(rel), rel)
        status = subprocess.run(["git", "status", "--porcelain", "-uall"], cwd=self.target,
                                capture_output=True, text=True, check=True).stdout
        self.assertEqual(sorted(line[3:] for line in status.splitlines() if not line[3:].startswith("_")),
                         ["CLAUDE.md"])

        st = self.dk("status").stdout
        self.assertIn("platform claude", st)
        self.assertIn("hooks        wired in .claude/settings.local.json", st)
        self.assertIn("0 stale vs source", st)

    def test_project_config_survives_install_and_undo(self):
        claude = self.target / ".claude"
        claude.mkdir()
        mine = {"permissions": {"allow": ["Bash(ls:*)"]},
                "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo mine"}]}]}}
        (claude / "settings.local.json").write_text(json.dumps(mine), encoding="utf-8")
        (self.target / ".mcp.json").write_text(json.dumps({"mcpServers": {"iconify": {"command": "mine"}}}),
                                               encoding="utf-8")
        (claude / "agents").mkdir()
        (claude / "agents" / "oracle.md").write_text("my oracle\n", encoding="utf-8")
        (self.target / "CLAUDE.md").write_text("# Mine\n", encoding="utf-8")

        res = self.dk("init", "--platform", "claude")
        self.assertIn("kept yours   agents/oracle.md", res.stdout)
        self.assertEqual((claude / "agents" / "oracle.md").read_text(encoding="utf-8"), "my oracle\n")
        settings = json.loads((claude / "settings.local.json").read_text(encoding="utf-8"))
        self.assertEqual(settings["permissions"], mine["permissions"])
        self.assertEqual(len(settings["hooks"]["Stop"]), 2)
        servers = json.loads((self.target / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]
        self.assertEqual(servers["iconify"], {"command": "mine"})  # the project's entry wins
        self.assertIn("figma_mcp_design", servers)

        self.dk("mcp", "off", "figma", "iconify")
        servers = json.loads((self.target / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]
        self.assertEqual(servers, {"iconify": {"command": "mine"}})

        self.dk("undo")
        self.assertEqual(json.loads((claude / "settings.local.json").read_text(encoding="utf-8")), mine)
        self.assertEqual(json.loads((self.target / ".mcp.json").read_text(encoding="utf-8")),
                         {"mcpServers": {"iconify": {"command": "mine"}}})
        self.assertEqual((self.target / "CLAUDE.md").read_text(encoding="utf-8").strip(), "# Mine")
        self.assertEqual((claude / "agents" / "oracle.md").read_text(encoding="utf-8"), "my oracle\n")
        self.assertFalse((claude / ".dk.json").exists())

    def test_committed_install_wires_settings_json(self):
        self.dk("init", "--platform", "claude", "--profile", "minimal", "--no-git-exclude")
        claude = self.target / ".claude"
        self.assertIn("hooks", json.loads((claude / "settings.json").read_text(encoding="utf-8")))
        self.assertFalse((claude / "settings.local.json").exists())
        self.assertFalse(self.excluded(".claude/agents/oracle.md"))
        self.dk("undo")
        self.assertFalse((claude / "settings.json").exists())
        self.assertFalse(claude.exists())

    def test_adapter_translates_hooks(self):
        self.dk("init", "--platform", "claude", "--profile", "minimal")
        claude = self.target / ".claude"
        adapter = claude / "hooks" / "host_adapter.py"
        session = "3f0e8c1a-claude-session"

        write = {"session_id": session, "tool_name": "Write",
                 "tool_input": {"file_path": str(self.target / "x.css"), "content": "a{}"}}
        denied = self.hook(adapter, "claude", "PreToolUse", "write_guard.py", payload=write)
        hso = denied["hookSpecificOutput"]
        self.assertEqual(hso["permissionDecision"], "deny")
        self.assertIn("Agent(subagent_type='executor')", hso["permissionDecisionReason"])
        self.assertIn(".claude/hooks/write_guard.py --off", hso["permissionDecisionReason"])
        self.assertEqual(self.hook(adapter, "claude", "PreToolUse", "write_guard.py",
                                   payload={**write, "agent_id": "a1", "agent_type": "executor"}), {})
        md = {**write, "tool_input": {"file_path": str(self.target / "notes.md"), "content": "x"}}
        self.assertEqual(self.hook(adapter, "claude", "PreToolUse", "write_guard.py", payload=md), {})

        stop = {"session_id": session, "transcript_path": None, "stop_hook_active": False}
        self.assertEqual(self.hook(adapter, "claude", "Stop", "stop_verifier.py", payload=stop), {})
        self.open_loop(claude / "scripts" / "loop.py", session)
        blocked = self.hook(adapter, "claude", "Stop", "stop_verifier.py", payload=stop)
        self.assertEqual(blocked["decision"], "block")
        self.assertIn(".claude/scripts/loop.py checkpoint", blocked["reason"])

        env_file = self.target / "_env"
        self.hook(adapter, "claude", "SessionStart", payload={"session_id": session},
                  env={**self.env, "CLAUDE_ENV_FILE": str(env_file)})
        self.assertEqual(env_file.read_text(encoding="utf-8"), f"export AGY_CONVERSATION_ID={session}\n")
        self.assertEqual(list(claude.rglob("__pycache__")), [])

    def test_coexists_with_antigravity(self):
        self.dk("init", "--profile", "minimal")
        self.dk("init", "--platform", "claude", "--profile", "minimal")
        ambiguous = self.dk("status", ok=False)
        self.assertNotEqual(ambiguous.returncode, 0)
        self.assertIn("pass --platform", ambiguous.stderr)
        exclude = (self.target / ".git" / "info" / "exclude").read_text(encoding="utf-8")
        self.assertIn("# <!-- dk:exclude:start -->", exclude)
        self.assertIn("# <!-- dk:exclude:claude:start -->", exclude)

        self.dk("undo", "--platform", "claude")
        self.assertFalse((self.target / ".claude").exists())
        self.assertFalse((self.target / "CLAUDE.md").exists())
        exclude = (self.target / ".git" / "info" / "exclude").read_text(encoding="utf-8")
        self.assertNotIn("dk:exclude:claude", exclude)
        self.assertIn("/.agents/.dk.json", exclude)
        self.assertIn("platform antigravity", self.dk("status").stdout)


class TestCodexPlatform(HostPlatformBase):
    def test_layout_rendering_and_exclusion(self):
        res = self.dk("init", "--platform", "codex", "--profile", "figma")
        self.assertIn("platform     codex", res.stdout)
        agents_dir = self.target / ".agents"
        codex = self.target / ".codex"
        self.assertEqual(json.loads((agents_dir / ".dk.json").read_text(encoding="utf-8"))["platform"], "codex")
        for rel in ("skills/icon-search/SKILL.md", "rules/pipeline.md", "hooks/host_adapter.py",
                    "scripts/loop.py"):
            self.assertTrue((agents_dir / rel).is_file(), rel)
        self.assertFalse((agents_dir / "agents").exists())
        self.assertFalse((agents_dir / "hooks.json").exists())
        self.assertFalse((agents_dir / "plugins").exists())

        import tomllib
        toml_agents = {p.stem: tomllib.loads(p.read_text(encoding="utf-8"))
                       for p in (codex / "agents").glob("*.toml")}
        # orchestrator is the session itself on Codex (mainAgent), never a spawnable agent
        self.assertEqual(set(toml_agents), {"explore", "icon-scout", "oracle", "design-analyzer",
                                            "asset-generator", "figma-builder"})
        for name, spec in toml_agents.items():
            # Codex agent files deny unknown fields
            self.assertEqual(set(spec), {"name", "description", "developer_instructions"}, name)
            self.assertEqual(spec["name"], name)
            self.assertTrue(spec["description"].strip())
            for tool in ANTIGRAVITY_TOOLS:
                self.assertNotRegex(spec["developer_instructions"], rf"\b{tool}\b", name)
        self.assertIn("You are read-only", toml_agents["explore"]["developer_instructions"])
        self.assertNotIn("You are read-only", toml_agents["asset-generator"]["developer_instructions"])
        self.assertIn("`$icon-search`", toml_agents["icon-scout"]["developer_instructions"])

        agents_md = (self.target / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("# Always-on rules", agents_md)
        for rule in ("design", "pipeline", "lean"):
            self.assertIn(f"<!-- .agents/rules/{rule}.md -->", agents_md)
        self.assertNotIn("trigger: always_on", agents_md)
        self.assertIn("`spawn_agent`", agents_md)
        self.assertLess(len(agents_md.encode("utf-8")), 32 * 1024)
        # (some skills carry their own `.claude/skills/...` paths from upstream; only ours matter)
        self.assert_prose_rewritten(agents_dir, r"\.claude/(rules|agents|hooks|scripts)/")
        self.assertEqual(agents_md.count("<!-- dk:orchestrate:start -->"), 1)

        hooks = json.loads((codex / "hooks.json").read_text(encoding="utf-8"))["hooks"]
        self.assertEqual(set(hooks), {"Stop"})
        command = hooks["Stop"][0]["hooks"][0]["command"]
        self.assertIn("git rev-parse --show-toplevel", command)
        self.assertIn('.agents/hooks/host_adapter.py" codex Stop stop_verifier.py', command)
        config = tomllib.loads((codex / "config.toml").read_text(encoding="utf-8"))
        self.assertEqual(set(config["mcp_servers"]), {"figma_mcp_design", "iconify"})

        for rel in (".agents/rules/lean.md", ".codex/agents/oracle.toml", ".codex/hooks.json",
                    ".codex/config.toml", ".agents/.dk.json"):
            self.assertTrue(self.excluded(rel), rel)
        st = self.dk("status").stdout
        self.assertIn("platform codex", st)
        self.assertIn("AGENTS.md    block current", st)
        self.assertIn("hooks        wired in .codex/hooks.json", st)
        self.assertIn("0 stale vs source", st)

        self.dk("undo")
        self.assertFalse(agents_dir.exists())
        self.assertFalse(codex.exists())
        self.assertFalse((self.target / "AGENTS.md").exists())

    def test_project_config_and_skills_survive(self):
        codex = self.target / ".codex"
        codex.mkdir()
        config = 'model = "gpt-x"\n\n[mcp_servers.iconify]\ncommand = "mine"\n\n[tui]\nfoo = 1\n'
        (codex / "config.toml").write_text(config, encoding="utf-8")
        skill = self.target / ".agents" / "skills" / "mine" / "SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text("---\nname: mine\ndescription: mine\n---\n", encoding="utf-8")

        self.dk("init", "--platform", "codex")
        import tomllib
        merged = tomllib.loads((codex / "config.toml").read_text(encoding="utf-8"))
        self.assertEqual(merged["model"], "gpt-x")
        self.assertEqual(merged["tui"], {"foo": 1})
        self.assertEqual(merged["mcp_servers"]["iconify"], {"command": "mine"})
        self.assertIn("figma_mcp_design", merged["mcp_servers"])
        self.assertFalse(self.excluded(".codex/config.toml"))  # the project's file, not ours

        self.dk("mcp", "off", "figma")
        self.assertNotIn("figma_mcp_design",
                         tomllib.loads((codex / "config.toml").read_text(encoding="utf-8"))["mcp_servers"])
        self.dk("mcp", "on", "figma")
        self.assertIn("figma_mcp_design",
                      tomllib.loads((codex / "config.toml").read_text(encoding="utf-8"))["mcp_servers"])

        self.dk("undo")
        self.assertEqual((codex / "config.toml").read_text(encoding="utf-8"), config)
        self.assertTrue(skill.is_file())
        self.assertFalse((codex / "hooks.json").exists())
        self.assertFalse((codex / "agents").exists())

    def test_adapter_gates_apply_patch_and_stop(self):
        self.dk("init", "--platform", "codex", "--profile", "minimal")
        adapter = self.target / ".agents" / "hooks" / "host_adapter.py"
        session = "8d2b5c7e-codex-session"
        patch = ("*** Begin Patch\n*** Update File: docs/notes.md\n@@\n-a\n+b\n"
                 "*** Add File: src/theme.css\n+a{}\n*** End Patch\n")
        call = {"session_id": session, "cwd": str(self.target), "tool_name": "apply_patch",
                "tool_input": {"command": patch}}
        denied = self.hook(adapter, "codex", "PreToolUse", "write_guard.py", payload=call)
        reason = denied["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertEqual(denied["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("theme.css", reason)
        self.assertIn("spawn_agent(agent_type='executor')", reason)
        self.assertEqual(self.hook(adapter, "codex", "PreToolUse", "write_guard.py",
                                   payload={**call, "agent_id": "a1", "agent_type": "executor"}), {})
        prose_only = {**call, "tool_input": {"command": patch.split("*** Add File")[0] + "*** End Patch\n"}}
        self.assertEqual(self.hook(adapter, "codex", "PreToolUse", "write_guard.py", payload=prose_only), {})

        # Codex exports no session id to the shell, so the Stop gate finds the loop
        # by the session id the loop was created under.
        stop = {"session_id": session, "cwd": str(self.target), "transcript_path": None,
                "stop_hook_active": False}
        self.assertEqual(self.hook(adapter, "codex", "Stop", "stop_verifier.py", payload=stop), {})
        self.open_loop(self.target / ".agents" / "scripts" / "loop.py", session)
        self.assertEqual(self.hook(adapter, "codex", "Stop", "stop_verifier.py", payload=stop)["decision"],
                         "block")

        # The wired command finds the adapter from any subdirectory of the repo. (A fresh
        # loop: a second Stop without ledger progress is let through as stuck, by design.)
        fresh = "8d2b5c7e-codex-session-2"
        self.open_loop(self.target / ".agents" / "scripts" / "loop.py", fresh)
        command = json.loads((self.target / ".codex" / "hooks.json").read_text(encoding="utf-8"))[
            "hooks"]["Stop"][0]["hooks"][0]["command"]
        sub = self.target / "deep" / "dir"
        sub.mkdir(parents=True)
        res = subprocess.run(["sh", "-c", command], input=json.dumps({**stop, "session_id": fresh}), cwd=sub,
                             capture_output=True, text=True, env=self.env)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(json.loads(res.stdout)["decision"], "block")

    def test_shares_agents_dir_with_antigravity(self):
        self.dk("init", "--profile", "minimal")
        clash = self.dk("init", "--platform", "codex", ok=False)
        self.assertNotEqual(clash.returncode, 0)
        self.assertIn("dk update --platform codex --prune", clash.stderr)

        self.dk("update", "--platform", "codex", "--prune")
        self.assertFalse((self.target / ".agents" / "agents").exists())
        self.assertFalse((self.target / ".agents" / "hooks.json").exists())
        self.assertTrue((self.target / ".codex" / "agents" / "oracle.toml").is_file())
        self.assertIn("platform codex", self.dk("status").stdout)  # detected, no flag

        self.dk("update", "--platform", "antigravity", "--prune")
        self.assertTrue((self.target / ".agents" / "agents" / "oracle.md").is_file())
        self.assertFalse((self.target / ".codex").exists())
        self.assertIn("platform antigravity", self.dk("status").stdout)


class TestHostRenderingSource(unittest.TestCase):
    """The sentence edits match the kit's text, so they cannot silently stop applying."""

    def test_root_doc_edits_match_the_kit(self):
        source = (KIT_ROOT / "AGENTS.md").read_text(encoding="utf-8").replace("\r\n", "\n")
        for old, _ in (*dk.CLAUDE_ROOT_DOC_EDITS, *dk.CODEX_ROOT_DOC_EDITS):
            self.assertIn(old, source)
        texts = [p.read_text(encoding="utf-8") for p in KIT_AGENTS.rglob("*.md")] + [source]
        for edits in dk.PROSE_EDITS.values():
            for pattern, _ in edits:
                self.assertTrue(any(re.search(pattern, t) for t in texts), pattern)

    def test_toml_string_round_trips(self):
        import tomllib
        for value in ("plain", "multi\nline 'quoted' \\ back", "has ''' triple\nline", "tab\tcr\r\nx"):
            self.assertEqual(tomllib.loads("v = " + dk.toml_string(value))["v"], value)


class TestCrawlSubcommand(unittest.TestCase):
    def test_help_lists_crawl(self):
        res = run_dk("--help")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("crawl", res.stdout)

    def test_build_crawl_cmd_output_dir_defaults_and_overrides(self):
        cwd = Path("/tmp/some-project")
        default_cmd = dk.build_crawl_cmd(["-k", "brutalism"], cwd=cwd)
        self.assertEqual(
            default_cmd,
            [sys.executable, str(REPO_ROOT / "main.py"), "-k", "brutalism", "--output-dir", str((cwd / "output").resolve())],
        )

        for override in (
            ["-o", "custom"],
            ["-ocustom"],
            ["--output-dir", "custom"],
            ["--output-dir=custom"],
            ["-h"],
            ["--help"],
        ):
            cmd = dk.build_crawl_cmd(override, cwd=cwd)
            self.assertEqual(cmd, [sys.executable, str(REPO_ROOT / "main.py"), *override])

    def test_crawl_help_runs_from_external_cwd(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ)
            if not os.access(Path.home(), os.W_OK):
                env["PYTHONUSERBASE"] = env.get("PYTHONUSERBASE") or site.USER_BASE
                env["HOME"] = tmp
            res = subprocess.run(
                [sys.executable, str(DK_SCRIPT), "crawl", "--help"],
                cwd=tmp,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("--keyword", res.stdout)
            self.assertIn("--platform", res.stdout)
            self.assertIn("--download-images", res.stdout)


if __name__ == "__main__":
    unittest.main()
