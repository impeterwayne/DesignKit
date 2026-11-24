"""
Orchestrator module for managing cross-platform crawling workflows.
"""

import asyncio
import csv
import json
import logging
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from crawler.behance import BehanceCrawler
from crawler.config import CrawlerConfig, MOBBIN_DEFAULT_DETAIL_LIMIT, PINTEREST_DEFAULT_DETAIL_LIMIT, normalize_platform
from crawler.downloader import download_detail_media, sanitize_filename
from crawler.dribbble import DribbbleCrawler
from crawler.google_fonts import GoogleFontsCrawler
from crawler.markdown_generator import export_markdown_files, generate_master_index_markdown
from crawler.mobbin import MobbinCrawler
from crawler.models import CrawlResult, DetailItem, PlatformCrawlResult, SearchItem
from crawler.pinterest import PinterestCrawler

logger = logging.getLogger("crawler.orchestrator")


class DesignCrawlerManager:
    """High-level manager to execute and coordinate crawls across design platforms."""

    def __init__(self, config: CrawlerConfig):
        self.config = config
        self.output_dir = Path(config.output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.dribbble = DribbbleCrawler(
            headless=config.headless,
            page_timeout_ms=config.page_timeout_ms,
        )
        self.behance = BehanceCrawler(
            headless=config.headless,
            page_timeout_ms=config.page_timeout_ms,
        )
        self.pinterest = PinterestCrawler(
            headless=config.headless,
            page_timeout_ms=config.page_timeout_ms,
        )
        self.google_fonts = GoogleFontsCrawler(
            headless=config.headless,
            page_timeout_ms=config.page_timeout_ms,
        )
        self.mobbin = MobbinCrawler(
            headless=config.headless,
            page_timeout_ms=config.page_timeout_ms,
        )

    def _export_to_json(self, data: Any, file_path: Path) -> None:
        """Helper to dump Pydantic objects or dicts into JSON file."""
        file_path.parent.mkdir(parents=True, exist_ok=True)
        with open(file_path, "w", encoding="utf-8") as f:
            if hasattr(data, "model_dump"):
                json.dump(data.model_dump(mode="json"), f, indent=2, ensure_ascii=False)
            elif isinstance(data, list):
                dumped = [
                    item.model_dump(mode="json") if hasattr(item, "model_dump") else item
                    for item in data
                ]
                json.dump(dumped, f, indent=2, ensure_ascii=False)
            else:
                json.dump(data, f, indent=2, ensure_ascii=False)
        logger.info(f"Saved JSON export: {file_path}")

    def _export_search_csv(self, items: List[SearchItem], file_path: Path) -> None:
        """Export search items list to CSV."""
        if not items:
            return
        file_path.parent.mkdir(parents=True, exist_ok=True)
        fieldnames = ["platform", "id", "title", "url", "author_name", "author_url", "views", "likes", "preview_image"]
        with open(file_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for it in items:
                writer.writerow({
                    "platform": it.platform,
                    "id": it.id,
                    "title": it.title,
                    "url": it.url,
                    "author_name": it.author.name if it.author else "",
                    "author_url": it.author.profile_url if it.author else "",
                    "views": it.stats.views if it.stats else "",
                    "likes": it.stats.likes if it.stats else "",
                    "preview_image": it.preview_image or "",
                })
        logger.info(f"Saved Search CSV export: {file_path}")

    def _export_detail_csv(self, items: List[DetailItem], file_path: Path) -> None:
        """Export detail items list to CSV."""
        if not items:
            return
        file_path.parent.mkdir(parents=True, exist_ok=True)
        fieldnames = ["platform", "id", "title", "url", "authors", "media_count", "tags", "views", "likes", "description"]
        with open(file_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for it in items:
                writer.writerow({
                    "platform": it.platform,
                    "id": it.id,
                    "title": it.title,
                    "url": it.url,
                    "authors": ", ".join(a.name for a in it.authors if a.name),
                    "media_count": len(it.media),
                    "tags": ", ".join(it.tags),
                    "views": it.stats.views if it.stats else "",
                    "likes": it.stats.likes if it.stats else "",
                    "description": (it.description or "").replace("\n", " ")[:300],
                })
        logger.info(f"Saved Detail CSV export: {file_path}")

    async def crawl_platform(self, platform_name: str) -> PlatformCrawlResult:
        """Execute full crawl workflow (search + details) for a single platform."""
        start_time = time.time()
        keyword = self.config.keyword
        errors: List[str] = []
        platform_name = normalize_platform(platform_name)

        crawler_map = {
            "dribbble": self.dribbble,
            "behance": self.behance,
            "pinterest": self.pinterest,
            "google_fonts": self.google_fonts,
            "mobbin": self.mobbin,
        }
        if platform_name not in crawler_map:
            raise ValueError(
                f"Unknown platform: '{platform_name}'. Must be 'dribbble', 'behance', 'pinterest', 'google_fonts', or 'mobbin'"
            )
        crawler_instance = crawler_map[platform_name]

        search_items: List[SearchItem] = []
        detail_items: List[DetailItem] = []

        detail_limit = self.config.get_detail_limit(platform_name)

        try:
            # 1. Search phase
            if platform_name == "pinterest" and detail_limit > PINTEREST_DEFAULT_DETAIL_LIMIT:
                search_items = await crawler_instance.search(
                    keyword=keyword,
                    max_pages=self.config.max_search_pages,
                    min_items=detail_limit,
                )
            elif platform_name == "mobbin" and detail_limit > MOBBIN_DEFAULT_DETAIL_LIMIT:
                search_items = await crawler_instance.search(
                    keyword=keyword,
                    max_pages=self.config.max_search_pages,
                    min_items=detail_limit,
                )
            else:
                search_items = await crawler_instance.search(
                    keyword=keyword,
                    max_pages=self.config.max_search_pages,
                )

            # 2. Detail phase
            if detail_limit > 0 and search_items:
                detail_items = await crawler_instance.crawl_details(
                    search_items=search_items,
                    limit=detail_limit,
                    concurrency=self.config.concurrency,
                )

            # 3. Optional media download
            if self.config.download_images and detail_items:
                await download_detail_media(
                    detail_items=detail_items,
                    base_output_dir=self.output_dir,
                    concurrency=self.config.concurrency,
                )

        except Exception as e:
            logger.error(f"Error during {platform_name} crawl: {e}", exc_info=True)
            errors.append(str(e))

        duration = time.time() - start_time

        result = PlatformCrawlResult(
            platform=platform_name,
            keyword=keyword,
            search_items_count=len(search_items),
            detail_items_count=len(detail_items),
            search_items=search_items,
            detail_items=detail_items,
            errors=errors,
            duration_seconds=round(duration, 2),
        )

        # Export platform results
        safe_keyword = sanitize_filename(keyword)
        prefix = f"{platform_name}_{safe_keyword}"
        self._export_to_json(search_items, self.output_dir / f"{prefix}_search.json")
        self._export_search_csv(search_items, self.output_dir / f"{prefix}_search.csv")

        if detail_items:
            self._export_to_json(detail_items, self.output_dir / f"{prefix}_details.json")
            self._export_detail_csv(detail_items, self.output_dir / f"{prefix}_details.csv")
            export_markdown_files(detail_items, self.output_dir, keyword=keyword)

        return result

    async def run(self) -> CrawlResult:
        """Run the configured crawling pipeline."""
        start_time = time.time()
        platform_choice = normalize_platform(self.config.platform)

        platforms_to_run = []
        if platform_choice == "all":
            platforms_to_run = ["dribbble", "behance", "pinterest", "google_fonts", "mobbin"]
        elif platform_choice == "both":
            platforms_to_run = ["dribbble", "behance"]
        elif platform_choice in ["dribbble", "behance", "pinterest", "google_fonts", "mobbin"]:
            platforms_to_run = [platform_choice]
        else:
            raise ValueError(
                f"Unknown platform: '{platform_choice}'. Must be 'all', 'dribbble', 'behance', 'pinterest', 'google_fonts', or 'mobbin'"
            )

        platform_results: Dict[str, PlatformCrawlResult] = {}
        all_detail_items: List[DetailItem] = []

        # Execute platform crawls
        for p in platforms_to_run:
            logger.info(f"=== Starting crawl for {p.upper()} ===")
            res = await self.crawl_platform(p)
            platform_results[p] = res
            all_detail_items.extend(res.detail_items)

        total_search = sum(r.search_items_count for r in platform_results.values())
        total_detail = sum(r.detail_items_count for r in platform_results.values())
        total_duration = round(time.time() - start_time, 2)

        # Generate master Markdown gallery index
        if all_detail_items:
            generate_master_index_markdown(all_detail_items, self.config.keyword, self.output_dir)

        aggregated = CrawlResult(
            keyword=self.config.keyword,
            total_search_items=total_search,
            total_detail_items=total_detail,
            platforms=platform_results,
            duration_seconds=total_duration,
        )

        # Save aggregated master report
        safe_keyword = sanitize_filename(self.config.keyword)
        agg_file = self.output_dir / f"all_{safe_keyword}_summary.json"
        self._export_to_json(aggregated, agg_file)

        return aggregated
