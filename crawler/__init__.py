"""
DesignKit Crawler Package
A high-performance crawler for Behance, Dribbble, Pinterest, Google Fonts, and Mobbin.
"""

from crawler.models import SearchItem, DetailItem, CrawlResult
from crawler.dribbble import DribbbleCrawler
from crawler.behance import BehanceCrawler
from crawler.pinterest import PinterestCrawler
from crawler.google_fonts import GoogleFontsCrawler
from crawler.mobbin import MobbinCrawler
from crawler.orchestrator import DesignCrawlerManager

__all__ = [
    "SearchItem",
    "DetailItem",
    "CrawlResult",
    "DribbbleCrawler",
    "BehanceCrawler",
    "PinterestCrawler",
    "GoogleFontsCrawler",
    "MobbinCrawler",
    "DesignCrawlerManager",
]
