"""
Dribbble crawler module.
Handles search scraping and shot detail extraction using Crawl4AI.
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
    DRIBBLE_BASE_URL,
    DRIBBLE_SEARCH_URL,
    DRIBBLE_COOKIES_PATH,
    DEFAULT_USER_AGENT,
)
from crawler.cookies import load_cookies
from crawler.models import AuthorInfo, DetailItem, InteractionStats, MediaAsset, SearchItem

logger = logging.getLogger("crawler.dribbble")


class DribbbleCrawler:
    """Crawler specialized for Dribbble search and shot detail pages."""

    def __init__(
        self,
        cookies_path: Optional[str] = None,
        headless: bool = True,
        user_agent: str = DEFAULT_USER_AGENT,
        page_timeout_ms: int = 35000,
    ):
        self.cookies_path = cookies_path or str(DRIBBLE_COOKIES_PATH)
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
            js_code="window.scrollTo(0, 400);",
            delay_before_return_html=1.5,
            verbose=False,
        )

    def _normalize_dribbble_image(self, url: Optional[str]) -> Optional[str]:
        """Normalize Dribbble image URL to highest quality version."""
        if not url:
            return None
        # Remove resize query parameters to get the unconstrained original file
        if "cdn.dribbble.com/userupload" in url or "cdn.dribbble.com/users" in url:
            return url.split("?")[0]
        return url

    def parse_search_html(self, html: str, page_num: int = 1) -> List[SearchItem]:
        """Parse Dribbble search HTML into structured SearchItem models."""
        soup = BeautifulSoup(html, "html.parser")
        items: List[SearchItem] = []

        # Dribbble shots are typically in li.shot-thumbnail or div[data-thumbnail-id]
        shot_elements = soup.find_all("li", class_=lambda c: c and "shot-thumbnail" in str(c))
        if not shot_elements:
            shot_elements = soup.find_all(attrs={"data-thumbnail-id": True})

        rank_offset = (page_num - 1) * 50

        for idx, elem in enumerate(shot_elements):
            shot_id = (
                elem.get("data-thumbnail-id")
                or elem.get("id", "").replace("screenshot-", "")
                or ""
            )

            # Link & URL
            link_tag = elem.find("a", href=lambda h: h and "/shots/" in str(h))
            if not link_tag:
                continue

            raw_href = link_tag.get("href", "")
            if not raw_href:
                continue

            # Clean URL
            clean_href = raw_href.split("?")[0]
            if not clean_href.startswith("http"):
                shot_url = f"{DRIBBLE_BASE_URL}{clean_href}"
            else:
                shot_url = clean_href

            # Extract shot ID from URL if not already present
            if not shot_id:
                id_match = re.search(r"/shots/(\d+)", shot_url)
                if id_match:
                    shot_id = id_match.group(1)

            # Title
            title = ""
            if link_tag.get_text(strip=True):
                raw_title = link_tag.get_text(strip=True)
                title = re.sub(r"^View\s+", "", raw_title).strip()

            if not title:
                title_tag = elem.find("span", class_=lambda c: c and "shot-title" in str(c))
                if title_tag:
                    title = title_tag.get_text(strip=True)

            img_tag = elem.find("img")
            if not title and img_tag and img_tag.get("alt"):
                title = img_tag.get("alt", "").strip()

            if not title:
                title = f"Dribbble Shot {shot_id}"

            # Preview Image
            preview_image = None
            if img_tag:
                preview_image = (
                    img_tag.get("src")
                    or img_tag.get("data-src")
                    or img_tag.get("data-srcset", "").split(" ")[0]
                )
            preview_image = self._normalize_dribbble_image(preview_image)

            # Author info
            author_name = ""
            author_url = None
            author_avatar = None
            username = None

            user_a = elem.find(
                "a",
                href=lambda h: h
                and not h.startswith("/shots")
                and not h.startswith("/messages")
                and not h.startswith("/pro")
                and not h.startswith("/hire")
                and not h.startswith("/search")
                and not h.startswith("/stories")
                and len(h) > 1
            )
            if user_a:
                author_name = user_a.get_text(strip=True)
                u_href = user_a.get("href", "")
                if u_href:
                    username = u_href.strip("/").split("?")[0]
                    author_url = u_href if u_href.startswith("http") else f"{DRIBBLE_BASE_URL}{u_href}"

            if not author_name:
                user_tag = elem.find("span", class_=lambda c: c and "display-name" in str(c))
                if user_tag:
                    author_name = user_tag.get_text(strip=True)

            avatar_tag = elem.find("img", src=lambda s: s and ("/avatars/" in s or "/users/" in s))
            if avatar_tag:
                author_avatar = avatar_tag.get("src") or avatar_tag.get("data-src")

            author = AuthorInfo(
                name=author_name,
                username=username,
                profile_url=author_url,
                avatar_url=author_avatar,
            )

            # Interaction stats
            views_tag = elem.find("span", class_=lambda c: c and "views" in str(c).lower())
            likes_tag = elem.find("span", class_=lambda c: c and "likes" in str(c).lower())

            views = views_tag.get_text(strip=True) if views_tag else None
            likes = likes_tag.get_text(strip=True) if likes_tag else None

            stats = InteractionStats(views=views, likes=likes)

            item = SearchItem(
                platform="dribbble",
                id=str(shot_id),
                title=title,
                url=shot_url,
                preview_image=preview_image,
                author=author,
                stats=stats,
                rank=rank_offset + idx + 1,
            )
            items.append(item)

        # Deduplicate items by ID
        unique_items = []
        seen_ids = set()
        for item in items:
            if item.id and item.id not in seen_ids:
                seen_ids.add(item.id)
                unique_items.append(item)
            elif not item.id and item.url not in seen_ids:
                seen_ids.add(item.url)
                unique_items.append(item)

        return unique_items

    def parse_detail_html(self, html: str, search_item: SearchItem) -> DetailItem:
        """Parse Dribbble shot detail page HTML into a DetailItem model."""
        soup = BeautifulSoup(html, "html.parser")

        # JSON-LD Metadata
        json_ld_data: Dict[str, Any] = {}
        for s in soup.find_all("script", type="application/ld+json"):
            if s.string:
                try:
                    data = json.loads(s.string)
                    if isinstance(data, list) and data:
                        json_ld_data = data[0]
                    elif isinstance(data, dict):
                        json_ld_data = data
                    break
                except Exception:
                    pass

        # Extract meta tags for deep metadata
        meta_data: Dict[str, str] = {}
        for m in soup.find_all("meta"):
            name = m.get("property") or m.get("name")
            content = m.get("content")
            if name and content:
                meta_data[name] = content

        # Title
        title = search_item.title
        h1 = soup.find("h1")
        if h1 and h1.get_text(strip=True):
            title = h1.get_text(strip=True)
        elif meta_data.get("og:title"):
            title = meta_data.get("og:title")

        # Description
        description = None
        desc_elem = soup.find(
            "div",
            class_=lambda c: c and ("shot-description" in str(c) or "shot-desc" in str(c) or "description" in str(c)),
        )
        if desc_elem:
            description = desc_elem.get_text(separator="\n", strip=True)
        else:
            paragraphs = []
            for p in soup.find_all("p"):
                t = p.get_text(strip=True)
                if len(t) > 25 and not any(skip in t.lower() for skip in ["cookie", "welcome20", "privacy", "terms", "code to"]):
                    paragraphs.append(t)
            if paragraphs:
                description = "\n\n".join(paragraphs[:3])

        if not description and meta_data.get("description"):
            description = meta_data.get("description")

        # Media assets
        media: List[MediaAsset] = []
        seen_urls = set()

        # High-res images from userupload
        for img in soup.find_all("img"):
            src = img.get("src") or img.get("data-src")
            if not src:
                continue

            if "cdn.dribbble.com/userupload" in src and "avatar" not in src:
                high_res_url = self._normalize_dribbble_image(src)
                if high_res_url and high_res_url not in seen_urls:
                    seen_urls.add(high_res_url)
                    media.append(
                        MediaAsset(
                            type="image",
                            url=high_res_url,
                            alt_text=img.get("alt"),
                            dimensions=f"{meta_data.get('og:image:width', '')}x{meta_data.get('og:image:height', '')}".strip("x") or None,
                        )
                    )

        # If JSON-LD contentUrl image is present
        if "contentUrl" in json_ld_data:
            c_url = self._normalize_dribbble_image(json_ld_data["contentUrl"])
            if c_url and c_url not in seen_urls:
                seen_urls.add(c_url)
                media.append(MediaAsset(type="image", url=c_url))

        # Videos
        for vid in soup.find_all("video"):
            v_src = vid.get("src")
            if not v_src:
                src_tag = vid.find("source")
                if src_tag:
                    v_src = src_tag.get("src")
            if v_src and v_src not in seen_urls:
                seen_urls.add(v_src)
                media.append(MediaAsset(type="video", url=v_src))

        # Fallback to preview image if no media found
        if not media and search_item.preview_image:
            media.append(MediaAsset(type="image", url=search_item.preview_image))

        # Authors
        authors: List[AuthorInfo] = []
        if search_item.author and search_item.author.name:
            authors.append(search_item.author)

        if "creator" in json_ld_data and isinstance(json_ld_data["creator"], dict):
            creator = json_ld_data["creator"]
            c_name = creator.get("name", "").strip()
            if c_name and not any(a.name.lower() == c_name.lower() for a in authors):
                authors.append(
                    AuthorInfo(
                        name=c_name,
                        profile_url=creator.get("url"),
                    )
                )

        # Team / Agency info
        team = None
        team_handle = meta_data.get("twitter:data2") if meta_data.get("twitter:label2") == "Team" else None
        if team_handle:
            team_name = team_handle.lstrip("@")
            team = AuthorInfo(
                name=team_name,
                username=team_name,
                profile_url=f"{DRIBBLE_BASE_URL}/{team_name}",
            )

        # Tags
        tags: List[str] = []
        for a in soup.find_all("a", href=lambda h: h and ("/tags/" in str(h) or "/search/" in str(h))):
            t = a.get_text(strip=True)
            if t and len(t) < 40 and not any(skip in t.lower() for skip in ["explore", "search", "popular", "sign up", "sign in"]):
                if t not in tags:
                    tags.append(t)

        published_date = meta_data.get("article:published_time")

        return DetailItem(
            platform="dribbble",
            id=search_item.id,
            title=title,
            url=search_item.url,
            description=description,
            authors=authors,
            team=team,
            media=media,
            tags=tags,
            stats=search_item.stats,
            published_date=published_date,
            json_ld=json_ld_data if json_ld_data else None,
            raw_metadata={"og_image": meta_data.get("og:image")},
        )

    @staticmethod
    def build_search_url(keyword: str, page: int = 1) -> str:
        """Build a Dribbble search URL with normalized slug and safe encoding."""
        slug = re.sub(r"\s*-\s*|\s+", "-", keyword.strip())
        encoded_keyword = quote(slug, safe="")
        url = f"{DRIBBLE_SEARCH_URL}/{encoded_keyword}"
        if page > 1:
            url = f"{url}?page={page}"
        return url

    async def search(self, keyword: str, max_pages: int = 1) -> List[SearchItem]:
        """Search Dribbble for a keyword across multiple pages."""
        all_items: List[SearchItem] = []
        browser_cfg = self._get_browser_config()
        run_cfg = self._get_search_run_config()

        logger.info(f"[Dribbble] Searching for '{keyword}' ({max_pages} page(s))...")

        async with AsyncWebCrawler(config=browser_cfg) as crawler:
            for page in range(1, max_pages + 1):
                url = self.build_search_url(keyword, page=page)

                logger.info(f"[Dribbble] Fetching search page {page}: {url}")
                result = await crawler.arun(url, config=run_cfg)

                if not result.success:
                    logger.warning(f"[Dribbble] Failed to load search page {page}: {result.error_message}")
                    continue

                items = self.parse_search_html(result.html, page_num=page)
                logger.info(f"[Dribbble] Found {len(items)} items on page {page}")
                all_items.extend(items)

        # Deduplicate overall
        unique_results = []
        seen = set()
        for it in all_items:
            if it.id not in seen:
                seen.add(it.id)
                unique_results.append(it)

        logger.info(f"[Dribbble] Total search items collected: {len(unique_results)}")
        return unique_results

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

        logger.info(f"[Dribbble] Crawling {len(target_items)} detail pages (concurrency: {concurrency})...")

        browser_cfg = self._get_browser_config()
        run_cfg = self._get_detail_run_config()
        semaphore = asyncio.Semaphore(concurrency)
        detail_results: List[DetailItem] = []

        async with AsyncWebCrawler(config=browser_cfg) as crawler:
            async def _crawl_single(item: SearchItem, max_retries: int = 3) -> Optional[DetailItem]:
                async with semaphore:
                    for attempt in range(1, max_retries + 1):
                        try:
                            logger.info(f"[Dribbble] Fetching shot detail: {item.title[:35]} ({item.url})")
                            res = await crawler.arun(item.url, config=run_cfg)
                            if res.success and res.html:
                                return self.parse_detail_html(res.html, item)

                            if res.error_message and ("429" in res.error_message or "rate" in res.error_message.lower()) and attempt < max_retries:
                                wait_time = 3.0 * attempt
                                logger.warning(f"[Dribbble] Rate limited on {item.url}. Backing off for {wait_time}s (attempt {attempt}/{max_retries})...")
                                await asyncio.sleep(wait_time)
                                continue
                            else:
                                logger.warning(f"[Dribbble] Failed detail crawl for {item.url}: {res.error_message}")
                                break
                        except Exception as e:
                            logger.error(f"[Dribbble] Error crawling detail {item.url}: {e}")
                            if attempt < max_retries:
                                await asyncio.sleep(2.0 * attempt)
                                continue
                            break

                    return DetailItem(
                        platform="dribbble",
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

        logger.info(f"[Dribbble] Successfully crawled {len(detail_results)} detail items")
        return detail_results
