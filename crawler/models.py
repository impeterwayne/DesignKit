"""
Data models and schemas for scraped search and detail items.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class AuthorInfo(BaseModel):
    """Author or creator information."""
    name: str = ""
    username: Optional[str] = None
    profile_url: Optional[str] = None
    avatar_url: Optional[str] = None
    bio: Optional[str] = None
    location: Optional[str] = None


class MediaAsset(BaseModel):
    """Media asset (high-res image, gif, video)."""
    type: str = "image"  # "image", "gif", "video"
    url: str
    local_path: Optional[str] = None
    alt_text: Optional[str] = None
    dimensions: Optional[str] = None


class InteractionStats(BaseModel):
    """Engagement metrics and stats."""
    views: Optional[str] = None
    likes: Optional[str] = None
    saves: Optional[str] = None
    comments: Optional[str] = None


class SearchItem(BaseModel):
    """Summary item extracted from search results page."""
    platform: str  # "dribbble", "behance", "pinterest", "google_fonts", or "mobbin"
    id: str
    title: str
    url: str
    preview_image: Optional[str] = None
    author: Optional[AuthorInfo] = None
    stats: Optional[InteractionStats] = None
    rank: int = 0
    scraped_at: datetime = Field(default_factory=datetime.utcnow)


class DetailItem(BaseModel):
    """Full detail item extracted from project / shot page."""
    platform: str  # "dribbble", "behance", "pinterest", "google_fonts", or "mobbin"
    id: str
    title: str
    url: str
    description: Optional[str] = None
    authors: List[AuthorInfo] = Field(default_factory=list)
    team: Optional[AuthorInfo] = None
    media: List[MediaAsset] = Field(default_factory=list)
    tags: List[str] = Field(default_factory=list)
    tools: List[str] = Field(default_factory=list)
    colors: Optional[Dict[str, Any]] = None
    stats: Optional[InteractionStats] = None
    published_date: Optional[str] = None
    json_ld: Optional[Dict[str, Any]] = None
    raw_metadata: Dict[str, Any] = Field(default_factory=dict)
    scraped_at: datetime = Field(default_factory=datetime.utcnow)


class PlatformCrawlResult(BaseModel):
    """Result summary for a single platform."""
    platform: str
    keyword: str
    search_items_count: int = 0
    detail_items_count: int = 0
    search_items: List[SearchItem] = Field(default_factory=list)
    detail_items: List[DetailItem] = Field(default_factory=list)
    errors: List[str] = Field(default_factory=list)
    duration_seconds: float = 0.0


class CrawlResult(BaseModel):
    """Aggregated crawl result across platforms."""
    keyword: str
    crawled_at: datetime = Field(default_factory=datetime.utcnow)
    total_search_items: int = 0
    total_detail_items: int = 0
    platforms: Dict[str, PlatformCrawlResult] = Field(default_factory=dict)
    duration_seconds: float = 0.0
