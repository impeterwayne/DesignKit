"""
Behance crawler module.
Handles search scraping and project detail extraction using Crawl4AI.
"""

import asyncio
import json
import logging
import re
from typing import Any, Dict, List, Optional
from urllib.parse import quote
from bs4 import BeautifulSoup
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

from crawler.config import (
    BEHANCE_BASE_URL,
    BEHANCE_SEARCH_URL,
    BEHANCE_COOKIES_PATH,
    DEFAULT_USER_AGENT,
)
from crawler.cookies import load_cookies
from crawler.models import AuthorInfo, DetailItem, InteractionStats, MediaAsset, SearchItem

logger = logging.getLogger("crawler.behance")


class BehanceCrawler:
    """Crawler specialized for Behance search and project detail pages."""

    def __init__(
        self,
        cookies_path: Optional[str] = None,
        headless: bool = True,
        user_agent: str = DEFAULT_USER_AGENT,
        page_timeout_ms: int = 35000,
    ):
        self.cookies_path = cookies_path or str(BEHANCE_COOKIES_PATH)
        self.headless = headless
        self.user_agent = user_agent
        self.page_timeout_ms = page_timeout_ms
        self.cookies = load_cookies(self.cookies_path)

    def _get_browser_config(self) -> BrowserConfig:
        """Create Crawl4AI browser configuration."""
        return BrowserConfig(
            headless=self.headless,
            cookies=self.cookies if self.cookies else None,
            user_agent=self.user_agent,
            viewport_width=1920,
            viewport_height=1080,
            enable_stealth=True,
            ignore_https_errors=True,
            verbose=False,
        )

    def _get_search_run_config(self) -> CrawlerRunConfig:
        """Create crawler run config for search results."""
        return CrawlerRunConfig(
            wait_for="body",
            page_timeout=self.page_timeout_ms,
            js_code="window.scrollTo(0, document.body.scrollHeight / 2);",
            delay_before_return_html=1.5,
            verbose=False,
        )

    def _get_detail_run_config(self) -> CrawlerRunConfig:
        """Create crawler run config for detail pages."""
        return CrawlerRunConfig(
            wait_for="body",
            page_timeout=self.page_timeout_ms,
            js_code="window.scrollTo(0, document.body.scrollHeight / 2);",
            delay_before_return_html=1.5,
            verbose=False,
        )

    def _deduplicate_behance_images(self, urls: List[str]) -> List[str]:
        """
        Deduplicate Behance project module images, selecting highest resolution.
        Priority: source > fs_webp > fs > 1400_opt_1 > 1400 > max_1200 > disp
        """
        quality_priority = {
            "source": 10,
            "fs_webp": 9,
            "fs": 8,
            "1400_opt_1": 7,
            "1400": 6,
            "max_1200": 5,
            "disp": 4,
        }
        unique_map: Dict[str, tuple] = {}

        for url in urls:
            m = re.search(r"/project_modules/([^/]+)/([^?#]+)", url)
            if m:
                quality, filename = m.groups()
                p = quality_priority.get(quality, 1)
                if filename not in unique_map or p > unique_map[filename][0]:
                    unique_map[filename] = (p, url)
            else:
                if url not in unique_map:
                    unique_map[url] = (0, url)

        return [item[1] for item in unique_map.values()]

    def parse_search_html(self, html: str, page_num: int = 1) -> List[SearchItem]:
        """Parse Behance search HTML into structured SearchItem models."""
        soup = BeautifulSoup(html, "html.parser")
        items: List[SearchItem] = []

        # Find project cover containers
        cards = soup.find_all("div", class_=lambda c: c and ("ProjectCover-root" in str(c) or "ProjectCoverNeue-root" in str(c)))
        if not cards:
            cards = soup.find_all("div", class_=lambda c: c and "qa-search-project-item" in str(c))

        rank_offset = (page_num - 1) * 50

        for idx, card in enumerate(cards):
            # Project link
            link_tag = card.find("a", href=lambda h: h and "/gallery/" in str(h))
            if not link_tag:
                continue

            raw_href = link_tag.get("href", "")
            if not raw_href:
                continue

            clean_url = raw_href.split("?")[0]
            if not clean_url.startswith("http"):
                project_url = f"{BEHANCE_BASE_URL}{clean_url}"
            else:
                project_url = clean_url

            # Project ID
            project_id = ""
            id_match = re.search(r"/gallery/(\d+)", project_url)
            if id_match:
                project_id = id_match.group(1)

            # Title
            title = ""
            if link_tag.get_text(strip=True):
                title = link_tag.get_text(strip=True)

            if not title:
                aria_elem = card.find(attrs={"aria-label": True})
                if aria_elem:
                    aria_text = aria_elem.get("aria-label", "")
                    # Clean up 'Add to Moodboard - <Title> Save' pattern
                    title = re.sub(r"^Add to (?:Moodboard|Collection) - ", "", aria_text)
                    title = re.sub(r"\s+Save$", "", title).strip()

            if not title:
                title = f"Behance Project {project_id}"

            # Cover Image
            cover_image = None
            img_tag = card.find("img")
            if img_tag:
                cover_image = img_tag.get("src") or img_tag.get("data-src")

            if not cover_image:
                source_tag = card.find("source")
                if source_tag and source_tag.get("srcset"):
                    cover_image = source_tag.get("srcset").split(" ")[0]

            # Owner / Author
            author_name = ""
            author_url = None
            username = None

            for a in card.find_all("a", href=True):
                h = a.get("href", "")
                text = a.get_text(strip=True)
                if not text or not h:
                    continue
                # Skip gallery, search, promotions
                if any(skip in h.lower() for skip in ["/gallery/", "/search/", "/hire/", "/solutions/", "/assets/", "adobe.com"]):
                    continue
                if any(skip in text.lower() for skip in ["learn more", "save", "follow", "view", "edit", "share", "add to"]):
                    continue

                author_name = text
                clean_href = h.split("?")[0]
                author_url = clean_href if clean_href.startswith("http") else f"{BEHANCE_BASE_URL}{clean_href}"
                username = author_url.rstrip("/").split("/")[-1]
                break

            author = AuthorInfo(
                name=author_name,
                username=username,
                profile_url=author_url,
            )

            # Stats (appreciations/views if present on card)
            stats_texts = [
                span.get_text(strip=True)
                for span in card.find_all("span", class_=lambda c: c and "stat" in str(c).lower())
            ]
            stats = None
            if stats_texts:
                stats = InteractionStats(
                    likes=stats_texts[0] if len(stats_texts) > 0 else None,
                    views=stats_texts[1] if len(stats_texts) > 1 else None,
                )

            item = SearchItem(
                platform="behance",
                id=str(project_id),
                title=title,
                url=project_url,
                preview_image=cover_image,
                author=author if author.name else None,
                stats=stats,
                rank=rank_offset + idx + 1,
            )
            items.append(item)

        # Deduplicate
        unique_items = []
        seen_ids = set()
        for it in items:
            if it.id and it.id not in seen_ids:
                seen_ids.add(it.id)
                unique_items.append(it)
            elif not it.id and it.url not in seen_ids:
                seen_ids.add(it.url)
                unique_items.append(it)

        return unique_items

    def parse_detail_html(self, html: str, search_item: SearchItem) -> DetailItem:
        """Parse Behance project detail page HTML into a DetailItem model."""
        soup = BeautifulSoup(html, "html.parser")

        # Extract VisualArtwork JSON-LD
        json_ld_data: Dict[str, Any] = {}
        for s in soup.find_all("script", type="application/ld+json"):
            if s.string:
                try:
                    data = json.loads(s.string)
                    if isinstance(data, dict) and data.get("@type") == "VisualArtwork":
                        json_ld_data = data
                        break
                    elif isinstance(data, list):
                        for entry in data:
                            if isinstance(entry, dict) and entry.get("@type") == "VisualArtwork":
                                json_ld_data = entry
                                break
                except Exception:
                    pass

        # Extract embedded project state
        project_state: Dict[str, Any] = {}
        for s in soup.find_all("script"):
            txt = s.string or ""
            if '"project"' in txt and '"gates"' in txt:
                try:
                    p_blob = json.loads(txt)
                    project_state = p_blob.get("project", {}).get("project", {})
                    if project_state:
                        break
                except Exception:
                    pass

        # Title
        title = project_state.get("name") or json_ld_data.get("name") or search_item.title
        h1 = soup.find("h1")
        if h1 and h1.get_text(strip=True):
            title = h1.get_text(strip=True)

        # Description / Text Modules
        description = project_state.get("description") or None
        if not description:
            text_blocks: List[str] = []
            for div in soup.find_all(
                "div",
                class_=lambda c: c and ("text-module" in str(c).lower() or "project-description" in str(c).lower()),
            ):
                txt = div.get_text(separator="\n", strip=True)
                if txt and txt not in text_blocks:
                    text_blocks.append(txt)
            if text_blocks:
                description = "\n\n".join(text_blocks)

        # Authors / Creators
        authors: List[AuthorInfo] = []
        if project_state.get("owners"):
            for owner in project_state.get("owners", []):
                if isinstance(owner, dict):
                    loc_parts = [owner.get("city"), owner.get("country")]
                    loc_str = ", ".join(p for p in loc_parts if p) or None
                    avatars = owner.get("images", {})
                    avatar_url = avatars.get("138") or avatars.get("115") or avatars.get("50") if isinstance(avatars, dict) else None
                    first_name = owner.get("first_name", "")
                    last_name = owner.get("last_name", "")
                    full_name = f"{first_name} {last_name}".strip() or owner.get("username", "")

                    authors.append(
                        AuthorInfo(
                            name=full_name,
                            username=owner.get("username"),
                            profile_url=owner.get("url"),
                            avatar_url=avatar_url,
                            location=loc_str,
                            bio=owner.get("company"),
                        )
                    )

        if not authors and "creator" in json_ld_data:
            creators = json_ld_data["creator"]
            if isinstance(creators, dict):
                creators = [creators]
            for c in creators:
                if isinstance(c, dict):
                    authors.append(
                        AuthorInfo(
                            name=c.get("name", ""),
                            profile_url=c.get("url"),
                            username=str(c.get("identifier")) if c.get("identifier") else None,
                        )
                    )

        if not authors and search_item.author and search_item.author.name:
            authors.append(search_item.author)

        # Interaction stats
        stats = None
        likes_count = None
        views_count = None
        comments_count = None

        if project_state.get("stats"):
            p_stats = project_state.get("stats", {})
            if isinstance(p_stats, dict):
                apprec = p_stats.get("appreciations", {})
                views = p_stats.get("views", {})
                comm = p_stats.get("comments", {})
                likes_count = str(apprec.get("all", "")) if isinstance(apprec, dict) else str(apprec)
                views_count = str(views.get("all", "")) if isinstance(views, dict) else str(views)
                comments_count = str(comm.get("all", "")) if isinstance(comm, dict) else str(comm)

        if not likes_count and not views_count and "interactionStatistic" in json_ld_data:
            for stat in json_ld_data["interactionStatistic"]:
                if isinstance(stat, dict):
                    itype = stat.get("interactionType", "")
                    count = stat.get("userInteractionCount")
                    if "LikeAction" in itype:
                        likes_count = str(count)
                    elif "WatchAction" in itype:
                        views_count = str(count)

        if likes_count or views_count or comments_count:
            stats = InteractionStats(
                likes=likes_count,
                views=views_count,
                comments=comments_count,
            )
        else:
            stats = search_item.stats

        # Tools used
        tools: List[str] = []
        if project_state.get("tools"):
            for t in project_state.get("tools", []):
                if isinstance(t, dict) and t.get("title"):
                    tools.append(t.get("title"))
                elif isinstance(t, str):
                    tools.append(t)

        # Colors palette
        colors = project_state.get("colors") if project_state.get("colors") else None

        # Tags
        tags: List[str] = []
        if project_state.get("tags"):
            for t in project_state.get("tags", []):
                if isinstance(t, dict) and t.get("title"):
                    tags.append(t.get("title").strip())
                elif isinstance(t, str):
                    tags.append(t.strip())

        if not tags:
            for a in soup.find_all("a", href=lambda h: h and ("/search/projects/" in str(h) or "/search/tools/" in str(h))):
                t = a.get_text(strip=True)
                if t and t not in tags and len(t) < 40 and not any(skip in t.lower() for skip in ["explore", "search", "creative fields", "tools"]):
                    tags.append(t)

        # Media assets
        raw_images: List[str] = []
        for img in soup.find_all("img"):
            src = img.get("src") or img.get("data-src")
            if src and "mir-s3-cdn-cf.behance.net/project_modules" in src:
                raw_images.append(src)

        deduped_images = self._deduplicate_behance_images(raw_images)

        media: List[MediaAsset] = []
        for img_url in deduped_images:
            asset_type = "gif" if img_url.endswith(".gif") else "image"
            media.append(MediaAsset(type=asset_type, url=img_url))

        # Videos
        for vid in soup.find_all("video"):
            v_src = vid.get("src")
            if not v_src:
                src_tag = vid.find("source")
                if src_tag:
                    v_src = src_tag.get("src")
            if v_src:
                media.append(MediaAsset(type="video", url=v_src))

        # Fallback to cover image
        if not media and search_item.preview_image:
            media.append(MediaAsset(type="image", url=search_item.preview_image))

        published_date = str(project_state.get("publishedOn", "")) if project_state.get("publishedOn") else None

        return DetailItem(
            platform="behance",
            id=search_item.id or str(json_ld_data.get("identifier", "")),
            title=title,
            url=search_item.url,
            description=description,
            authors=authors,
            media=media,
            tags=tags,
            tools=tools,
            colors=colors,
            stats=stats,
            published_date=published_date,
            json_ld=json_ld_data if json_ld_data else None,
            raw_metadata={"project_id": project_state.get("id"), "slug": project_state.get("slug")} if project_state else {},
        )

    @staticmethod
    def build_search_url(keyword: str) -> str:
        """Build a Behance search URL with normalized whitespace and percent-encoding."""
        normalized = re.sub(r"\s+", " ", keyword.strip())
        encoded_keyword = quote(normalized, safe="")
        return f"{BEHANCE_SEARCH_URL}/{encoded_keyword}"

    async def search(self, keyword: str, max_pages: int = 1) -> List[SearchItem]:
        """Search Behance for a keyword using dynamic infinite scrolling."""
        browser_cfg = self._get_browser_config()
        scroll_steps = max(6, max_pages * 4)
        scroll_js = f"""
        async function scrollDown() {{
            for (let i = 0; i < {scroll_steps}; i++) {{
                window.scrollTo(0, document.body.scrollHeight);
                await new Promise(r => setTimeout(r, 1000));
            }}
        }}
        await scrollDown();
        """

        run_cfg = CrawlerRunConfig(
            wait_for="body",
            js_code=scroll_js,
            delay_before_return_html=2.0,
            page_timeout=self.page_timeout_ms,
            verbose=False,
        )

        logger.info(f"[Behance] Searching for '{keyword}' with {scroll_steps} infinite scroll steps...")

        url = self.build_search_url(keyword)
        async with AsyncWebCrawler(config=browser_cfg) as crawler:
            result = await crawler.arun(url, config=run_cfg)

            if not result.success:
                logger.warning(f"[Behance] Failed to load search page: {result.error_message}")
                return []

            items = self.parse_search_html(result.html, page_num=1)

        logger.info(f"[Behance] Total search items collected: {len(items)}")
        return items

    async def crawl_details(
        self,
        search_items: List[SearchItem],
        limit: int = 10,
        concurrency: int = 3,
    ) -> List[DetailItem]:
        """Crawl detail pages for search items in parallel with concurrency limit."""
        target_items = search_items[:limit] if limit > 0 else search_items
        if not target_items:
            return []

        logger.info(f"[Behance] Crawling {len(target_items)} detail pages (concurrency: {concurrency})...")

        browser_cfg = self._get_browser_config()
        run_cfg = self._get_detail_run_config()
        semaphore = asyncio.Semaphore(concurrency)
        detail_results: List[DetailItem] = []

        async with AsyncWebCrawler(config=browser_cfg) as crawler:
            async def _crawl_single(item: SearchItem, max_retries: int = 3) -> Optional[DetailItem]:
                async with semaphore:
                    for attempt in range(1, max_retries + 1):
                        try:
                            logger.info(f"[Behance] Fetching project detail: {item.title[:35]} ({item.url})")
                            res = await crawler.arun(item.url, config=run_cfg)
                            if res.success and res.html:
                                return self.parse_detail_html(res.html, item)

                            if res.error_message and "429" in res.error_message and attempt < max_retries:
                                wait_time = 3.0 * attempt
                                logger.warning(f"[Behance] Rate limited (429) on {item.url}. Backing off for {wait_time}s (attempt {attempt}/{max_retries})...")
                                await asyncio.sleep(wait_time)
                                continue
                            else:
                                logger.warning(f"[Behance] Failed detail crawl for {item.url}: {res.error_message}")
                                break
                        except Exception as e:
                            logger.error(f"[Behance] Error crawling detail {item.url}: {e}")
                            if attempt < max_retries:
                                await asyncio.sleep(2.0 * attempt)
                                continue
                            break

                    return DetailItem(
                        platform="behance",
                        id=item.id,
                        title=item.title,
                        url=item.url,
                        authors=[item.author] if item.author else [],
                        media=[MediaAsset(type="image", url=item.preview_image)] if item.preview_image else [],
                        stats=item.stats,
                    )

            tasks = [_crawl_single(item) for item in target_items]
            results = await asyncio.gather(*tasks, return_exceptions=False)
            detail_results = [r for r in results if r is not None]

        logger.info(f"[Behance] Successfully crawled {len(detail_results)} detail items")
        return detail_results
