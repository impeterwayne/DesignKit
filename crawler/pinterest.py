"""
Pinterest crawler module.
Handles search scraping and pin detail extraction using Crawl4AI.
"""

import asyncio
import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote
from bs4 import BeautifulSoup
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

from crawler.config import (
    DEFAULT_USER_AGENT,
    PINTEREST_BASE_URL,
    PINTEREST_COOKIES_PATH,
    PINTEREST_DEFAULT_DETAIL_LIMIT,
    PINTEREST_SEARCH_URL,
)
from crawler.cookies import load_cookies
from crawler.models import AuthorInfo, DetailItem, InteractionStats, MediaAsset, SearchItem

logger = logging.getLogger("crawler.pinterest")

_IMAGE_KEY_ORDER = ("orig", "originals", "1200x", "736x", "564x", "474x", "236x")


class PinterestCrawler:
    """Crawler specialized for Pinterest search and pin detail pages."""

    def __init__(
        self,
        cookies_path: Optional[str] = None,
        headless: bool = True,
        user_agent: str = DEFAULT_USER_AGENT,
        page_timeout_ms: int = 35000,
    ):
        self.cookies_path = cookies_path or str(PINTEREST_COOKIES_PATH)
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

    def _get_detail_run_config(self) -> CrawlerRunConfig:
        """Create crawler run config for detail pages."""
        return CrawlerRunConfig(
            wait_for="body",
            page_timeout=self.page_timeout_ms,
            js_code="window.scrollTo(0, 400);",
            delay_before_return_html=2.0,
            verbose=False,
        )

    @staticmethod
    def build_search_url(keyword: str) -> str:
        """Build a Pinterest search URL with normalized whitespace and percent-encoding."""
        normalized = re.sub(r"\s+", " ", keyword.strip())
        encoded_keyword = quote(normalized, safe="")
        return f"{PINTEREST_SEARCH_URL}?q={encoded_keyword}"

    @staticmethod
    def _extract_pin_id(value: Optional[str]) -> str:
        """Extract numeric pin ID from a /pin/<id>/ path, URL, or raw string."""
        if not value:
            return ""
        text = str(value).strip()
        if text.isdigit():
            return text
        match = re.search(r"/pin/(\d+)", text)
        return match.group(1) if match else ""

    @staticmethod
    def _upgrade_dom_image_url(url: Optional[str]) -> Optional[str]:
        """
        Upgrade DOM thumbnail URLs on i.pinimg.com safely up to /736x/.
        Never rewrites /236x/.../*.jpg to /originals/.../*.jpg because originals
        preserve the uploaded extension (.png/.webp/.gif) and may 403/404 as .jpg.
        """
        if not url:
            return None
        clean = str(url).strip()
        if not clean:
            return None
        if re.search(r"/(?:30x30_RS|50x50_RS|75x75_RS|140x140_RS)/", clean):
            return None
        if "i.pinimg.com/originals/" in clean:
            return clean
        if "i.pinimg.com/" in clean:
            return re.sub(
                r"(https?://i\.pinimg\.com/)(?:236x|474x|564x)(/)",
                r"\g<1>736x\2",
                clean,
            )
        return clean

    @staticmethod
    def _pick_largest_srcset_url(srcset: Optional[str]) -> Optional[str]:
        """Pick the highest-resolution candidate URL from an HTML srcset string."""
        if not srcset:
            return None
        candidates = [part.strip().split()[0] for part in srcset.split(",") if part.strip()]
        return candidates[-1] if candidates else None

    @staticmethod
    def _best_image_from_dict(images_dict: Any) -> Tuple[Optional[str], Optional[str]]:
        """Select highest-resolution image URL and WxH dimensions from Pinterest images dict."""
        if not isinstance(images_dict, dict):
            return None, None

        for key in _IMAGE_KEY_ORDER:
            entry = images_dict.get(key)
            if isinstance(entry, dict) and entry.get("url"):
                w = entry.get("width")
                h = entry.get("height")
                dims = f"{w}x{h}" if w and h else None
                return entry["url"], dims

        for entry in images_dict.values():
            if isinstance(entry, dict) and entry.get("url"):
                w = entry.get("width")
                h = entry.get("height")
                dims = f"{w}x{h}" if w and h else None
                return entry["url"], dims

        return None, None

    @staticmethod
    def _hex_to_color_dict(hex_color: Optional[str]) -> Optional[Dict[str, Any]]:
        """Convert a #RRGGBB hex string to the RGB dict expected by markdown_generator."""
        if not hex_color or not isinstance(hex_color, str):
            return None
        match = re.fullmatch(r"#?([0-9a-fA-F]{6})", hex_color.strip())
        if not match:
            return None
        raw = match.group(1)
        return {
            "r": int(raw[0:2], 16),
            "g": int(raw[2:4], 16),
            "b": int(raw[4:6], 16),
            "hex": f"#{raw.upper()}",
        }

    @classmethod
    def _scan_for_pins(cls, node: Any, pins_by_id: Dict[str, Dict[str, Any]]) -> None:
        """Recursively collect pin dicts containing id and images from embedded JSON."""
        if isinstance(node, dict):
            pid = node.get("id")
            if isinstance(pid, (str, int)) and str(pid).isdigit() and isinstance(node.get("images"), dict):
                pid_str = str(pid)
                existing = pins_by_id.get(pid_str)
                if not existing or len(node) > len(existing):
                    pins_by_id[pid_str] = node
            for val in node.values():
                if isinstance(val, (dict, list)):
                    cls._scan_for_pins(val, pins_by_id)
        elif isinstance(node, list):
            for item in node:
                if isinstance(item, (dict, list)):
                    cls._scan_for_pins(item, pins_by_id)

    @classmethod
    def _extract_embedded_pins(cls, soup: BeautifulSoup) -> Dict[str, Dict[str, Any]]:
        """Extract pin metadata dictionaries from Pinterest's embedded JSON scripts."""
        pins_by_id: Dict[str, Dict[str, Any]] = {}

        props_script = soup.find("script", id="__PWS_INITIAL_PROPS__")
        if props_script and props_script.string:
            try:
                props_data = json.loads(props_script.string)
                irs = props_data.get("initialReduxState", {}) if isinstance(props_data, dict) else {}
                pins_map = irs.get("pins", {})
                if isinstance(pins_map, dict):
                    for pid, p_obj in pins_map.items():
                        if isinstance(p_obj, dict):
                            pins_by_id[str(pid)] = p_obj

                resources = irs.get("resources", {})
                if isinstance(resources, dict):
                    for res_name in ("PinResource", "BaseSearchResource", "SearchResource"):
                        if res_name in resources:
                            cls._scan_for_pins(resources[res_name], pins_by_id)
                    if not pins_by_id:
                        cls._scan_for_pins(resources, pins_by_id)
            except Exception:
                pass

        for s in soup.find_all("script", type="application/json"):
            if s.get("id") in ("__PWS_INITIAL_PROPS__", "__PWS_DATA__", "__PWS_ROUTES__", "__dk_pinterest_pins__"):
                continue
            txt = s.string or ""
            if '"PinResource"' not in txt:
                continue
            try:
                blob = json.loads(txt)
            except Exception:
                continue
            if isinstance(blob, dict) and blob.get("resource", {}).get("name") == "PinResource":
                resp_data = blob.get("response", {}).get("data")
                if isinstance(resp_data, dict) and resp_data.get("id"):
                    pid_str = str(resp_data["id"])
                    existing = pins_by_id.get(pid_str)
                    if not existing or len(resp_data) >= len(existing):
                        pins_by_id[pid_str] = resp_data

        return pins_by_id

    @staticmethod
    def _extract_author_from_user_dict(user: Any) -> Optional[AuthorInfo]:
        """Build AuthorInfo from a Pinterest native_creator or pinner dict."""
        if not isinstance(user, dict):
            return None
        username = (user.get("username") or "").strip() or None
        first_name = (user.get("first_name") or "").strip()
        last_name = (user.get("last_name") or "").strip()
        full_name = (user.get("full_name") or f"{first_name} {last_name}".strip() or username or "").strip()
        if not full_name:
            return None

        profile_url = f"{PINTEREST_BASE_URL}/{username}/" if username else None
        avatar_url = (
            user.get("image_large_url")
            or user.get("image_medium_url")
            or user.get("image_small_url")
        )
        bio = (user.get("about") or "").strip() or None
        return AuthorInfo(
            name=full_name,
            username=username,
            profile_url=profile_url,
            avatar_url=avatar_url,
            bio=bio,
        )

    @staticmethod
    def _extract_stats_from_pin_obj(pin_obj: Dict[str, Any]) -> Optional[InteractionStats]:
        """Extract saves, reaction likes, and comments from a Pinterest pin object."""
        if not isinstance(pin_obj, dict) or not pin_obj:
            return None

        agg = pin_obj.get("aggregated_pin_data")
        agg_stats = agg.get("aggregated_stats", {}) if isinstance(agg, dict) else {}

        saves = pin_obj.get("repin_count")
        if saves is None and isinstance(agg_stats, dict):
            saves = agg_stats.get("saves")

        likes: Optional[int] = None
        reactions = pin_obj.get("reaction_counts")
        if isinstance(reactions, dict) and reactions:
            int_vals = [v for v in reactions.values() if isinstance(v, int)]
            if int_vals:
                likes = sum(int_vals)

        comments = pin_obj.get("comment_count")
        if comments is None and isinstance(agg, dict):
            comments = agg.get("comment_count")

        if saves is None and likes is None and comments is None:
            return None

        return InteractionStats(
            saves=str(saves) if saves is not None else None,
            likes=str(likes) if likes is not None else None,
            comments=str(comments) if comments is not None else None,
        )

    @staticmethod
    def _best_video_from_video_list(video_list: Any) -> Tuple[Optional[str], Optional[str]]:
        """Pick best MP4 (or HLS fallback) video URL and dimensions from video_list."""
        if not isinstance(video_list, dict):
            return None, None

        for key in ("V_720P", "V_480P", "V_360P", "V_EXP7", "V_EXP6", "V_EXP5", "V_EXP4", "V_EXP3"):
            entry = video_list.get(key)
            if isinstance(entry, dict) and entry.get("url"):
                w = entry.get("width")
                h = entry.get("height")
                return entry["url"], (f"{w}x{h}" if w and h else None)

        for entry in video_list.values():
            if isinstance(entry, dict) and str(entry.get("url", "")).split("?")[0].endswith(".mp4"):
                w = entry.get("width")
                h = entry.get("height")
                return entry["url"], (f"{w}x{h}" if w and h else None)

        hls = video_list.get("V_HLSV4")
        if isinstance(hls, dict) and hls.get("url"):
            w = hls.get("width")
            h = hls.get("height")
            return hls["url"], (f"{w}x{h}" if w and h else None)

        for entry in video_list.values():
            if isinstance(entry, dict) and entry.get("url"):
                w = entry.get("width")
                h = entry.get("height")
                return entry["url"], (f"{w}x{h}" if w and h else None)

        return None, None

    @staticmethod
    def _image_asset_type(url: str) -> str:
        clean = url.split("?")[0].lower()
        return "gif" if clean.endswith(".gif") else "image"

    @classmethod
    def _collect_media_from_pin_obj(cls, pin_obj: Dict[str, Any]) -> List[MediaAsset]:
        """Collect deduplicated high-res image, story/carousel, and video assets from pin JSON."""
        if not isinstance(pin_obj, dict) or not pin_obj:
            return []

        media: List[MediaAsset] = []
        seen_urls = set()
        alt_text = (pin_obj.get("alt_text") or pin_obj.get("auto_alt_text") or "").strip() or None

        def _add_image_dict(images_dict: Any, item_alt: Optional[str] = alt_text) -> None:
            url, dims = cls._best_image_from_dict(images_dict)
            if url and url not in seen_urls:
                seen_urls.add(url)
                media.append(
                    MediaAsset(
                        type=cls._image_asset_type(url),
                        url=url,
                        alt_text=item_alt,
                        dimensions=dims,
                    )
                )

        def _add_video_dict(video_list: Any) -> None:
            v_url, v_dims = cls._best_video_from_video_list(video_list)
            if v_url and v_url not in seen_urls:
                seen_urls.add(v_url)
                media.append(MediaAsset(type="video", url=v_url, dimensions=v_dims))

        # 1. Main pin image
        _add_image_dict(pin_obj.get("images"))

        # 2. Story / Idea pin multi-page media
        story_data = pin_obj.get("story_pin_data")
        if isinstance(story_data, dict):
            for page in story_data.get("pages", []) or []:
                if not isinstance(page, dict):
                    continue
                if isinstance(page.get("image_adjusted"), dict):
                    _add_image_dict(page["image_adjusted"].get("images"))
                if isinstance(page.get("image"), dict):
                    _add_image_dict(page["image"].get("images"))
                for block in page.get("blocks", []) or []:
                    if not isinstance(block, dict):
                        continue
                    if isinstance(block.get("image"), dict):
                        _add_image_dict(block["image"].get("images"))
                    if isinstance(block.get("video"), dict):
                        _add_video_dict(block["video"].get("video_list"))

        # 3. Carousel slots
        carousel_data = pin_obj.get("carousel_data")
        if isinstance(carousel_data, dict):
            for slot in carousel_data.get("carousel_slots", []) or []:
                if isinstance(slot, dict):
                    slot_alt = (slot.get("title") or slot.get("details") or alt_text or "").strip() or None
                    _add_image_dict(slot.get("images"), item_alt=slot_alt)

        # 4. Top-level video
        videos = pin_obj.get("videos")
        if isinstance(videos, dict):
            _add_video_dict(videos.get("video_list"))

        return media

    @staticmethod
    def _clean_aria_title(raw_label: Optional[str]) -> str:
        if not raw_label:
            return ""
        cleaned = re.sub(r"\s+pin\s+page\s*$", "", str(raw_label).strip(), flags=re.IGNORECASE)
        return cleaned.strip()

    def parse_search_html(self, html: str, page_num: int = 1) -> List[SearchItem]:
        """Parse Pinterest search HTML into structured SearchItem models."""
        soup = BeautifulSoup(html, "html.parser")
        embedded_pins = self._extract_embedded_pins(soup)

        candidates: List[Dict[str, Optional[str]]] = []

        # 1. Scroll-captured pins injected by scroll_js (preserves pins unmounted by virtual scrolling)
        captured_script = soup.find("script", id="__dk_pinterest_pins__")
        if captured_script and captured_script.string:
            try:
                captured = json.loads(captured_script.string)
                if isinstance(captured, list):
                    for entry in captured:
                        if isinstance(entry, dict):
                            candidates.append({
                                "id": entry.get("id"),
                                "href": entry.get("href"),
                                "aria_label": entry.get("ariaLabel"),
                                "img_src": entry.get("imgSrc"),
                                "img_srcset": entry.get("imgSrcset"),
                                "img_alt": entry.get("imgAlt"),
                            })
            except Exception:
                pass

        # 2. Live DOM pin elements
        pin_elems = soup.find_all(attrs={"data-test-id": "pin"})
        if not pin_elems:
            pin_elems = soup.find_all(attrs={"data-test-id": "pinWrapper"})

        if pin_elems:
            for elem in pin_elems:
                link_tag = elem.find("a", href=lambda h: h and "/pin/" in str(h))
                href = link_tag.get("href") if link_tag else None
                pin_id = (
                    elem.get("data-test-pin-id")
                    or elem.get("data-pin-drag-id")
                    or self._extract_pin_id(href)
                )
                img_tag = elem.find("img")
                candidates.append({
                    "id": str(pin_id) if pin_id else None,
                    "href": href,
                    "aria_label": link_tag.get("aria-label") if link_tag else None,
                    "img_src": (img_tag.get("src") or img_tag.get("data-src")) if img_tag else None,
                    "img_srcset": img_tag.get("srcset") if img_tag else None,
                    "img_alt": img_tag.get("alt") if img_tag else None,
                })
        elif not candidates:
            for link_tag in soup.find_all("a", href=re.compile(r"/pin/\d+")):
                href = link_tag.get("href")
                img_tag = link_tag.find("img")
                candidates.append({
                    "id": self._extract_pin_id(href),
                    "href": href,
                    "aria_label": link_tag.get("aria-label"),
                    "img_src": (img_tag.get("src") or img_tag.get("data-src")) if img_tag else None,
                    "img_srcset": img_tag.get("srcset") if img_tag else None,
                    "img_alt": img_tag.get("alt") if img_tag else None,
                })

        items: List[SearchItem] = []
        seen_ids = set()
        rank_offset = (page_num - 1) * 50

        for entry in candidates:
            pin_id = self._extract_pin_id(entry.get("id") or entry.get("href"))
            if not pin_id or pin_id in seen_ids:
                continue
            seen_ids.add(pin_id)

            pin_url = f"{PINTEREST_BASE_URL}/pin/{pin_id}/"
            pin_obj = embedded_pins.get(pin_id, {})

            # Title priority: embedded JSON -> cleaned aria-label -> img alt -> fallback
            title = (pin_obj.get("title") or pin_obj.get("grid_title") or "").strip()
            if not title:
                title = self._clean_aria_title(entry.get("aria_label"))
            if not title:
                alt = (entry.get("img_alt") or "").strip()
                if alt and not alt.lower().startswith("this may contain:"):
                    title = alt
                elif alt:
                    title = alt
            if not title:
                title = f"Pinterest Pin {pin_id}"

            # Preview image priority: embedded JSON best -> srcset/src upgraded safely to 736x
            preview_image, _ = self._best_image_from_dict(pin_obj.get("images"))
            if not preview_image:
                best_dom_src = self._pick_largest_srcset_url(entry.get("img_srcset")) or entry.get("img_src")
                preview_image = self._upgrade_dom_image_url(best_dom_src)

            author = (
                self._extract_author_from_user_dict(pin_obj.get("native_creator"))
                or self._extract_author_from_user_dict(pin_obj.get("pinner"))
            )
            stats = self._extract_stats_from_pin_obj(pin_obj)

            items.append(
                SearchItem(
                    platform="pinterest",
                    id=pin_id,
                    title=title,
                    url=pin_url,
                    preview_image=preview_image,
                    author=author,
                    stats=stats,
                    rank=rank_offset + len(items) + 1,
                )
            )

        return items

    def parse_detail_html(self, html: str, search_item: SearchItem) -> DetailItem:
        """Parse Pinterest pin detail page HTML into a DetailItem model."""
        soup = BeautifulSoup(html, "html.parser")
        embedded_pins = self._extract_embedded_pins(soup)

        pin_id = search_item.id or self._extract_pin_id(search_item.url)
        pin_obj: Dict[str, Any] = embedded_pins.get(pin_id, {})
        if not pin_obj and not pin_id and embedded_pins:
            first_id = next(iter(embedded_pins))
            pin_id = first_id
            pin_obj = embedded_pins[first_id]

        # JSON-LD metadata (if present)
        json_ld_data: Dict[str, Any] = {}
        for s in soup.find_all("script", type="application/ld+json"):
            if s.string:
                try:
                    data = json.loads(s.string)
                    if isinstance(data, list) and data and isinstance(data[0], dict):
                        json_ld_data = data[0]
                    elif isinstance(data, dict):
                        json_ld_data = data
                    break
                except Exception:
                    pass

        # Meta tags
        meta_data: Dict[str, str] = {}
        for m in soup.find_all("meta"):
            name = m.get("property") or m.get("name")
            content = m.get("content")
            if name and content:
                meta_data[name] = content

        # Title
        title = (pin_obj.get("title") or pin_obj.get("grid_title") or "").strip()
        if not title:
            closeup_title = soup.find(attrs={"data-test-id": "closeup-title"})
            if closeup_title and closeup_title.get_text(strip=True):
                title = closeup_title.get_text(strip=True)
        if not title:
            h1 = soup.find("h1")
            if h1 and h1.get_text(strip=True):
                title = h1.get_text(strip=True)
        if not title and meta_data.get("og:title"):
            title = meta_data["og:title"].strip()
        if not title:
            title = search_item.title

        # Description
        description = (
            (pin_obj.get("closeup_unified_description") or pin_obj.get("description") or "").strip()
            or None
        )
        if not description:
            for tid in ("structured-description", "product-description", "product-description-preview"):
                desc_el = soup.find(attrs={"data-test-id": tid})
                if desc_el:
                    txt = desc_el.get_text(separator="\n", strip=True)
                    if txt:
                        description = txt
                        break
        if not description and meta_data.get("description"):
            description = meta_data["description"].strip() or None

        # Authors
        authors: List[AuthorInfo] = []
        seen_author_keys = set()
        for user_key in ("native_creator", "pinner"):
            author_info = self._extract_author_from_user_dict(pin_obj.get(user_key))
            if author_info:
                dedup_key = (author_info.username or author_info.name).lower()
                if dedup_key not in seen_author_keys:
                    seen_author_keys.add(dedup_key)
                    authors.append(author_info)

        if not authors:
            creator_card = soup.find(attrs={"data-test-id": "creator-card-profile"})
            if creator_card:
                name_el = creator_card.find(attrs={"data-test-id": "creator-profile-name"})
                link_el = creator_card.find(attrs={"data-test-id": "creator-profile-link"}) or creator_card.find("a", href=True)
                avatar_box = creator_card.find(attrs={"data-test-id": "creator-avatar"}) or creator_card
                avatar_img = avatar_box.find("img") if avatar_box else None

                c_name = name_el.get_text(strip=True) if name_el else (link_el.get_text(strip=True) if link_el else "")
                href = link_el.get("href", "") if link_el else ""
                c_username = href.strip("/").split("/")[0] if href else None
                c_url = (href if href.startswith("http") else f"{PINTEREST_BASE_URL}{href}") if href else None
                c_avatar = avatar_img.get("src") if avatar_img else None
                if c_name:
                    authors.append(
                        AuthorInfo(
                            name=c_name,
                            username=c_username,
                            profile_url=c_url,
                            avatar_url=c_avatar,
                        )
                    )

        if not authors and search_item.author and search_item.author.name:
            authors.append(search_item.author)

        # Media assets: prefer embedded pin JSON, then closeup-scoped DOM only
        media = self._collect_media_from_pin_obj(pin_obj)
        if not media:
            seen_urls = set()
            for tid in ("closeup-body-image-container", "closeup-media-container", "closeup-visual-container"):
                container = soup.find(attrs={"data-test-id": tid})
                if not container:
                    continue
                for img in container.find_all("img"):
                    src = self._pick_largest_srcset_url(img.get("srcset")) or img.get("src") or img.get("data-src")
                    upgraded = self._upgrade_dom_image_url(src)
                    if upgraded and upgraded not in seen_urls:
                        seen_urls.add(upgraded)
                        media.append(
                            MediaAsset(
                                type=self._image_asset_type(upgraded),
                                url=upgraded,
                                alt_text=img.get("alt"),
                            )
                        )
                for vid in container.find_all("video"):
                    v_src = vid.get("src")
                    if not v_src:
                        source_tag = vid.find("source")
                        if source_tag:
                            v_src = source_tag.get("src")
                    if v_src and v_src not in seen_urls:
                        seen_urls.add(v_src)
                        media.append(MediaAsset(type="video", url=v_src))

        if not media and meta_data.get("og:image"):
            og_img = self._upgrade_dom_image_url(meta_data["og:image"])
            if og_img:
                media.append(MediaAsset(type=self._image_asset_type(og_img), url=og_img))

        if not media and search_item.preview_image:
            media.append(
                MediaAsset(
                    type=self._image_asset_type(search_item.preview_image),
                    url=search_item.preview_image,
                )
            )

        # Tags
        tags: List[str] = []
        seen_tags = set()

        def _add_tag(val: Optional[str]) -> None:
            if not val or not isinstance(val, str):
                return
            cleaned = val.strip().lstrip("#").strip()
            if cleaned and cleaned.lower() not in seen_tags:
                seen_tags.add(cleaned.lower())
                tags.append(cleaned)

        for ht in pin_obj.get("hashtags") or []:
            _add_tag(ht)

        pin_join = pin_obj.get("pin_join")
        if isinstance(pin_join, dict):
            for va in pin_join.get("visual_annotation") or []:
                _add_tag(va)

        board = pin_obj.get("board")
        board_name = board.get("name") if isinstance(board, dict) else None
        board_url_raw = board.get("url") if isinstance(board, dict) else None
        board_url = (
            (board_url_raw if board_url_raw.startswith("http") else f"{PINTEREST_BASE_URL}{board_url_raw}")
            if isinstance(board_url_raw, str) and board_url_raw
            else None
        )
        _add_tag(board_name)

        category = pin_obj.get("category")
        if isinstance(category, str) and category.strip().lower() != "other":
            _add_tag(category)

        # Colors
        dominant_color = pin_obj.get("dominant_color")
        colors = self._hex_to_color_dict(dominant_color)

        # Stats
        stats = self._extract_stats_from_pin_obj(pin_obj)
        dom_likes_el = soup.find(attrs={"data-test-id": "reactions-count"})
        dom_comments_el = soup.find(attrs={"data-test-id": "comments-count-container"})
        dom_likes = dom_likes_el.get_text(strip=True) if dom_likes_el else None
        dom_comments = dom_comments_el.get_text(strip=True) if dom_comments_el else None
        if stats:
            if not stats.likes and dom_likes:
                stats.likes = dom_likes
            if not stats.comments and dom_comments:
                stats.comments = dom_comments
        elif dom_likes or dom_comments:
            stats = InteractionStats(
                saves=search_item.stats.saves if search_item.stats else None,
                likes=dom_likes or (search_item.stats.likes if search_item.stats else None),
                comments=dom_comments or (search_item.stats.comments if search_item.stats else None),
            )
        else:
            stats = search_item.stats

        published_date = (
            (str(pin_obj.get("created_at")).strip() if pin_obj.get("created_at") else None)
            or meta_data.get("article:published_time")
        )

        raw_metadata = {
            k: v
            for k, v in {
                "board": board_name,
                "board_url": board_url,
                "source_link": pin_obj.get("link"),
                "domain": pin_obj.get("domain"),
                "dominant_color": dominant_color,
            }.items()
            if v
        }

        return DetailItem(
            platform="pinterest",
            id=pin_id,
            title=title,
            url=search_item.url or f"{PINTEREST_BASE_URL}/pin/{pin_id}/",
            description=description,
            authors=authors,
            media=media,
            tags=tags,
            colors=colors,
            stats=stats,
            published_date=published_date,
            json_ld=json_ld_data if json_ld_data else None,
            raw_metadata=raw_metadata,
        )

    async def search(
        self,
        keyword: str,
        max_pages: int = 1,
        min_items: int = PINTEREST_DEFAULT_DETAIL_LIMIT,
    ) -> List[SearchItem]:
        """Search Pinterest for a keyword using dynamic infinite scrolling."""
        browser_cfg = self._get_browser_config()
        target_items = max(min_items, max_pages * PINTEREST_DEFAULT_DETAIL_LIMIT) + 10
        max_scrolls = max(12, (target_items // 8) + 6)
        scroll_js = f"""
        async function scrollAndCollectPins() {{
            const pinMap = new Map();
            function collect() {{
                const cards = document.querySelectorAll('[data-test-id="pin"]');
                for (const card of cards) {{
                    const link = card.querySelector('a[href*="/pin/"]');
                    const href = link ? link.getAttribute('href') : '';
                    const idMatch = href ? href.match(/\\/pin\\/(\\d+)/) : null;
                    const id = card.getAttribute('data-test-pin-id') || card.getAttribute('data-pin-drag-id') || (idMatch ? idMatch[1] : '');
                    if (!id) continue;
                    const img = card.querySelector('img');
                    if (!pinMap.has(id)) {{
                        pinMap.set(id, {{
                            id: id,
                            href: href,
                            ariaLabel: link ? (link.getAttribute('aria-label') || '') : '',
                            imgSrc: img ? (img.getAttribute('src') || img.getAttribute('data-src') || '') : '',
                            imgSrcset: img ? (img.getAttribute('srcset') || '') : '',
                            imgAlt: img ? (img.getAttribute('alt') || '') : ''
                        }});
                    }}
                }}
            }}
            collect();
            let stagnant = 0;
            for (let i = 0; i < {max_scrolls} && pinMap.size < {target_items}; i++) {{
                const before = pinMap.size;
                window.scrollBy(0, Math.max(window.innerHeight * 1.5, 1200));
                await new Promise(r => setTimeout(r, 1000));
                collect();
                if (pinMap.size === before) {{
                    stagnant++;
                    if (stagnant >= 3) break;
                }} else {{
                    stagnant = 0;
                }}
            }}
            let el = document.getElementById('__dk_pinterest_pins__');
            if (!el) {{
                el = document.createElement('script');
                el.id = '__dk_pinterest_pins__';
                el.type = 'application/json';
                document.body.appendChild(el);
            }}
            el.textContent = JSON.stringify(Array.from(pinMap.values()));
        }}
        await scrollAndCollectPins();
        """

        run_cfg = CrawlerRunConfig(
            wait_for="body",
            js_code=scroll_js,
            delay_before_return_html=2.0,
            page_timeout=self.page_timeout_ms,
            verbose=False,
        )

        logger.info(
            f"[Pinterest] Searching for '{keyword}' (target >= {target_items} pins, max {max_scrolls} scroll steps)..."
        )

        url = self.build_search_url(keyword)
        async with AsyncWebCrawler(config=browser_cfg) as crawler:
            result = await crawler.arun(url, config=run_cfg)

            if not result.success:
                logger.warning(f"[Pinterest] Failed to load search page: {result.error_message}")
                return []

            items = self.parse_search_html(result.html, page_num=1)

        logger.info(f"[Pinterest] Total search items collected: {len(items)}")
        return items

    async def crawl_details(
        self,
        search_items: List[SearchItem],
        limit: int = PINTEREST_DEFAULT_DETAIL_LIMIT,
        concurrency: int = 3,
    ) -> List[DetailItem]:
        """Crawl detail pages for search items in parallel with concurrency limit."""
        target_items = search_items[:limit] if limit > 0 else search_items
        if not target_items:
            return []

        logger.info(f"[Pinterest] Crawling {len(target_items)} detail pages (concurrency: {concurrency})...")

        browser_cfg = self._get_browser_config()
        run_cfg = self._get_detail_run_config()
        semaphore = asyncio.Semaphore(concurrency)
        detail_results: List[DetailItem] = []

        async with AsyncWebCrawler(config=browser_cfg) as crawler:
            async def _crawl_single(item: SearchItem, max_retries: int = 3) -> Optional[DetailItem]:
                async with semaphore:
                    for attempt in range(1, max_retries + 1):
                        try:
                            logger.info(f"[Pinterest] Fetching pin detail: {item.title[:35]} ({item.url})")
                            res = await crawler.arun(item.url, config=run_cfg)
                            if res.success and res.html:
                                return self.parse_detail_html(res.html, item)

                            if res.error_message and ("429" in res.error_message or "rate" in res.error_message.lower()) and attempt < max_retries:
                                wait_time = 3.0 * attempt
                                logger.warning(f"[Pinterest] Rate limited on {item.url}. Backing off for {wait_time}s (attempt {attempt}/{max_retries})...")
                                await asyncio.sleep(wait_time)
                                continue
                            else:
                                logger.warning(f"[Pinterest] Failed detail crawl for {item.url}: {res.error_message}")
                                break
                        except Exception as e:
                            logger.error(f"[Pinterest] Error crawling detail {item.url}: {e}")
                            if attempt < max_retries:
                                await asyncio.sleep(2.0 * attempt)
                                continue
                            break

                    return DetailItem(
                        platform="pinterest",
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

        logger.info(f"[Pinterest] Successfully crawled {len(detail_results)} detail items")
        return detail_results
