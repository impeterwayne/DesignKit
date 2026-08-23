# DesignKit Crawl4AI - Behance & Dribbble Design Crawler

A high-performance, asynchronous web scraping and extraction suite for **Dribbble** and **Behance** built on **[Crawl4AI](https://github.com/unclecode/crawl4ai)** and **Playwright**.

It uses your exported session cookies to bypass paywalls, rate-limits, and login prompts, extracting high-resolution media, structured metadata, engagement metrics, tags, and project descriptions for any design keyword (e.g. `neubrutalism`, `glassmorphism`, `minimalist-ui`).

---

## Features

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

---

## Directory Structure

```
DesignKit/
├── cookies/
│   ├── dribbble.json          # Dribbble session cookies
│   └── benhance.json          # Behance session cookies
├── crawler/
│   ├── __init__.py
│   ├── config.py              # Platform URLs, paths, and settings
│   ├── cookies.py             # Cookie loader & sanitizer
│   ├── models.py              # Pydantic data schemas
│   ├── downloader.py          # Async media asset downloader
│   ├── markdown_generator.py  # Markdown post & gallery index generator
│   ├── dribbble.py            # Dribbble search & shot parser
│   ├── behance.py             # Behance search & project parser
│   └── orchestrator.py        # Multi-platform pipeline orchestrator
├── output/
│   ├── markdown/              # Individual .md files for each post + INDEX.md
│   │   ├── INDEX.md           # Master gallery index with visual preview tables
│   │   ├── behance/           # Behance per-post Markdown documents
│   │   └── dribbble/          # Dribbble per-post Markdown documents
│   ├── media/                 # High-resolution downloaded images/GIFs/videos
│   └── *.json, *.csv          # Structured data exports
├── main.py                    # CLI entry point
├── requirements.txt
└── README.md
```

---

## Installation

Ensure you have Python 3.10+ installed.

```bash
pip install -r requirements.txt
playwright install chromium
```

---

## Quick Start (CLI)

### 1. Crawl both Dribbble and Behance for a keyword (default: `neubrutalism`)
```bash
python main.py --keyword neubrutalism --platform all --pages 1 --limit 10
```

### 2. Crawl Dribbble only
```bash
python main.py --keyword neubrutalism --platform dribbble --pages 2 --limit 15
```

### 3. Crawl Behance only
```bash
python main.py --keyword neubrutalism --platform behance --pages 2 --limit 15
```

### 4. Crawl and download all high-resolution images/GIFs/videos locally
```bash
python main.py --keyword neubrutalism --platform all --pages 1 --limit 5 --download-images
```

### 5. Search results only (without visiting detail pages)
```bash
python main.py --keyword neubrutalism --platform all --pages 2 --limit 0
```

---

## CLI Options Reference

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

---

## Output Data Structure

Outputs are written to the `output/` directory:

1. **Search Results**:
   - `output/<platform>_<keyword>_search.json`
   - `output/<platform>_<keyword>_search.csv`
2. **Detail Results**:
   - `output/<platform>_<keyword>_details.json`
   - `output/<platform>_<keyword>_details.csv`
3. **Master Summary**:
   - `output/all_<keyword>_summary.json`
4. **Downloaded Media** (when `--download-images` is active):
   - `output/media/<platform>/<project_id>_<title>/001_<filename>.<ext>`

### Sample JSON Output Schema

```json
{
  "platform": "behance",
  "id": "207940043",
  "title": "Moonshot 2023 Tech Conference - Event Branding",
  "url": "https://www.behance.net/gallery/207940043/Moonshot-2023-Tech-Conference-Event-Branding",
  "authors": [
    {
      "name": "Adaeze Chukwu",
      "username": "231375271",
      "profile_url": "https://www.behance.net/ChukwuAdaezeVictoria"
    }
  ],
  "media": [
    {
      "type": "gif",
      "url": "https://mir-s3-cdn-cf.behance.net/project_modules/source/9d34c1207940043.66e651d6c10b0.gif",
      "local_path": "D:/Quest/DesignKit/output/media/behance/207940043_Moonshot.../001_9d34c1207940043.66e651d6c10b0.gif"
    },
    {
      "type": "image",
      "url": "https://mir-s3-cdn-cf.behance.net/project_modules/fs_webp/76ab85207940043.66e651d6bd43f.jpg"
    }
  ],
  "tags": [
    "Event Branding",
    "graphic design",
    "brand identity",
    "neubrutalism",
    "tech conference"
  ],
  "stats": {
    "views": "6867",
    "likes": "381"
  }
}
```

---

## Python Programmatic Usage

You can also import and use the crawlers inside your own scripts:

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
