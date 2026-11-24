# DesignKit (`dk`)

> **Injectable Antigravity design harness CLI — Figma pipeline, Iconify & design tokens, brand/slide skills, and deterministic guardrails.**

DesignKit packages a portable `.agents/` harness under `kit/` and injects it cleanly into any project via `dk` (`dk.py`) without polluting git status. It also houses the DesignKit Crawl4AI crawler for Behance and Dribbble (`main.py`).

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
```

### What `dk init` does
1. **Injects `.agents/`**: Copies rules, skills, 7 agent personas, hooks, and MCP plugins (`plugins/`) from `kit/.agents/` into `<target>/.agents/`.
2. **Splices Delegation Rule into `AGENTS.md`**: Adds a marker-delimited `<!-- dk:orchestrate:start -->` block at the project root while preserving existing notes.
3. **Local Git Exclusion**: Excludes each installed file individually in `.git/info/exclude` (`# <!-- dk:exclude:start -->`), keeping `git status` clean without modifying `.gitignore` or hiding custom files in `.agents/`.

---

## CLI Reference

| Command | Description |
| :--- | :--- |
| `dk init [target]` | Injects the kit into `target` (default: `.`). |
| `dk update [target]` | Re-syncs kit files while preserving your local edits. |
| `dk update [target] --prune` | Updates and removes files no longer in the active profile. |
| `dk status [target]` | Shows installed commit, MCP state, `AGENTS.md` status, and drifted files. |
| `dk undo [target]` | Cleanly reverses `init`, restoring `AGENTS.md` and `.git/info/exclude` (`remove` / `undo-init` aliases). |
| `dk list` | Lists all available rules, agents, skills, hooks, profiles, and MCP servers. |
| `dk mcp` | Lists kit MCP servers (`figma`, `iconify`); `dk mcp on|off <name>` toggles them. |
| `dk worktree add <path> [git args]` | Runs `git worktree add`, then installs the same kit profile and MCP selection into the new worktree. |
| `dk crawl [crawler options]` | Runs the Behance & Dribbble Crawl4AI crawler (`main.py`), defaulting `--output-dir` to `./output`. |

Flags: `--profile {full,figma,brand,minimal}`, `--skills <names>`, `--agents <names>`, `--rules <names>`, `--no-skills`, `--no-agents`, `--no-rules`, `--no-hooks`, `--mcp <names|none>`, `--no-mcp`, `--no-agents-md`, `--no-git-exclude`, `--force`, `--overwrite-local`, `--prune`, `-n/--dry-run`.

---

## Profiles

| Profile | Skills | Agents | Rules |
| :--- | :---: | :---: | :---: |
| **`full`** *(default)* | All 10 | All 7 | All 3 |
| **`figma`** | 7 (`figma-design-workflow`, `design-system`, `ui-ux-pro-max`, `brand`, `design`, `lean`, `loop`) | 6 (`orchestrator`, `explore`, `oracle`, `design-analyzer`, `asset-generator`, `figma-builder`) | 3 (`design`, `pipeline`, `lean`) |
| **`brand`** | 9 (`brand`, `design`, `design-system`, `banner-design`, `slides`, `ui-styling`, `ui-ux-pro-max`, `lean`, `loop`) | 4 (`orchestrator`, `explore`, `oracle`, `executor`) | 2 (`design`, `lean`) |
| **`minimal`** | 3 (`lean`, `loop`, `design-system`) | 4 (`orchestrator`, `explore`, `oracle`, `executor`) | 2 (`design`, `lean`) |

---

## Kit Architecture (7 Agents)

| Agent | Role |
| :--- | :--- |
| `orchestrator` | Main-session planner (`mainAgent`) — plans, dispatches, and verifies without writing files. |
| `explore` | Read-only codebase and token discovery (fire 2–3 in parallel). |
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

All kit payload source files live under `kit/` (`kit/AGENTS.md` and `kit/.agents/`).

```bash
python3 -m unittest -v tests/test_dk.py
python3 kit/.agents/scripts/loop.py --self-test
python3 kit/.agents/hooks/stop_verifier.py --self-test
python3 kit/.agents/hooks/write_guard.py --self-test
```

---

## DesignKit Crawl4AI - Behance & Dribbble Design Crawler

A high-performance, asynchronous web scraping and extraction suite for **Dribbble** and **Behance** built on **[Crawl4AI](https://github.com/unclecode/crawl4ai)** and **Playwright**.

It uses your exported session cookies to bypass paywalls, rate-limits, and login prompts, extracting high-resolution media, structured metadata, engagement metrics, tags, and project descriptions for any design keyword (e.g. `neubrutalism`, `glassmorphism`, `minimalist-ui`).

### Features

- **Automated Cookie Sanitization**: Converts standard browser extension cookie exports (`dribbble.json`, `benhance.json`) into Playwright/Crawl4AI compliant format.
- **Two-Stage Crawling Pipeline**:
  1. **Search Phase**: Scrapes search result listings across multiple pages or infinite feeds with pagination.
  2. **Detail Phase**: Asynchronously visits project/shot detail pages to extract complete project stories, multi-image galleries, and full-resolution media.
- **High-Resolution Asset Extraction**:
  - **Behance**: Intelligent quality hierarchy (`source` > `fs_webp` > `1400_opt_1` > `max_1200`) and deduplication.
  - **Dribbble**: Unconstrained CDN original assets (stripping dynamic crop/resize parameters).
- **Embedded Metadata Extraction**: Extracts schema.org JSON-LD (`VisualArtwork`, `ImageObject`) and interaction statistics.
- **Built-in Concurrent Media Downloader**: Optionally downloads all full-resolution project images, GIFs, and videos directly to organized folders.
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
# Crawl both Dribbble and Behance for a keyword (default: neubrutalism)
dk crawl --keyword neubrutalism --platform all --pages 1 --limit 10

# Crawl Dribbble only
dk crawl --keyword neubrutalism --platform dribbble --pages 2 --limit 15

# Crawl Behance only
dk crawl --keyword neubrutalism --platform behance --pages 2 --limit 15

# Crawl and download all high-resolution images/GIFs/videos locally
dk crawl --keyword neubrutalism --platform all --pages 1 --limit 5 --download-images

# Search results only (without visiting detail pages)
dk crawl --keyword neubrutalism --platform all --pages 2 --limit 0
```

### Crawler CLI Options Reference

| Option | Short | Default | Description |
| :--- | :--- | :--- | :--- |
| `--keyword` | `-k` | `neubrutalism` | Target search keyword (e.g. `neubrutalism`, `dashboard-ui`, `typography`) |
| `--platform` | `-p` | `all` | Platform to scrape: `all`, `dribbble`, or `behance` |
| `--pages` | | `1` | Number of search result pages to fetch per platform |
| `--limit` | `-l` | `10` | Maximum detail pages to crawl per platform (`0` for search only) |
| `--concurrency` | `-c` | `3` | Number of concurrent detail page scrapers |
| `--download-images`| | `False` | Download all project/shot media assets locally |
| `--output-dir` | `-o` | `output` | Directory for JSON, CSV, and downloaded media |
| `--headless` / `--no-headless` | | `--headless` | Run browser in background or visible window |

### Output Data Structure

Outputs are written to the `output/` directory:

1. **Search Results**: `output/<platform>_<keyword>_search.{json,csv}`
2. **Detail Results**: `output/<platform>_<keyword>_details.{json,csv}`
3. **Master Summary**: `output/all_<keyword>_summary.json`
4. **Downloaded Media** (when `--download-images` is active): `output/media/<platform>/<project_id>_<title>/001_<filename>.<ext>`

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
