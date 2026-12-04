# DesignKit (`dk`)

> **Injectable design harness CLI for Antigravity, Claude Code and Codex — Figma pipeline, Iconify & design tokens, brand/slide skills, and deterministic guardrails.**

DesignKit packages a portable `.agents/` harness under `kit/` and injects it cleanly into any project via `dk` (`dk.py`) without polluting git status. The kit is written once, for Antigravity, and rendered for Claude Code or Codex at install time (`--platform`). It also houses the DesignKit crawler for Behance, Dribbble, Pinterest, Google Fonts, and Mobbin (`main.py`).

---

## Global Setup (Clone & Install)

```bash
git clone https://github.com/impeterwayne/DesignKit.git
cd DesignKit

# Install globally via npm (recommended):
npm install -g .
# Or link during local development:
npm link
```

Verify the CLI is accessible (or invoke `python dk.py --help` directly with stdlib Python 3):
```bash
dk --help
```

---

## Quickstart

Navigate to any project directory and inject the harness:

```bash
# Install full DesignKit harness (default)
dk init

# Install Figma-only design pipeline (design-analyzer, asset-generator, figma-builder)
dk init --profile figma

# Install brand/slides/HTML design profile (uses executor, no Figma pipeline)
dk init --profile brand

# Install minimal profile (lean, loop, design-system + core agents)
dk init --profile minimal

# Install for Claude Code or Codex instead of Antigravity (any profile)
dk init --platform claude
dk init --platform codex --profile figma
```

### What `dk init` does
1. **Injects `.agents/`**: Copies rules, skills, 8 agent personas, hooks, and MCP plugins (`plugins/`) from `kit/.agents/` into `<target>/.agents/`.
2. **Splices Delegation Rule into `AGENTS.md`**: Adds a marker-delimited `<!-- dk:orchestrate:start -->` block at the project root while preserving existing notes.
3. **Local Git Exclusion**: Excludes each installed file individually in `.git/info/exclude` (`# <!-- dk:exclude:start -->`), keeping `git status` clean without modifying `.gitignore` or hiding custom files in `.agents/`.

---

## Platforms (`--platform`)

| | `antigravity` *(default)* | `claude` | `codex` |
| :--- | :--- | :--- | :--- |
| Harness | `.agents/` | `.claude/` | `.agents/` (skills, rules, hooks, scripts) |
| Root doc | `AGENTS.md` | `CLAUDE.md` | `AGENTS.md`, with `rules/*.md` inlined (Codex has no rules dir) |
| Agents | `.agents/agents/*.md` | `.claude/agents/*.md` (tools mapped; `claude --agent orchestrator` plans) | `.codex/agents/*.toml`; the session itself is the orchestrator |
| Hooks | `.agents/hooks.json` | `.claude/settings.local.json` (`settings.json` with `--no-git-exclude`) | `.codex/hooks.json` |
| MCP servers | `.agents/plugins/*/` | `.mcp.json` | marked block in `.codex/config.toml` |

- **One kit, rendered per host.** Tool names in prose and agent tool lists are rewritten (`view_file` → `Read` / `cat`, `invoke_subagent` → `Agent` / `spawn_agent`, ...), and for Claude `.agents/` paths become `.claude/`.
- **Hooks run unchanged.** Claude and Codex call `hooks/host_adapter.py <claude|codex> <Event> <script>`, which translates the host's hook payload to Antigravity's, runs `stop_verifier.py` / `write_guard.py` in-process, and translates the verdict back. It fails open.
- **Your config is kept.** `dk` merges into `settings*.json`, `.mcp.json`, `.codex/hooks.json` and `.codex/config.toml`; a same-named MCP server you defined yourself wins, and `undo` removes only what `dk` added (deleting a file only if `dk` created it and nothing else is left). Config files `dk` created are git-excluded with the rest.
- **One `.agents/` host per project.** Antigravity and Codex share `.agents/` and `AGENTS.md`, so a project carries one of them; `dk update --platform codex --prune` (or `antigravity`) switches in place. Claude installs alongside either; pass `--platform` to `update`/`status`/`undo`/`mcp` when more than one is installed.
- **Codex needs two one-time approvals:** trust the project (Codex ignores `.codex/` — agents, hooks, MCP — in an untrusted project), then approve the kit's hooks in `/hooks`. Hook commands locate the adapter with `git rev-parse --show-toplevel`.

---

## CLI Reference

| Command | Description |
| :--- | :--- |
| `dk init [target]` | Injects the kit into `target` (default: `.`). |
| `dk update [target]` | Re-syncs kit files while preserving your local edits (keeps the installed platform and profile). |
| `dk update [target] --prune` | Updates and removes files no longer in the active profile. |
| `dk status [target]` | Shows installed commit, MCP state, `AGENTS.md` status, and drifted files. |
| `dk undo [target]` | Cleanly reverses `init`, restoring `AGENTS.md` and `.git/info/exclude` (`remove` / `undo-init` aliases). |
| `dk list` | Lists all available rules, agents, skills, hooks, profiles, and MCP servers. |
| `dk mcp` | Lists kit MCP servers (`figma`, `iconify`); `dk mcp on|off <name>` toggles them. |
| `dk worktree add <path> [git args]` | Runs `git worktree add`, then installs the same kit profile and MCP selection into the new worktree. |
| `dk crawl [crawler options]` | Runs the Behance, Dribbble, Pinterest, Google Fonts & Mobbin crawler (`main.py`), defaulting `--output-dir` to `./output`. |

Flags: `--platform {antigravity,claude,codex}`, `--profile {full,figma,brand,minimal}`, `--skills <names>`, `--agents <names>`, `--rules <names>`, `--no-skills`, `--no-agents`, `--no-rules`, `--no-hooks`, `--mcp <names|none>`, `--no-mcp`, `--no-agents-md`, `--no-git-exclude`, `--force`, `--overwrite-local`, `--prune`, `-n/--dry-run`.

---

## Profiles

| Profile | Skills | Agents | Rules |
| :--- | :---: | :---: | :---: |
| **`full`** *(default)* | All 11 | All 8 | All 3 |
| **`figma`** | 8 (`figma-design-workflow`, `icon-search`, `design-system`, `ui-ux-pro-max`, `brand`, `design`, `lean`, `loop`) | 7 (`orchestrator`, `explore`, `icon-scout`, `oracle`, `design-analyzer`, `asset-generator`, `figma-builder`) | 3 (`design`, `pipeline`, `lean`) |
| **`brand`** | 10 (`brand`, `design`, `design-system`, `banner-design`, `slides`, `ui-styling`, `ui-ux-pro-max`, `icon-search`, `lean`, `loop`) | 5 (`orchestrator`, `explore`, `icon-scout`, `oracle`, `executor`) | 2 (`design`, `lean`) |
| **`minimal`** | 3 (`lean`, `loop`, `design-system`) | 4 (`orchestrator`, `explore`, `oracle`, `executor`) | 2 (`design`, `lean`) |

---

## Kit Architecture (8 Agents)

| Agent | Role |
| :--- | :--- |
| `orchestrator` | Main-session planner (`mainAgent`) — plans, dispatches, and verifies without writing files. |
| `explore` | Read-only codebase and token discovery (fire 2–3 in parallel). |
| `icon-scout` | Read-only icon search and selection (`iconify` MCP / `icon-search` CLI) returning verified `<prefix>:<icon>` mappings. |
| `oracle` | Read-only design critique, AA contrast/accessibility review, and hard debugging. |
| `executor` | General file edits, token updates, HTML deliverables, skill scripts, and validator runs. |
| `design-analyzer` | Pipeline stage 1 (read-only except spec) — turns a Figma node, reference, or brief into `docs/<topic>/design-spec.md`. |
| `asset-generator` | Pipeline stage 2 — sources `iconify` MCP icons, generates assets, and updates `assets/design-tokens.{json,css}`. |
| `figma-builder` | Pipeline stage 3 — builds token-bound, bounds-verified frames in Figma (or HTML for decks/banners/social). |

### Hooks
- **`stop-verifier`** (*enabled*): Holds a registered goal loop (`loop.py`) open until all recorded goals and evidence checks pass.
- **`root-write-guard`** (*disabled by default*): Enforces delegation from `AGENTS.md` by blocking source edits from the root session.

---

## Kit Development & Tests

All kit payload source files live under `kit/` (`kit/AGENTS.md` and `kit/.agents/`). `kit/hosts/` holds files only the Claude and Codex installs ship (the hook adapter); per-host wording edits live in `dk.py` (`*_ROOT_DOC_EDITS`, `PROSE_EDITS`), and a test fails if the kit text they match changes.

```bash
python3 -m unittest -v tests/test_dk.py
python3 kit/.agents/scripts/loop.py --self-test
python3 kit/.agents/hooks/stop_verifier.py --self-test
python3 kit/.agents/hooks/write_guard.py --self-test
python3 kit/.agents/skills/icon-search/scripts/search_icons.py --self-test
```

---

## DesignKit Crawl4AI - Behance, Dribbble, Pinterest, Google Fonts & Mobbin Crawler

A high-performance, asynchronous web scraping and extraction suite for **Dribbble**, **Behance**, **Pinterest**, **Google Fonts**, and **Mobbin** built on **[Crawl4AI](https://github.com/unclecode/crawl4ai)**, **Playwright**, and **aiohttp**.

It uses your exported session cookies for Dribbble, Behance, Pinterest, and Mobbin (`cookies/mobbin.json`) to bypass paywalls, rate-limits, and login prompts, and queries Google Fonts metadata/download manifests directly (no cookies required) to extract high-resolution media, font files, CSS2 embed snippets, structured metadata, engagement metrics, tags, and descriptions for any design keyword (e.g. `neubrutalism`, `glassmorphism`, `wallet`, `fintech`, `Space Grotesk`, `sans serif`) or direct Mobbin screen/app/flow URLs.

### Features

- **Automated Cookie Sanitization**: Converts standard browser extension cookie exports (`dribbble.json`, `benhance.json`, `pinterest.json`, `mobbin.json`) into Playwright/Crawl4AI compliant format.
- **Two-Stage Crawling Pipeline**:
  1. **Search Phase**: Scrapes search result listings across multiple pages or infinite feeds with pagination/virtual-scroll collection (supports multi-platform Mobbin screens and app matching, and Google Fonts full-catalog filtering).
  2. **Detail Phase**: Asynchronously visits project/shot/pin/specimen/screen detail pages to extract complete descriptions, multi-image galleries, font files, CSS2 embeds, and full-resolution media.
- **High-Resolution Asset Extraction**:
  - **Mobbin**: Unlocks full device-resolution app screens (1179×2556, 1206×2622, etc.) using automated parameter upscaling (`f=webp&w=1920&q=85&fit=shrink-cover`) inspired by `mobbin-unlocked`, extracting app branding, platform, flows, and categories.
  - **Behance**: Intelligent quality hierarchy (`source` > `fs_webp` > `1400_opt_1` > `max_1200`) and deduplication.
  - **Dribbble**: Unconstrained CDN original assets (stripping dynamic crop/resize parameters).
  - **Pinterest**: Extracts `i.pinimg.com/originals` (plus story/carousel images and video streams) from embedded pin state, falling back safely to `736x` closeup media.
  - **Google Fonts**: Extracts variable/static `.ttf` font files, variable axes (`wght`, `opsz`, etc.), weights/styles, CSS2 stylesheet URLs, license, designer bios, subsets, and daily request/integration stats.
- **Embedded Metadata Extraction**: Extracts schema.org JSON-LD (`VisualArtwork`, `ImageObject`) and interaction statistics.
- **Built-in Concurrent Media Downloader**: Optionally downloads all full-resolution project images, GIFs, videos, and `.ttf` font files directly to organized folders.
- **Multi-Format Export**: Generates structured JSON, CSV, and summary reports.
- **CLI & Python API**: Flexible CLI with rich terminal formatting and clean async Python API.

### Crawler Installation

Ensure you have Python 3.10+ installed.

```bash
pip install -r requirements.txt
playwright install chromium
```

### Quick Start (Crawler CLI)

Run via `dk crawl ...` (from any project directory; defaults `--output-dir` to `./output`) or directly with `python main.py ...`:

```bash
# Crawl all platforms for a keyword (default: neubrutalism)
dk crawl --keyword neubrutalism --platform all --pages 1 --limit 10

# Crawl Mobbin for mobile UI/UX inspiration (keyword search)
dk crawl -k "wallet" -p mobbin --limit 10 --download-images

# Crawl Mobbin via direct screen URL or app screens URL
dk crawl -k "https://mobbin.com/screens/0ada0064-2b80-41f9-bfaa-f265f7233afb" -p mobbin --download-images
dk crawl -k "https://mobbin.com/apps/all-trails-ios-66ac61f7-f9ea-4c45-b512-b2fadf7e027b/9d2ea5c9-3431-4fd3-9098-df867890782a/screens" -p mobbin --limit 15 --download-images

# Crawl Dribbble only
dk crawl --keyword neubrutalism --platform dribbble --pages 2 --limit 15

# Crawl Behance only
dk crawl --keyword neubrutalism --platform behance --pages 2 --limit 15

# Crawl Pinterest only and download at least 50 original images (default limit: 50)
dk crawl --keyword neubrutalism --platform pinterest --download-images

# Crawl Google Fonts by family name, category, or mood (aliases: ggfont, google-fonts, gfonts)
dk crawl -k "Space Grotesk" -p google_fonts --download-images
dk crawl -k "sans serif" -p ggfont --limit 5

# Crawl and download all high-resolution images/GIFs/videos/fonts locally
dk crawl --keyword neubrutalism --platform all --pages 1 --limit 5 --download-images

# Search results only (without visiting detail pages)
dk crawl --keyword neubrutalism --platform all --pages 2 --limit 0
```

### Crawler CLI Options Reference

| Option | Short | Default | Description |
| :--- | :--- | :--- | :--- |
| `--keyword` | `-k` | `neubrutalism` | Target search keyword (e.g. `neubrutalism`, `wallet`, `Space Grotesk`, or direct Mobbin URL) |
| `--platform` | `-p` | `all` | Platform to scrape: `all`, `dribbble`, `behance`, `pinterest`, `google_fonts`, or `mobbin` (aliases: `mobb`, `ggfont`, `google-fonts`, `gfonts`) |
| `--pages` | | `1` | Number of search result pages to fetch per platform |
| `--limit` | `-l` | `10` (`50` Pinterest) | Maximum detail pages to crawl per platform (`0` for search only) |
| `--concurrency` | `-c` | `3` | Number of concurrent detail page scrapers |
| `--download-images`| | `False` | Download all project/shot/font media assets locally |
| `--output-dir` | `-o` | `output` | Directory for JSON, CSV, and downloaded media |
| `--headless` / `--no-headless` | | `--headless` | Run browser in background or visible window |

### Output Data Structure

Outputs are written to the `output/` directory:

1. **Search Results**: `output/<platform>_<keyword>_search.{json,csv}`
2. **Detail Results**: `output/<platform>_<keyword>_details.{json,csv}`
3. **Master Summary**: `output/all_<keyword>_summary.json`
4. **Markdown Docs**: `output/markdown/INDEX.md`, per-post docs under `output/markdown/{behance,dribbble,google_fonts}/`, and a single combined collection file `output/markdown/pinterest/<keyword>.md` for Pinterest
5. **Downloaded Media** (when `--download-images` is active): `output/media/<platform>/<project_id>_<title>/001_<filename>.<ext>`

### Python Programmatic Usage

```python
import asyncio
from crawler.config import CrawlerConfig
from crawler.orchestrator import DesignCrawlerManager

async def run_crawl():
    config = CrawlerConfig(
        keyword="neubrutalism",
        platform="all",
        max_search_pages=1,
        detail_limit=5,
        download_images=False,
    )

    manager = DesignCrawlerManager(config)
    result = await manager.run()

    print(f"Scraped {result.total_search_items} search items and {result.total_detail_items} detail items.")

if __name__ == "__main__":
    asyncio.run(run_crawl())
```
