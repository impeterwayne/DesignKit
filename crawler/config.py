"""
Configuration module for the crawler.
Defines platform URLs, default paths, browser settings, and crawl parameters.
"""

from pathlib import Path
from typing import Optional
from pydantic import BaseModel, Field


# Base paths
ROOT_DIR = Path(__file__).resolve().parent.parent
COOKIES_DIR = ROOT_DIR / "cookies"
OUTPUT_DIR = ROOT_DIR / "output"

DRIBBLE_COOKIES_PATH = COOKIES_DIR / "dribbble.json"
BEHANCE_COOKIES_PATH = COOKIES_DIR / "benhance.json"
PINTEREST_COOKIES_PATH = COOKIES_DIR / "pinterest.json"
MOBBIN_COOKIES_PATH = COOKIES_DIR / "mobbin.json"

# Platform configuration constants
DRIBBLE_BASE_URL = "https://dribbble.com"
DRIBBLE_SEARCH_URL = "https://dribbble.com/search"

BEHANCE_BASE_URL = "https://www.behance.net"
BEHANCE_SEARCH_URL = "https://www.behance.net/search/projects"

PINTEREST_BASE_URL = "https://www.pinterest.com"
PINTEREST_SEARCH_URL = "https://www.pinterest.com/search/pins/"

MOBBIN_BASE_URL = "https://mobbin.com"
MOBBIN_SEARCH_URL = "https://mobbin.com/search/apps/ios"

GOOGLE_FONTS_BASE_URL = "https://fonts.google.com"
GOOGLE_FONTS_METADATA_URL = "https://fonts.google.com/metadata/fonts"
GOOGLE_FONTS_SPECIMEN_URL = "https://fonts.google.com/specimen"
GOOGLE_FONTS_DOWNLOAD_LIST_URL = "https://fonts.google.com/download/list"
GOOGLE_FONTS_CSS2_URL = "https://fonts.googleapis.com/css2"
GOOGLE_FONTS_TAGS_CSV_URL = "https://raw.githubusercontent.com/google/fonts/main/tags/all/families.csv"
GOOGLE_FONTS_PAGE_SIZE = 24

SUPPORTED_PLATFORMS = ("dribbble", "behance", "pinterest", "google_fonts", "mobbin")
PLATFORM_ALIASES = {
    "google_fonts": "google_fonts",
    "google-fonts": "google_fonts",
    "googlefonts": "google_fonts",
    "ggfont": "google_fonts",
    "ggfonts": "google_fonts",
    "gg_font": "google_fonts",
    "gg-font": "google_fonts",
    "gfonts": "google_fonts",
    "mobbin": "mobbin",
    "mobb": "mobbin",
}


def normalize_platform(platform: str) -> str:
    """Normalize a platform name or alias (e.g. 'ggfont' -> 'google_fonts')."""
    cleaned = platform.strip().lower()
    return PLATFORM_ALIASES.get(cleaned, cleaned)

# Default browser & request settings
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)

DEFAULT_VIEWPORT = {
    "width": 1920,
    "height": 1080
}

DEFAULT_DETAIL_LIMIT = 10
PINTEREST_DEFAULT_DETAIL_LIMIT = 50
MOBBIN_DEFAULT_DETAIL_LIMIT = 20


class CrawlerConfig(BaseModel):
    """Configuration settings for crawl runs."""
    keyword: str = Field(default="neubrutalism", description="Target search keyword")
    platform: str = Field(
        default="all",
        description="Target platform: 'all', 'dribbble', 'behance', 'pinterest', 'google_fonts', or 'mobbin'",
    )
    max_search_pages: int = Field(default=1, ge=1, description="Number of search result pages to fetch")
    detail_limit: Optional[int] = Field(
        default=None,
        ge=0,
        description="Max detail pages to crawl per platform (0 = search only; defaults to 10 for Dribbble/Behance, 50 for Pinterest)",
    )
    headless: bool = Field(default=True, description="Run browser in headless mode")
    concurrency: int = Field(default=3, ge=1, le=10, description="Max concurrent detail page workers")
    download_images: bool = Field(default=False, description="Whether to download media files locally")
    output_dir: Path = Field(default=OUTPUT_DIR, description="Directory to store extracted data and media")
    page_timeout_ms: int = Field(default=35000, description="Timeout for page loading in ms")
    request_delay_seconds: float = Field(default=1.0, description="Delay between requests to avoid rate limits")

    def get_detail_limit(self, platform: str) -> int:
        """Resolve effective detail limit for a platform."""
        if self.detail_limit is not None:
            return self.detail_limit
        if platform.lower() == "pinterest":
            return PINTEREST_DEFAULT_DETAIL_LIMIT
        if platform.lower() == "mobbin":
            return MOBBIN_DEFAULT_DETAIL_LIMIT
        return DEFAULT_DETAIL_LIMIT
