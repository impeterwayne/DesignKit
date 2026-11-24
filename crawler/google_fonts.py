"""
Google Fonts crawler module.
Handles catalog search, metadata extraction, CSS2 embed generation, and font file discovery.
"""

import asyncio
import csv
import io
import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote, quote_plus

import aiohttp
from bs4 import BeautifulSoup

from crawler.config import (
    DEFAULT_USER_AGENT,
    GOOGLE_FONTS_BASE_URL,
    GOOGLE_FONTS_CSS2_URL,
    GOOGLE_FONTS_DOWNLOAD_LIST_URL,
    GOOGLE_FONTS_METADATA_URL,
    GOOGLE_FONTS_PAGE_SIZE,
    GOOGLE_FONTS_SPECIMEN_URL,
    GOOGLE_FONTS_TAGS_CSV_URL,
)
from crawler.models import AuthorInfo, DetailItem, InteractionStats, MediaAsset, SearchItem

logger = logging.getLogger("crawler.google_fonts")

_BROWSE_KEYWORDS = {"", "*", "all", "popular", "trending"}
_FONT_FILE_EXTENSIONS = (".ttf", ".otf", ".woff2")


class GoogleFontsCrawler:
    """Crawler specialized for Google Fonts catalog search and font specimen extraction."""

    def __init__(
        self,
        headless: bool = True,
        user_agent: str = DEFAULT_USER_AGENT,
        page_timeout_ms: int = 35000,
    ):
        self.headless = headless
        self.user_agent = user_agent
        self.page_timeout_ms = page_timeout_ms
        self._catalog_cache: Optional[List[Dict[str, Any]]] = None
        self._catalog_by_family: Dict[str, Dict[str, Any]] = {}
        self._tags_cache: Optional[Dict[str, List[Tuple[str, int]]]] = None

    @staticmethod
    def build_search_url(keyword: str) -> str:
        """Build a Google Fonts catalog search URL with normalized whitespace."""
        normalized = re.sub(r"\s+", " ", keyword.strip())
        encoded = quote(normalized, safe="")
        return f"{GOOGLE_FONTS_BASE_URL}/?query={encoded}"

    @staticmethod
    def build_specimen_url(family: str) -> str:
        """Build the Google Fonts specimen page URL for a font family."""
        return f"{GOOGLE_FONTS_SPECIMEN_URL}/{quote_plus(family.strip())}"

    @staticmethod
    def slugify_family(family: str) -> str:
        """Convert a font family name into a stable lowercase slug ID."""
        slug = re.sub(r"[^a-z0-9]+", "-", family.strip().lower()).strip("-")
        return slug or "font"

    @staticmethod
    def _strip_xssi_prefix(raw_text: str) -> str:
        """Strip Google's XSSI protection prefix (`)]}'`) if present."""
        if raw_text.startswith(")]}'"):
            return raw_text.split("\n", 1)[1] if "\n" in raw_text else raw_text[4:]
        return raw_text

    @staticmethod
    def _format_axis_num(val: float) -> str:
        num = float(val)
        return str(int(num)) if num.is_integer() else f"{num:g}"

    @classmethod
    def build_css2_url(
        cls,
        family: str,
        fonts: Optional[Dict[str, Any]] = None,
        axes: Optional[List[Dict[str, Any]]] = None,
    ) -> str:
        """Build a Google Fonts CSS2 stylesheet URL for the given family."""
        encoded_family = quote_plus(family.strip())
        base = f"{GOOGLE_FONTS_CSS2_URL}?family={encoded_family}"

        normal_weights: set[int] = set()
        italic_weights: set[int] = set()
        if isinstance(fonts, dict):
            for key in fonts:
                match = re.fullmatch(r"(\d+)(i?)", str(key).strip())
                if not match:
                    continue
                weight = int(match.group(1))
                if match.group(2) == "i":
                    italic_weights.add(weight)
                else:
                    normal_weights.add(weight)

        sorted_normal = sorted(normal_weights)
        sorted_italic = sorted(italic_weights)

        wght_axis = next(
            (a for a in (axes or []) if isinstance(a, dict) and a.get("tag") == "wght"),
            None,
        )
        if wght_axis and wght_axis.get("min") is not None and wght_axis.get("max") is not None:
            w_min = cls._format_axis_num(wght_axis["min"])
            w_max = cls._format_axis_num(wght_axis["max"])
            range_str = w_min if w_min == w_max else f"{w_min}..{w_max}"
            if sorted_italic:
                return f"{base}:ital,wght@0,{range_str};1,{range_str}&display=swap"
            return f"{base}:wght@{range_str}&display=swap"

        if sorted_normal and sorted_italic:
            pairs = [f"0,{w}" for w in sorted_normal] + [f"1,{w}" for w in sorted_italic]
            return f"{base}:ital,wght@{';'.join(pairs)}&display=swap"

        if sorted_italic:
            pairs = [f"1,{w}" for w in sorted_italic]
            return f"{base}:ital,wght@{';'.join(pairs)}&display=swap"

        if sorted_normal and (len(sorted_normal) > 1 or sorted_normal != [400]):
            return f"{base}:wght@{';'.join(str(w) for w in sorted_normal)}&display=swap"

        return f"{base}&display=swap"

    @staticmethod
    def _clean_html_text(html_text: Optional[str]) -> Optional[str]:
        """Convert an HTML fragment into clean plain text."""
        if not html_text or not isinstance(html_text, str):
            return None
        soup = BeautifulSoup(html_text, "html.parser")
        text = soup.get_text(separator="\n")
        lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
        paragraphs = [line for line in lines if line]
        cleaned = "\n\n".join(paragraphs).strip()
        return cleaned or None

    @staticmethod
    def _format_compact_number(value: int) -> str:
        """Format large integer metrics into compact human-readable strings."""
        if value >= 1_000_000_000:
            return f"{value / 1_000_000_000:.2f}B"
        if value >= 1_000_000:
            return f"{value / 1_000_000:.2f}M"
        if value >= 1_000:
            return f"{value / 1_000:.1f}K"
        return str(value)

    @staticmethod
    def _parse_tags_csv(csv_text: str) -> Dict[str, List[Tuple[str, int]]]:
        """Parse Google Fonts expressive tags CSV into {family: [(tag, score), ...]}."""
        raw_map: Dict[str, Dict[str, int]] = {}
        reader = csv.reader(io.StringIO(csv_text))
        for row in reader:
            if len(row) < 4:
                continue
            family = row[0].strip()
            tag = row[2].strip()
            score_raw = row[3].strip()
            if not family or not tag or tag.startswith("/Quality/") or tag.startswith("wght@"):
                continue
            try:
                score = int(float(score_raw))
            except ValueError:
                continue
            if score < 40:
                continue
            family_tags = raw_map.setdefault(family, {})
            if score > family_tags.get(tag, -1):
                family_tags[tag] = score

        return {
            family: sorted(tag_scores.items(), key=lambda kv: (-kv[1], kv[0]))
            for family, tag_scores in raw_map.items()
        }

    @classmethod
    def score_family(
        cls,
        family_meta: Dict[str, Any],
        keyword: str,
        family_tags: Optional[List[Tuple[str, int]]] = None,
    ) -> float:
        """Compute relevance score for a Google Fonts catalog entry against keyword."""
        query = " ".join(keyword.strip().lower().split())
        if query in _BROWSE_KEYWORDS:
            return 100.0

        family = str(family_meta.get("family") or "").strip()
        if not family:
            return 0.0

        family_lower = family.lower()
        family_words = {w for w in re.split(r"[^a-z0-9]+", family_lower) if w}

        category = str(family_meta.get("category") or "").strip().lower()
        stroke = str(family_meta.get("stroke") or "").strip().lower()
        classifications = [
            str(c).strip().lower() for c in (family_meta.get("classifications") or []) if c
        ]
        cat_fields = [f for f in (category, stroke, *classifications) if f]
        cat_words = {
            w for field in cat_fields for w in re.split(r"[^a-z0-9]+", field) if w
        }

        designers = [
            str(d).strip().lower() for d in (family_meta.get("designers") or []) if d
        ]
        subsets = [
            str(s).strip().lower()
            for s in (family_meta.get("subsets") or [])
            if s and str(s).strip().lower() != "menu"
        ]
        axes = family_meta.get("axes") or []
        color_caps = family_meta.get("colorCapabilities") or []
        tag_entries = family_tags or []

        full_score = 0.0
        if family_lower == query:
            full_score += 1000.0
        elif family_lower.startswith(query):
            full_score += 500.0
        elif query in family_lower:
            full_score += 300.0

        if query in cat_fields:
            full_score += 220.0

        tokens = [t for t in re.split(r"[\s/\-]+", query) if t]
        tokens_total = 0.0
        all_tokens_matched = bool(tokens)

        for tok in tokens:
            tok_score = 0.0
            if tok in family_words or any(w.startswith(tok) for w in family_words):
                tok_score = max(tok_score, 120.0)
            elif tok in family_lower:
                tok_score = max(tok_score, 80.0)

            if tok in cat_fields or tok in cat_words:
                tok_score = max(tok_score, 90.0)

            if any(tok in d for d in designers):
                tok_score = max(tok_score, 80.0)

            if any(tok == s or tok in s.split("-") for s in subsets):
                tok_score = max(tok_score, 70.0)

            if tok == "variable" and axes:
                tok_score = max(tok_score, 85.0)

            if tok == "color" and color_caps:
                tok_score = max(tok_score, 85.0)

            for tag_str, tag_weight in tag_entries:
                tag_parts = [p for p in re.split(r"[^a-z0-9]+", tag_str.lower()) if p]
                tag_leaf = tag_str.split("/")[-1].strip().lower()
                if tok == tag_leaf or tok in tag_parts:
                    tok_score = max(tok_score, 50.0 + tag_weight * 0.5)

            if tok_score == 0.0:
                all_tokens_matched = False
            else:
                tokens_total += tok_score

        if not all_tokens_matched and full_score == 0.0:
            return 0.0

        return full_score + (tokens_total if all_tokens_matched else 0.0)

    @classmethod
    def filter_catalog(
        cls,
        families: List[Dict[str, Any]],
        keyword: str,
        max_pages: int = 1,
        tags_by_family: Optional[Dict[str, List[Tuple[str, int]]]] = None,
    ) -> List[SearchItem]:
        """Score, sort, and paginate Google Fonts catalog metadata into SearchItems."""
        query = " ".join(keyword.strip().lower().split())
        tags_lookup = tags_by_family or {}
        scored: List[Tuple[float, int, str, Dict[str, Any]]] = []

        for meta in families:
            family = str(meta.get("family") or "").strip()
            if not family:
                continue
            rel = cls.score_family(meta, keyword, family_tags=tags_lookup.get(family))
            if rel <= 0:
                continue
            rank_key = (
                meta.get("trending") if query == "trending" else meta.get("popularity")
            )
            sort_rank = int(rank_key) if isinstance(rank_key, (int, float)) else 999999
            scored.append((rel, sort_rank, family.lower(), meta))

        scored.sort(key=lambda entry: (-entry[0], entry[1], entry[2]))

        limit = max(1, max_pages) * GOOGLE_FONTS_PAGE_SIZE
        results: List[SearchItem] = []
        for idx, (_, _, _, meta) in enumerate(scored[:limit], start=1):
            family = str(meta["family"]).strip()
            designers = [str(d).strip() for d in (meta.get("designers") or []) if d]
            author = AuthorInfo(name=", ".join(designers)) if designers else None
            popularity = meta.get("popularity")
            stats = (
                InteractionStats(views=f"Rank #{popularity}")
                if isinstance(popularity, (int, float)) and popularity > 0
                else None
            )
            results.append(
                SearchItem(
                    platform="google_fonts",
                    id=cls.slugify_family(family),
                    title=family,
                    url=cls.build_specimen_url(family),
                    preview_image=None,
                    author=author,
                    stats=stats,
                    rank=idx,
                )
            )
        return results

    @staticmethod
    def _extract_designer_authors(
        detail_data: Dict[str, Any],
        catalog_meta: Dict[str, Any],
        fallback_author: Optional[AuthorInfo],
    ) -> List[AuthorInfo]:
        """Build AuthorInfo entries from specimen designers or catalog fallback."""
        authors: List[AuthorInfo] = []
        raw_designers = detail_data.get("designers") or []
        if isinstance(raw_designers, list):
            for entry in raw_designers:
                if isinstance(entry, dict):
                    name = str(entry.get("name") or "").strip()
                    if not name:
                        continue
                    raw_bio = entry.get("bio")
                    bio = GoogleFontsCrawler._clean_html_text(raw_bio)
                    profile_url = None
                    if isinstance(raw_bio, str):
                        link_match = re.search(r'href="(https?://[^"]+)"', raw_bio)
                        if link_match:
                            profile_url = link_match.group(1)
                    avatar_url = entry.get("imageUrl") or None
                    authors.append(
                        AuthorInfo(
                            name=name,
                            profile_url=profile_url,
                            avatar_url=avatar_url,
                            bio=bio,
                        )
                    )
                elif isinstance(entry, str) and entry.strip():
                    authors.append(AuthorInfo(name=entry.strip()))

        if not authors and catalog_meta.get("designers"):
            for d in catalog_meta.get("designers") or []:
                if isinstance(d, str) and d.strip():
                    authors.append(AuthorInfo(name=d.strip()))

        if not authors and fallback_author and fallback_author.name:
            authors.append(fallback_author)

        return authors

    @classmethod
    def parse_detail_data(
        cls,
        search_item: SearchItem,
        detail_data: Optional[Dict[str, Any]],
        download_data: Optional[Dict[str, Any]] = None,
        catalog_meta: Optional[Dict[str, Any]] = None,
        family_tags: Optional[List[Tuple[str, int]]] = None,
    ) -> DetailItem:
        """Assemble a DetailItem from Google Fonts specimen metadata and download manifest."""
        detail = detail_data if isinstance(detail_data, dict) else {}
        cat = catalog_meta if isinstance(catalog_meta, dict) else {}

        family = str(detail.get("family") or cat.get("family") or search_item.title).strip()
        specimen_url = search_item.url or cls.build_specimen_url(family)
        description = cls._clean_html_text(detail.get("description"))

        authors = cls._extract_designer_authors(detail, cat, search_item.author)

        # Font file media assets from /download/list manifest
        manifest = (download_data or {}).get("manifest", {}) if isinstance(download_data, dict) else {}
        raw_refs = manifest.get("fileRefs") or []
        valid_refs = [
            r
            for r in raw_refs
            if isinstance(r, dict)
            and r.get("url")
            and str(r.get("filename") or "").lower().endswith(_FONT_FILE_EXTENSIONS)
        ]
        variable_refs = [
            r for r in valid_refs if not str(r.get("filename") or "").startswith("static/")
        ]
        selected_refs = variable_refs or valid_refs

        media: List[MediaAsset] = []
        seen_urls = set()
        for ref in selected_refs:
            url = str(ref["url"]).strip()
            if url in seen_urls:
                continue
            seen_urls.add(url)
            fname = Path(str(ref.get("filename") or "font.ttf")).name
            media.append(MediaAsset(type="font", url=url, alt_text=fname))

        axes = detail.get("axes") or cat.get("axes") or []
        fonts_map = detail.get("fonts") or cat.get("fonts") or {}
        category = detail.get("category") or cat.get("category")
        stroke = detail.get("stroke") or cat.get("stroke")
        classifications = detail.get("classifications") or cat.get("classifications") or []

        raw_subsets = sorted(
            {
                str(s).strip()
                for s in (
                    list((detail.get("coverage") or {}).keys())
                    or list(cat.get("subsets") or [])
                )
                if s and str(s).strip().lower() != "menu"
            }
        )

        # Tags
        tags: List[str] = []
        seen_tags = set()

        def _add_tag(val: Optional[str]) -> None:
            if not val or not isinstance(val, str):
                return
            clean = val.strip()
            if clean and clean.lower() not in seen_tags:
                seen_tags.add(clean.lower())
                tags.append(clean)

        _add_tag(category)
        if stroke and str(stroke).strip().lower() != str(category or "").strip().lower():
            _add_tag(stroke)
        for c in classifications:
            _add_tag(str(c))
        if axes:
            _add_tag("Variable Font")
        for s in raw_subsets:
            _add_tag(s)
        expressive_tags = [
            tag_str.split("/")[-1].strip()
            for tag_str, _ in (family_tags or [])[:10]
            if tag_str.split("/")[-1].strip()
        ]
        for et in expressive_tags:
            _add_tag(et)

        # Tools / technical badges
        tools: List[str] = ["Variable Font" if axes else "Static Font"]
        for ax in axes:
            if isinstance(ax, dict) and ax.get("tag"):
                a_min = ax.get("min")
                a_max = ax.get("max")
                if a_min is not None and a_max is not None:
                    tools.append(
                        f"Axis: {ax['tag']} ({cls._format_axis_num(a_min)}..{cls._format_axis_num(a_max)})"
                    )
                else:
                    tools.append(f"Axis: {ax['tag']}")
        lic = detail.get("license")
        if lic:
            tools.append(f"License: {str(lic).upper()}")

        # Stats
        stats = search_item.stats
        raw_stats = detail.get("stats")
        if isinstance(raw_stats, dict):
            req_map = raw_stats.get("requests")
            integrations = raw_stats.get("integrations_count")
            parts: List[str] = []
            if isinstance(req_map, dict) and req_map:
                latest_date = max(req_map.keys())
                latest_val = req_map.get(latest_date)
                if isinstance(latest_val, (int, float)):
                    parts.append(f"{cls._format_compact_number(int(latest_val))} req/day")
            if isinstance(integrations, (int, float)) and integrations > 0:
                parts.append(f"{cls._format_compact_number(int(integrations))} sites")
            if parts:
                stats = InteractionStats(views=" · ".join(parts))

        published_date = cat.get("dateAdded") or detail.get("lastModified") or cat.get("lastModified")

        styles = sorted(str(k) for k in fonts_map.keys()) if isinstance(fonts_map, dict) else []
        weights = sorted(
            {
                re.sub(r"i$", "", s)
                for s in styles
                if re.fullmatch(r"\d+i?", s)
            },
            key=lambda w: int(w),
        )

        css2_url = cls.build_css2_url(family, fonts=fonts_map, axes=axes)
        download_list_url = f"{GOOGLE_FONTS_DOWNLOAD_LIST_URL}?family={quote(family, safe='')}"

        languages = detail.get("languages") or cat.get("languages") or []
        raw_metadata: Dict[str, Any] = {
            "family": family,
            "category": category,
            "stroke": stroke,
            "classifications": classifications,
            "license": lic,
            "is_open_source": detail.get("isOpenSource", cat.get("isOpenSource")),
            "is_variable": bool(axes),
            "axes": axes,
            "weights": weights,
            "styles": styles,
            "subsets": raw_subsets,
            "languages_count": len(languages),
            "popularity_rank": cat.get("popularity"),
            "trending_rank": cat.get("trending"),
            "date_added": cat.get("dateAdded"),
            "last_modified": detail.get("lastModified") or cat.get("lastModified"),
            "size_bytes": detail.get("size") or cat.get("size"),
            "minisite_url": detail.get("minisiteUrl"),
            "css2_url": css2_url,
            "specimen_url": specimen_url,
            "download_zip_name": (download_data or {}).get("zipName") if isinstance(download_data, dict) else None,
            "download_list_url": download_list_url,
            "font_files": [
                {"filename": str(r.get("filename") or ""), "url": str(r.get("url") or "")}
                for r in valid_refs
            ],
            "expressive_tags": [
                {"tag": tag_str, "score": score} for tag_str, score in (family_tags or [])[:15]
            ],
        }

        return DetailItem(
            platform="google_fonts",
            id=search_item.id or cls.slugify_family(family),
            title=family,
            url=specimen_url,
            description=description,
            authors=authors,
            media=media,
            tags=tags,
            tools=tools,
            stats=stats,
            published_date=published_date,
            raw_metadata=raw_metadata,
        )

    async def _fetch_text(
        self,
        session: aiohttp.ClientSession,
        url: str,
        timeout_seconds: Optional[float] = None,
        max_retries: int = 3,
    ) -> Optional[str]:
        """Fetch text over HTTP with retries and exponential backoff."""
        timeout_sec = timeout_seconds or max(10.0, self.page_timeout_ms / 1000.0)
        headers = {"User-Agent": self.user_agent}
        for attempt in range(1, max_retries + 1):
            try:
                async with session.get(
                    url,
                    headers=headers,
                    timeout=aiohttp.ClientTimeout(total=timeout_sec),
                ) as resp:
                    if resp.status == 200:
                        return await resp.text(encoding="utf-8", errors="replace")
                    if resp.status in (429, 500, 502, 503, 504) and attempt < max_retries:
                        wait_time = 1.5 * attempt
                        logger.warning(
                            f"[GoogleFonts] HTTP {resp.status} for {url}; retrying in {wait_time}s..."
                        )
                        await asyncio.sleep(wait_time)
                        continue
                    logger.warning(f"[GoogleFonts] HTTP {resp.status} for {url}")
                    return None
            except Exception as e:
                if attempt < max_retries:
                    wait_time = 1.5 * attempt
                    logger.warning(
                        f"[GoogleFonts] Request error on {url} (attempt {attempt}/{max_retries}): {e}"
                    )
                    await asyncio.sleep(wait_time)
                    continue
                logger.warning(f"[GoogleFonts] Failed to fetch {url}: {e}")
        return None

    async def _fetch_json(
        self,
        session: aiohttp.ClientSession,
        url: str,
    ) -> Optional[Dict[str, Any]]:
        """Fetch and parse a Google Fonts JSON response (handling optional XSSI prefix)."""
        raw = await self._fetch_text(session, url)
        if not raw:
            return None
        try:
            cleaned = self._strip_xssi_prefix(raw)
            parsed = json.loads(cleaned)
            return parsed if isinstance(parsed, dict) else None
        except Exception as e:
            logger.warning(f"[GoogleFonts] Failed to parse JSON from {url}: {e}")
            return None

    async def _load_catalog(self, session: aiohttp.ClientSession) -> List[Dict[str, Any]]:
        """Load and cache the full Google Fonts catalog metadata."""
        if self._catalog_cache is not None:
            return self._catalog_cache

        data = await self._fetch_json(session, GOOGLE_FONTS_METADATA_URL)
        families = data.get("familyMetadataList", []) if isinstance(data, dict) else []
        if not isinstance(families, list):
            families = []

        self._catalog_cache = families
        self._catalog_by_family = {
            str(item.get("family")).strip(): item
            for item in families
            if isinstance(item, dict) and item.get("family")
        }
        return self._catalog_cache

    async def _load_tags(
        self,
        session: aiohttp.ClientSession,
    ) -> Dict[str, List[Tuple[str, int]]]:
        """Best-effort load and cache of Google Fonts expressive tags."""
        if self._tags_cache is not None:
            return self._tags_cache

        raw_csv = await self._fetch_text(
            session,
            GOOGLE_FONTS_TAGS_CSV_URL,
            timeout_seconds=8.0,
            max_retries=1,
        )
        self._tags_cache = self._parse_tags_csv(raw_csv) if raw_csv else {}
        return self._tags_cache

    async def search(self, keyword: str, max_pages: int = 1) -> List[SearchItem]:
        """Search Google Fonts catalog for a keyword."""
        search_url = self.build_search_url(keyword)
        logger.info(f"[GoogleFonts] Searching for '{keyword}' ({max_pages} page(s)) -> {search_url}")

        async with aiohttp.ClientSession() as session:
            families, tags_by_family = await asyncio.gather(
                self._load_catalog(session),
                self._load_tags(session),
            )

        items = self.filter_catalog(
            families=families,
            keyword=keyword,
            max_pages=max_pages,
            tags_by_family=tags_by_family,
        )
        logger.info(f"[GoogleFonts] Total search items matched: {len(items)}")
        return items

    async def crawl_details(
        self,
        search_items: List[SearchItem],
        limit: int = 10,
        concurrency: int = 3,
    ) -> List[DetailItem]:
        """Fetch full specimen metadata and font file manifests for search items."""
        target_items = search_items[:limit] if limit > 0 else search_items
        if not target_items:
            return []

        logger.info(
            f"[GoogleFonts] Crawling {len(target_items)} font specimen(s) (concurrency: {concurrency})..."
        )

        semaphore = asyncio.Semaphore(concurrency)
        async with aiohttp.ClientSession() as session:
            if self._catalog_cache is None:
                await self._load_catalog(session)

            async def _crawl_single(item: SearchItem) -> DetailItem:
                family = item.title
                encoded = quote(family, safe="")
                detail_url = f"{GOOGLE_FONTS_METADATA_URL}/{encoded}"
                download_url = f"{GOOGLE_FONTS_DOWNLOAD_LIST_URL}?family={encoded}"

                async with semaphore:
                    try:
                        logger.info(f"[GoogleFonts] Fetching specimen: {family} ({item.url})")
                        detail_data, download_data = await asyncio.gather(
                            self._fetch_json(session, detail_url),
                            self._fetch_json(session, download_url),
                        )
                        return self.parse_detail_data(
                            search_item=item,
                            detail_data=detail_data,
                            download_data=download_data,
                            catalog_meta=self._catalog_by_family.get(family),
                            family_tags=(self._tags_cache or {}).get(family),
                        )
                    except Exception as e:
                        logger.error(f"[GoogleFonts] Error crawling specimen '{family}': {e}")
                        return self.parse_detail_data(
                            search_item=item,
                            detail_data=None,
                            download_data=None,
                            catalog_meta=self._catalog_by_family.get(family),
                            family_tags=(self._tags_cache or {}).get(family),
                        )

            results = await asyncio.gather(*(_crawl_single(it) for it in target_items))

        logger.info(f"[GoogleFonts] Successfully crawled {len(results)} detail items")
        return list(results)
