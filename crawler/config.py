"""
Configuration module for the crawler.
Defines platform URLs, default paths, browser settings, and crawl parameters.
"""

from pathlib import Path
from pydantic import BaseModel, Field


# Base paths
ROOT_DIR = Path(__file__).resolve().parent.parent
COOKIES_DIR = ROOT_DIR / "cookies"
OUTPUT_DIR = ROOT_DIR / "output"

DRIBBLE_COOKIES_PATH = COOKIES_DIR / "dribbble.json"
BEHANCE_COOKIES_PATH = COOKIES_DIR / "benhance.json"

# Platform configuration constants
DRIBBLE_BASE_URL = "https://dribbble.com"
DRIBBLE_SEARCH_URL = "https://dribbble.com/search"

BEHANCE_BASE_URL = "https://www.behance.net"
BEHANCE_SEARCH_URL = "https://www.behance.net/search/projects"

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


class CrawlerConfig(BaseModel):
    """Configuration settings for crawl runs."""
    keyword: str = Field(default="neubrutalism", description="Target search keyword")
    platform: str = Field(default="all", description="Target platform: 'all', 'dribbble', or 'behance'")
    max_search_pages: int = Field(default=1, ge=1, description="Number of search result pages to fetch")
    detail_limit: int = Field(default=10, ge=0, description="Max detail pages to crawl per platform (0 = search only)")
    headless: bool = Field(default=True, description="Run browser in headless mode")
    concurrency: int = Field(default=3, ge=1, le=10, description="Max concurrent detail page workers")
    download_images: bool = Field(default=False, description="Whether to download media files locally")
    output_dir: Path = Field(default=OUTPUT_DIR, description="Directory to store extracted data and media")
    page_timeout_ms: int = Field(default=35000, description="Timeout for page loading in ms")
    request_delay_seconds: float = Field(default=1.0, description="Delay between requests to avoid rate limits")
