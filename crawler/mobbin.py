"""
Mobbin crawler module.
Handles UI/UX inspiration search and screen extraction using Crawl4AI,
with high-resolution image upscaling inspired by mobbin-unlocked.
"""

import asyncio
import logging
from pathlib import Path
import re
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, quote, urlparse
from bs4 import BeautifulSoup
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

from crawler.config import (
    DEFAULT_USER_AGENT,
    MOBBIN_BASE_URL,
    MOBBIN_COOKIES_PATH,
    MOBBIN_DEFAULT_DETAIL_LIMIT,
    MOBBIN_SEARCH_URL,
)
from crawler.cookies import load_cookies
from crawler.models import AuthorInfo, DetailItem, MediaAsset, SearchItem

logger = logging.getLogger("crawler.mobbin")

BYTESCALE_BASE = "https://bytescale.mobbin.com/FW25bBB/image/mobbin.com/prod"


def normalize_mobbin_image_url(url: Optional[str]) -> Optional[str]:
    """
    Normalize Mobbin CDN images to the highest quality unblurred version.
    Applies the transformation parameters from mobbin-unlocked:
    f=webp, w=1920, q=85, fit=shrink-cover.
    """
    if not url:
        return None

    if "bytescale.mobbin.com" in url:
        clean_url = url.split("?")[0]
        if "app_screens" in clean_url:
            return f"{clean_url}?f=webp&w=1920&q=85&fit=shrink-cover"
        elif "app_logos" in clean_url:
            return f"{clean_url}?f=png&w=400&q=85&fit=shrink-cover"
        elif "prod/file.webp" in url:
            return url
        return f"{clean_url}?f=webp&w=1920&q=85&fit=shrink-cover"

    return url


class MobbinCrawler:
    """Crawler specialized for Mobbin UI/UX screens, flows, and app libraries."""

    def __init__(
        self,
        cookies_path: Optional[str] = None,
        headless: bool = True,
        user_agent: str = DEFAULT_USER_AGENT,
        page_timeout_ms: int = 35000,
    ):
        self.cookies_path = cookies_path or str(MOBBIN_COOKIES_PATH)
        self.headless = headless
        self.user_agent = user_agent
        self.page_timeout_ms = page_timeout_ms
        self.cookies = load_cookies(self.cookies_path)
        self._cached_details: Dict[str, DetailItem] = {}
        self._is_app_crawl: bool = False

    def _get_browser_config(self) -> BrowserConfig:
        """Create Crawl4AI browser configuration with loaded authentication cookies."""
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

    def _get_search_run_config(self, scrolls: int = 6) -> CrawlerRunConfig:
        """Create crawler run config for search results with multi-step scrolling."""
        scroll_js = (
            f"(async () => {{\n"
            f"    for (let i = 0; i < {scrolls}; i++) {{\n"
            f"        window.scrollBy(0, 1600);\n"
            f"        await new Promise(r => setTimeout(r, 600));\n"
            f"    }}\n"
            f"}})();"
        )
        return CrawlerRunConfig(
            wait_for="body",
            page_timeout=self.page_timeout_ms,
            js_code=scroll_js,
            delay_before_return_html=3.0,
            verbose=False,
        )

    def _get_detail_run_config(self) -> CrawlerRunConfig:
        """Create crawler run config for screen detail extraction."""
        return CrawlerRunConfig(
            wait_for="body",
            page_timeout=self.page_timeout_ms,
            delay_before_return_html=2.0,
            verbose=False,
        )

    def parse_screen_html(self, screen_id: str, url: str, html: str) -> DetailItem:
        """
        Parse Mobbin screen detail page into a structured DetailItem.
        Extracts high-resolution asset URL, app metadata, categories, and flows.
        """
        soup = BeautifulSoup(html, "html.parser")
        title_elem = soup.title.string if soup.title else ""
        raw_title = title_elem.replace(" | Mobbin", "").strip() if title_elem else f"Mobbin Screen {screen_id[:8]}"

        # 1. Parse OpenGraph meta tag for rich screen information
        og_img = soup.find("meta", property="og:image") or soup.find("meta", attrs={"name": "og:image"})
        og_content = og_img.get("content", "") if og_img else ""

        app_name = ""
        app_platform = ""
        app_category = ""
        app_logo_url = ""
        screen_url = ""

        if og_content and "api/og/screen" in og_content:
            parsed_og = urlparse(og_content)
            params = parse_qs(parsed_og.query)
            app_name = params.get("appName", [""])[0]
            app_platform = params.get("appPlatform", [""])[0]
            app_category = params.get("appCategories", [""])[0]
            app_logo_url = params.get("appLogoUrl", [""])[0]
            screen_url = params.get("screenUrl", [""])[0]

        # 2. Derive high-res media URL
        high_res_url = normalize_mobbin_image_url(screen_url) if screen_url else None

        # Fallback 1: Extract app_screens UUID from HTML
        if not high_res_url:
            uuids = re.findall(r'app_screens[/%2F]+([0-9a-fA-F-]+)\.png', html)
            if uuids:
                raw_cdn = f"{BYTESCALE_BASE}/content/app_screens/{uuids[0]}.png"
                high_res_url = normalize_mobbin_image_url(raw_cdn)

        # Fallback 2: Any bytescale image tag
        if not high_res_url:
            for img in soup.find_all("img", src=True):
                src = img["src"]
                if "bytescale.mobbin.com" in src:
                    high_res_url = normalize_mobbin_image_url(src)
                    break

        # 3. Detect flows and UI patterns
        flow_link = soup.find("a", href=lambda h: h and "/flows/" in h)
        flow_name = flow_link.get_text(strip=True) if flow_link else ""

        # Construct tags
        tags: List[str] = []
        if app_category:
            for c in app_category.split(","):
                clean_c = c.strip()
                if clean_c and clean_c not in tags:
                    tags.append(clean_c)
        if app_platform:
            tags.append(app_platform.upper())
        if flow_name:
            tags.append(f"Flow: {flow_name}")

        # Construct authors info
        authors: List[AuthorInfo] = []
        if app_name:
            authors.append(AuthorInfo(
                name=app_name,
                avatar_url=app_logo_url or None,
                profile_url=f"{MOBBIN_BASE_URL}/apps" if not app_name else None,
            ))

        # Media assets
        media: List[MediaAsset] = []
        if high_res_url:
            media.append(MediaAsset(
                type="image",
                url=high_res_url,
                alt_text=f"{app_name} screen" if app_name else "Mobbin UI screen",
                dimensions="1179x2556",
            ))

        formatted_title = f"{app_name} - {flow_name or 'Screen'}" if app_name else raw_title

        return DetailItem(
            platform="mobbin",
            id=screen_id,
            title=formatted_title,
            url=url,
            description=f"UI/UX screen reference from {app_name} ({app_platform.upper()})" if app_name else "Mobbin UI/UX Screen",
            authors=authors,
            media=media,
            tags=tags,
            raw_metadata={
                "app_name": app_name,
                "app_platform": app_platform,
                "app_category": app_category,
                "app_logo_url": app_logo_url,
                "flow_name": flow_name,
                "screen_url": high_res_url,
            },
        )

    def _get_app_run_config(self) -> CrawlerRunConfig:
        """
        Crawler run config using mobbin-unlocked content script from
        https://github.com/18hyacinthe/mobbin-unlocked/tree/imgbot
        to bypass paywalls, unblur locked screen elements, and load all app screens.
        """
        script_file = Path(__file__).parent / "scripts" / "mobbin_unlocked.js"
        if script_file.exists():
            js = script_file.read_text(encoding="utf-8")
        else:
            js = (
                "(async () => {\n"
                "    const hideBanner = () => {\n"
                "        document.querySelectorAll('aside').forEach(el => el.remove());\n"
                "        document.querySelectorAll('[role=\"dialog\"]').forEach(el => el.remove());\n"
                "        document.body.style.overflow = 'auto';\n"
                "        document.documentElement.style.overflow = 'auto';\n"
                "    };\n"
                "    hideBanner();\n"
                "    for (let i = 0; i < 8; i++) {\n"
                "        window.scrollBy(0, 1800);\n"
                "        hideBanner();\n"
                "        await new Promise(r => setTimeout(r, 500));\n"
                "    }\n"
                "})();"
            )
        return CrawlerRunConfig(
            wait_for="body",
            page_timeout=self.page_timeout_ms,
            js_code=js,
            delay_before_return_html=3.0,
            verbose=False,
        )

    async def _extract_app_screens(
        self,
        crawler: AsyncWebCrawler,
        app_url: str,
    ) -> List[SearchItem]:
        """
        Extract all screen items and pre-construct detail items from a Mobbin app URL.
        """
        run_config = self._get_app_run_config()
        logger.info(f"[Mobbin] Loading app screens page: {app_url}")
        res = await crawler.arun(url=app_url, config=run_config)
        if not res.success or not res.html:
            logger.warning(f"[Mobbin] Failed to load app page: {app_url}")
            return []

        soup = BeautifulSoup(res.html, "html.parser")

        # Parse app info from OpenGraph or title
        app_name = ""
        app_platform = "ios"
        app_logo_url = ""
        app_tagline = ""

        og_img = soup.find("meta", property="og:image") or soup.find("meta", attrs={"name": "og:image"})
        if og_img and og_img.get("content"):
            parsed_og = urlparse(og_img["content"])
            params = parse_qs(parsed_og.query)
            app_name = params.get("appName", [""])[0]
            app_platform = params.get("appPlatform", [app_platform])[0]
            app_logo_url = params.get("appLogoUrl", [""])[0]
            app_tagline = params.get("appTagline", [""])[0]

        if not app_name:
            title_elem = soup.title.string if soup.title else ""
            raw_title = title_elem.replace(" | Mobbin", "").strip() if title_elem else "Mobbin App"
            app_name = raw_title.split()[0] if raw_title else "Mobbin App"

        # Extract screen UUIDs from links and Bytescale CDN source paths
        screen_links = [
            m for m in re.findall(r'/screens/([\w-]+)', res.html)
            if m not in ("ios", "android", "web", "screens")
        ]
        img_uuids = [
            m for m in re.findall(r'app_screens[/%2F]+([\w-]+)\.png', res.html)
        ]
        all_screen_ids = list(dict.fromkeys(screen_links + img_uuids))
        logger.info(f"[Mobbin] Extracted {len(all_screen_ids)} total screens for app '{app_name}' ({app_platform.upper()})")

        self._is_app_crawl = True
        search_items: List[SearchItem] = []

        for rank, sid in enumerate(all_screen_ids, 1):
            s_title = f"{app_name} Screen {rank:02d}"
            s_url = f"{MOBBIN_BASE_URL}/screens/{sid}"
            high_res_url = f"{BYTESCALE_BASE}/content/app_screens/{sid}.png?f=webp&w=1920&q=85&fit=shrink-cover"

            search_items.append(SearchItem(
                platform="mobbin",
                id=sid,
                title=s_title,
                url=s_url,
                rank=rank,
            ))

            # Pre-cache DetailItem for rapid retrieval without individual page loads
            tags = [app_name, app_platform.upper(), "Mobile App"]
            if app_tagline:
                tags.append(app_tagline)

            authors: List[AuthorInfo] = []
            if app_name:
                authors.append(AuthorInfo(
                    name=app_name,
                    avatar_url=app_logo_url or None,
                    profile_url=app_url,
                ))

            self._cached_details[sid] = DetailItem(
                platform="mobbin",
                id=sid,
                title=f"{app_name} - Screen {rank:02d}",
                url=s_url,
                description=f"UI/UX screen reference from {app_name} ({app_platform.upper()})",
                authors=authors,
                media=[MediaAsset(
                    type="image",
                    url=high_res_url,
                    alt_text=f"{app_name} screen {rank:02d}",
                    dimensions="1179x2556",
                )],
                tags=tags,
                raw_metadata={
                    "app_name": app_name,
                    "app_platform": app_platform,
                    "app_logo_url": app_logo_url,
                    "screen_url": high_res_url,
                },
            )

        return search_items

    async def _extract_screens_from_page(
        self,
        crawler: AsyncWebCrawler,
        url: str,
        run_config: CrawlerRunConfig,
    ) -> List[str]:
        """Fetch a page and extract unique /screens/{id} paths and app screen image UUIDs."""
        try:
            effective_config = self._get_app_run_config() if "/apps/" in url else run_config
            res = await crawler.arun(url=url, config=effective_config)
            if not res.success or not res.html:
                return []
            soup = BeautifulSoup(res.html, "html.parser")
            links = [
                a["href"]
                for a in soup.find_all("a", href=True)
                if a["href"].startswith("/screens/")
            ]
            img_links = [
                f"/screens/{m}"
                for m in re.findall(r'app_screens[/%2F]+([\w-]+)\.png', res.html)
            ]
            return list(dict.fromkeys(links + img_links))
        except Exception as e:
            logger.warning(f"[Mobbin] Error extracting screens from {url}: {e}")
            return []

    async def search(
        self,
        keyword: str,
        max_pages: int = 1,
        min_items: int = 20,
    ) -> List[SearchItem]:
        """
        Search Mobbin for screens matching a keyword or parse a direct Mobbin URL.

        Args:
            keyword: Search keyword (e.g. 'wallet', 'fintech', 'onboarding')
                     or a direct Mobbin URL.
            max_pages: Number of search passes / platforms to query.
            min_items: Target minimum number of search items to collect.

        Returns:
            List of SearchItem models.
        """
        clean_kw = keyword.strip()
        search_items: List[SearchItem] = []
        screen_hrefs: List[str] = []

        scroll_count = 10 if min_items > 20 else 6
        browser_config = self._get_browser_config()
        run_config = self._get_search_run_config(scrolls=scroll_count)

        logger.info(f"[Mobbin] Searching for '{clean_kw}' (target >= {min_items} items)...")

        # 1. Direct URL handling
        if clean_kw.startswith(("http://", "https://", "mobbin.com")):
            full_url = clean_kw if clean_kw.startswith("http") else f"https://{clean_kw}"
            parsed = urlparse(full_url)
            path = parsed.path.rstrip("/")

            # Case A: Mobbin App URL (e.g. /apps/coinbase-ios-...) -> ALWAYS crawl ALL screens
            if "/apps/" in path:
                if not path.endswith("/screens"):
                    if "/flows" in path:
                        path = path.replace("/flows", "/screens")
                    else:
                        path = f"{path}/screens"
                app_screens_url = f"{parsed.scheme or 'https'}://{parsed.netloc or 'mobbin.com'}{path}"
                logger.info(f"[Mobbin] App URL detected: crawling ALL screens from {app_screens_url}")
                async with AsyncWebCrawler(config=browser_config) as crawler:
                    search_items = await self._extract_app_screens(crawler, app_screens_url)
                return search_items

            # Case B: Screen URL (e.g. /screens/176591f1-... or /screens/0ada0064-...)
            # Automatically resolve the parent app and crawl ALL screens of that app
            if path.startswith("/screens/"):
                sid = path.split("/")[-1]
                logger.info(f"[Mobbin] Screen URL detected: checking for parent app to crawl all screens ({full_url})...")
                try:
                    async with AsyncWebCrawler(config=browser_config) as crawler:
                        res = await crawler.arun(url=full_url, config=run_config)
                        if res.success and res.html:
                            soup = BeautifulSoup(res.html, "html.parser")
                            parent_app_link = None
                            for a in soup.find_all("a", href=True):
                                href = a["href"]
                                if href.startswith("/apps/") and not href.startswith("/apps/undefined"):
                                    parent_app_link = href
                                    break

                            if parent_app_link:
                                if not parent_app_link.endswith("/screens"):
                                    if "/flows" in parent_app_link:
                                        parent_app_link = parent_app_link.replace("/flows", "/screens")
                                    else:
                                        parent_app_link = f"{parent_app_link.rstrip('/')}/screens"
                                full_app_url = f"{parsed.scheme or 'https'}://{parsed.netloc or 'mobbin.com'}{parent_app_link}"
                                logger.info(f"[Mobbin] Screen {sid} resolved to parent app: {full_app_url}. Crawling ALL screens...")
                                return await self._extract_app_screens(crawler, full_app_url)
                except Exception as e:
                    logger.warning(f"[Mobbin] Could not resolve parent app for {full_url}: {e}")

                # Fallback: single screen if no parent app link found or error
                logger.info(f"[Mobbin] Falling back to single screen for {full_url}")
                search_items.append(SearchItem(
                    platform="mobbin",
                    id=sid,
                    title=f"Mobbin Screen {sid[:8]}",
                    url=full_url,
                    rank=1,
                ))
                return search_items

            # Case C: Any other Mobbin direct URL (e.g. discover, search, saved)
            async with AsyncWebCrawler(config=browser_config) as crawler:
                extracted = await self._extract_screens_from_page(crawler, full_url, run_config)
                for rank, href in enumerate(extracted, 1):
                    sid = href.strip("/").split("/")[-1]
                    search_items.append(SearchItem(
                        platform="mobbin",
                        id=sid,
                        title=f"Mobbin Screen {sid[:8]}",
                        url=f"{MOBBIN_BASE_URL}{href}",
                        rank=rank,
                    ))
                logger.info(f"[Mobbin] Extracted {len(search_items)} screens from direct URL: {full_url}")
                return search_items

        # 2. Keyword Search
        platforms = ["ios"]
        if max_pages > 1 or min_items > 12:
            platforms.extend(["web", "android"] if max_pages > 1 else ["android", "web"])

        async with AsyncWebCrawler(config=browser_config) as crawler:
            # Query screens by keyword across platforms
            for plat in platforms:
                screen_search_url = f"{MOBBIN_BASE_URL}/search/apps/{plat}?content_type=screens&q={quote(clean_kw)}"
                logger.info(f"[Mobbin] Fetching screen search: {screen_search_url}")
                found = await self._extract_screens_from_page(crawler, screen_search_url, run_config)
                for h in found:
                    if h not in screen_hrefs:
                        screen_hrefs.append(h)

                if len(screen_hrefs) >= min_items:
                    break

            # If more screens needed, query matching apps and extract their screens
            if len(screen_hrefs) < min_items:
                app_search_url = f"{MOBBIN_BASE_URL}/search/apps/ios?content_type=apps&q={quote(clean_kw)}"
                logger.info(f"[Mobbin] Querying matching apps: {app_search_url}")
                try:
                    res_apps = await crawler.arun(url=app_search_url, config=run_config)
                    if res_apps.success and res_apps.html:
                        soup_apps = BeautifulSoup(res_apps.html, "html.parser")
                        app_links = list(dict.fromkeys(
                            a["href"]
                            for a in soup_apps.find_all("a", href=True)
                            if a["href"].startswith("/apps/")
                        ))
                        logger.info(f"[Mobbin] Found {len(app_links)} matching apps for '{clean_kw}'")

                        # Crawl top matching apps for screen assets
                        for app_link in app_links[:10]:
                            if len(screen_hrefs) >= min_items:
                                break
                            target_app_url = f"{MOBBIN_BASE_URL}{app_link}"
                            app_screens = await self._extract_screens_from_page(crawler, target_app_url, run_config)
                            for s in app_screens:
                                if s not in screen_hrefs:
                                    screen_hrefs.append(s)
                except Exception as e:
                    logger.warning(f"[Mobbin] Error querying matching apps: {e}")

        # Build SearchItem models
        for rank, href in enumerate(screen_hrefs, 1):
            sid = href.strip("/").split("/")[-1]
            search_items.append(SearchItem(
                platform="mobbin",
                id=sid,
                title=f"Mobbin Screen {sid[:8]}",
                url=f"{MOBBIN_BASE_URL}{href}",
                rank=rank,
            ))

        logger.info(f"[Mobbin] Total search items collected: {len(search_items)}")
        return search_items

    async def crawl_details(
        self,
        search_items: List[SearchItem],
        limit: int = 10,
        concurrency: int = 3,
    ) -> List[DetailItem]:
        """
        Extract detailed metadata and high-res upscaled media for search items.

        Args:
            search_items: List of SearchItem instances.
            limit: Maximum detail items to crawl.
            concurrency: Number of parallel crawl workers.

        Returns:
            List of DetailItem models.
        """
        # If crawling a direct app URL and no explicit sub-limit was requested, crawl ALL screens
        if self._is_app_crawl and (limit <= 0 or limit == MOBBIN_DEFAULT_DETAIL_LIMIT):
            target_items = search_items
        else:
            target_items = search_items[:limit] if limit > 0 else search_items

        if not target_items:
            return []

        logger.info(f"[Mobbin] Crawling details for {len(target_items)} screens (concurrency={concurrency})...")

        browser_config = self._get_browser_config()
        run_config = self._get_detail_run_config()
        detail_items: List[DetailItem] = []
        semaphore = asyncio.Semaphore(concurrency)

        async with AsyncWebCrawler(config=browser_config) as crawler:
            async def _crawl_single(item: SearchItem) -> Optional[DetailItem]:
                cached = self._cached_details.get(item.id)
                if cached:
                    return cached

                async with semaphore:
                    try:
                        logger.info(f"[Mobbin] Crawling screen: {item.url}")
                        res = await crawler.arun(url=item.url, config=run_config)
                        if not res.success or not res.html:
                            logger.warning(f"[Mobbin] Failed to load screen page: {item.url}")
                            return None
                        detail = self.parse_screen_html(item.id, item.url, res.html)
                        return detail
                    except Exception as e:
                        logger.error(f"[Mobbin] Error extracting detail for {item.url}: {e}")
                        return None

            tasks = [_crawl_single(it) for it in target_items]
            results = await asyncio.gather(*tasks, return_exceptions=False)
            detail_items = [r for r in results if r is not None]

        logger.info(f"[Mobbin] Successfully extracted {len(detail_items)} detail items")
        return detail_items
