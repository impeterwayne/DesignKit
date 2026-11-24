"""Unit tests for multi-word keyword whitespace handling across crawler and CLI."""

import copy
import importlib
import json
import sys
import tempfile
import types
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


def _is_module_available(name: str) -> bool:
    if name in sys.modules:
        return True
    try:
        importlib.import_module(name)
        return True
    except ImportError:
        return False


def _install_missing_third_party_stubs() -> None:
    """Install lightweight sys.modules stubs only for missing third-party packages."""
    if not _is_module_available("crawl4ai"):
        crawl4ai_mod = types.ModuleType("crawl4ai")

        class _DummyCrawl4AI:
            def __init__(self, *args, **kwargs):
                pass

        crawl4ai_mod.AsyncWebCrawler = _DummyCrawl4AI
        crawl4ai_mod.BrowserConfig = _DummyCrawl4AI
        crawl4ai_mod.CrawlerRunConfig = _DummyCrawl4AI
        sys.modules["crawl4ai"] = crawl4ai_mod

    if not _is_module_available("bs4"):
        bs4_mod = types.ModuleType("bs4")

        class _DummyBeautifulSoup:
            def __init__(self, *args, **kwargs):
                pass

        bs4_mod.BeautifulSoup = _DummyBeautifulSoup
        sys.modules["bs4"] = bs4_mod

    if not _is_module_available("aiohttp"):
        aiohttp_mod = types.ModuleType("aiohttp")

        class _DummyAiohttp:
            def __init__(self, *args, **kwargs):
                pass

        aiohttp_mod.ClientSession = _DummyAiohttp
        aiohttp_mod.ClientTimeout = _DummyAiohttp
        sys.modules["aiohttp"] = aiohttp_mod

    if not _is_module_available("pydantic"):
        pydantic_mod = types.ModuleType("pydantic")
        _missing = object()

        class _FieldInfo:
            def __init__(self, default=_missing, default_factory=None):
                self.default = default
                self.default_factory = default_factory

        def _field(default=_missing, *, default_factory=None, **kwargs):
            return _FieldInfo(default=default, default_factory=default_factory)

        class _BaseModel:
            def __init__(self, **kwargs):
                fields: dict[str, object] = {}
                for cls in reversed(type(self).__mro__):
                    if cls in (_BaseModel, object):
                        continue
                    for name in getattr(cls, "__annotations__", {}):
                        fields[name] = getattr(cls, name, _missing)

                for name, default_val in fields.items():
                    if name in kwargs:
                        value = kwargs[name]
                    elif isinstance(default_val, _FieldInfo):
                        if default_val.default_factory is not None:
                            value = default_val.default_factory()
                        elif default_val.default is not _missing:
                            value = copy.deepcopy(default_val.default)
                        else:
                            raise TypeError(f"Missing required field: {name}")
                    elif default_val is not _missing:
                        value = copy.deepcopy(default_val)
                    else:
                        raise TypeError(f"Missing required field: {name}")
                    setattr(self, name, value)

                for extra_key, extra_val in kwargs.items():
                    if extra_key not in fields:
                        setattr(self, extra_key, extra_val)

            @classmethod
            def _serialize_value(cls, value, mode: str):
                if hasattr(value, "model_dump"):
                    return value.model_dump(mode=mode)
                if isinstance(value, list):
                    return [cls._serialize_value(item, mode) for item in value]
                if isinstance(value, dict):
                    return {k: cls._serialize_value(v, mode) for k, v in value.items()}
                if mode == "json":
                    if isinstance(value, datetime):
                        return value.isoformat()
                    if isinstance(value, Path):
                        return str(value)
                return value

            def model_dump(self, mode: str = "python"):
                return {
                    key: self._serialize_value(val, mode)
                    for key, val in self.__dict__.items()
                }

        pydantic_mod.BaseModel = _BaseModel
        pydantic_mod.Field = _field
        sys.modules["pydantic"] = pydantic_mod

    if not _is_module_available("rich"):
        rich_mod = types.ModuleType("rich")
        rich_mod.__path__ = []
        sys.modules["rich"] = rich_mod

    if not _is_module_available("rich.console"):
        rich_console_mod = types.ModuleType("rich.console")

        class _DummyConsole:
            def print(self, *args, **kwargs):
                pass

        rich_console_mod.Console = _DummyConsole
        sys.modules["rich.console"] = rich_console_mod
        sys.modules["rich"].console = rich_console_mod

    if not _is_module_available("rich.panel"):
        rich_panel_mod = types.ModuleType("rich.panel")

        class _DummyPanel:
            @classmethod
            def fit(cls, *args, **kwargs):
                return cls()

        rich_panel_mod.Panel = _DummyPanel
        sys.modules["rich.panel"] = rich_panel_mod
        sys.modules["rich"].panel = rich_panel_mod

    if not _is_module_available("rich.table"):
        rich_table_mod = types.ModuleType("rich.table")

        class _DummyTable:
            def __init__(self, *args, **kwargs):
                pass

            def add_column(self, *args, **kwargs):
                pass

            def add_row(self, *args, **kwargs):
                pass

        rich_table_mod.Table = _DummyTable
        sys.modules["rich.table"] = rich_table_mod
        sys.modules["rich"].table = rich_table_mod


_install_missing_third_party_stubs()

import main  # noqa: E402
from crawler.behance import BehanceCrawler  # noqa: E402
from crawler.config import (  # noqa: E402
    BEHANCE_SEARCH_URL,
    DEFAULT_DETAIL_LIMIT,
    DRIBBLE_SEARCH_URL,
    PINTEREST_DEFAULT_DETAIL_LIMIT,
    PINTEREST_SEARCH_URL,
    CrawlerConfig,
)
from crawler.dribbble import DribbbleCrawler  # noqa: E402
from crawler.markdown_generator import (  # noqa: E402
    export_markdown_files,
    generate_master_index_markdown,
)
from crawler.models import AuthorInfo, DetailItem, InteractionStats, MediaAsset, SearchItem  # noqa: E402
from crawler.orchestrator import DesignCrawlerManager  # noqa: E402
from crawler.pinterest import PinterestCrawler  # noqa: E402


class TestDribbbleSearchUrl(unittest.TestCase):
    def test_single_word(self):
        self.assertEqual(
            DribbbleCrawler.build_search_url("neubrutalism"),
            f"{DRIBBLE_SEARCH_URL}/neubrutalism",
        )

    def test_spaces_normalized_to_hyphens(self):
        self.assertEqual(
            DribbbleCrawler.build_search_url("mobile ui"),
            f"{DRIBBLE_SEARCH_URL}/mobile-ui",
        )

    def test_multiple_and_surrounding_spaces(self):
        self.assertEqual(
            DribbbleCrawler.build_search_url("  dark   mode  "),
            f"{DRIBBLE_SEARCH_URL}/dark-mode",
        )

    def test_hyphenated_keywords(self):
        self.assertEqual(
            DribbbleCrawler.build_search_url("ui - ux"),
            f"{DRIBBLE_SEARCH_URL}/ui-ux",
        )
        self.assertEqual(
            DribbbleCrawler.build_search_url("mobile-ui"),
            f"{DRIBBLE_SEARCH_URL}/mobile-ui",
        )

    def test_slashes_and_special_chars(self):
        self.assertEqual(
            DribbbleCrawler.build_search_url("ui/ux design"),
            f"{DRIBBLE_SEARCH_URL}/ui%2Fux-design",
        )

    def test_pagination(self):
        self.assertEqual(
            DribbbleCrawler.build_search_url("mobile ui", page=1),
            f"{DRIBBLE_SEARCH_URL}/mobile-ui",
        )
        self.assertEqual(
            DribbbleCrawler.build_search_url("mobile ui", page=2),
            f"{DRIBBLE_SEARCH_URL}/mobile-ui?page=2",
        )


class TestBehanceSearchUrl(unittest.TestCase):
    def test_single_word(self):
        self.assertEqual(
            BehanceCrawler.build_search_url("neubrutalism"),
            f"{BEHANCE_SEARCH_URL}/neubrutalism",
        )

    def test_spaces_percent_encoded(self):
        self.assertEqual(
            BehanceCrawler.build_search_url("mobile ui"),
            f"{BEHANCE_SEARCH_URL}/mobile%20ui",
        )

    def test_multiple_and_surrounding_spaces(self):
        self.assertEqual(
            BehanceCrawler.build_search_url("  dark   mode  "),
            f"{BEHANCE_SEARCH_URL}/dark%20mode",
        )

    def test_slashes_and_special_chars(self):
        self.assertEqual(
            BehanceCrawler.build_search_url("ui/ux design"),
            f"{BEHANCE_SEARCH_URL}/ui%2Fux%20design",
        )


class TestPinterestSearchUrl(unittest.TestCase):
    def test_single_word(self):
        self.assertEqual(
            PinterestCrawler.build_search_url("neubrutalism"),
            f"{PINTEREST_SEARCH_URL}?q=neubrutalism",
        )

    def test_spaces_percent_encoded(self):
        self.assertEqual(
            PinterestCrawler.build_search_url("mobile ui"),
            f"{PINTEREST_SEARCH_URL}?q=mobile%20ui",
        )

    def test_multiple_and_surrounding_spaces(self):
        self.assertEqual(
            PinterestCrawler.build_search_url("  dark   mode  "),
            f"{PINTEREST_SEARCH_URL}?q=dark%20mode",
        )

    def test_slashes_and_special_chars(self):
        self.assertEqual(
            PinterestCrawler.build_search_url("ui/ux design"),
            f"{PINTEREST_SEARCH_URL}?q=ui%2Fux%20design",
        )


class TestCrawlerSearchUsesBuiltUrl(unittest.IsolatedAsyncioTestCase):
    async def test_dribbble_search_uses_build_search_url(self):
        captured_urls: list[str] = []

        class _FakeCrawler:
            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return False

            async def arun(self, url, config=None):
                captured_urls.append(url)
                return SimpleNamespace(success=True, html="", error_message=None)

        with (
            patch("crawler.dribbble.load_cookies", return_value=[]),
            patch("crawler.dribbble.AsyncWebCrawler", return_value=_FakeCrawler()),
            patch.object(DribbbleCrawler, "parse_search_html", return_value=[]),
        ):
            crawler = DribbbleCrawler()
            await crawler.search("mobile ui", max_pages=2)

        self.assertEqual(
            captured_urls,
            [
                f"{DRIBBLE_SEARCH_URL}/mobile-ui",
                f"{DRIBBLE_SEARCH_URL}/mobile-ui?page=2",
            ],
        )

    async def test_behance_search_uses_build_search_url(self):
        captured_urls: list[str] = []

        class _FakeCrawler:
            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return False

            async def arun(self, url, config=None):
                captured_urls.append(url)
                return SimpleNamespace(success=True, html="", error_message=None)

        with (
            patch("crawler.behance.load_cookies", return_value=[]),
            patch("crawler.behance.AsyncWebCrawler", return_value=_FakeCrawler()),
            patch.object(BehanceCrawler, "parse_search_html", return_value=[]),
        ):
            crawler = BehanceCrawler()
            await crawler.search("mobile ui")

        self.assertEqual(
            captured_urls,
            [f"{BEHANCE_SEARCH_URL}/mobile%20ui"],
        )

    async def test_pinterest_search_uses_build_search_url(self):
        captured_urls: list[str] = []

        class _FakeCrawler:
            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return False

            async def arun(self, url, config=None):
                captured_urls.append(url)
                return SimpleNamespace(success=True, html="", error_message=None)

        with (
            patch("crawler.pinterest.load_cookies", return_value=[]),
            patch("crawler.pinterest.AsyncWebCrawler", return_value=_FakeCrawler()),
            patch.object(PinterestCrawler, "parse_search_html", return_value=[]),
        ):
            crawler = PinterestCrawler()
            await crawler.search("mobile ui")

        self.assertEqual(
            captured_urls,
            [f"{PINTEREST_SEARCH_URL}?q=mobile%20ui"],
        )


class TestDesignCrawlerManagerFilenames(unittest.IsolatedAsyncioTestCase):
    async def test_crawl_platform_sanitizes_filenames_and_preserves_keyword(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            output_dir = Path(tmp_dir)
            config = CrawlerConfig(
                keyword="mobile ui",
                platform="all",
                output_dir=output_dir,
            )

            with (
                patch("crawler.dribbble.load_cookies", return_value=[]),
                patch("crawler.behance.load_cookies", return_value=[]),
                patch("crawler.pinterest.load_cookies", return_value=[]),
            ):
                manager = DesignCrawlerManager(config)

            with (
                patch.object(manager.dribbble, "search", new=AsyncMock(return_value=[])) as d_search,
                patch.object(manager.behance, "search", new=AsyncMock(return_value=[])) as b_search,
                patch.object(manager.pinterest, "search", new=AsyncMock(return_value=[])) as p_search,
            ):
                dribbble_result = await manager.crawl_platform("dribbble")
                behance_result = await manager.crawl_platform("behance")
                pinterest_result = await manager.crawl_platform("pinterest")

            self.assertEqual(dribbble_result.keyword, "mobile ui")
            self.assertEqual(behance_result.keyword, "mobile ui")
            self.assertEqual(pinterest_result.keyword, "mobile ui")
            d_search.assert_awaited_once_with(keyword="mobile ui", max_pages=1)
            b_search.assert_awaited_once_with(keyword="mobile ui", max_pages=1)
            p_search.assert_awaited_once_with(keyword="mobile ui", max_pages=1)
            self.assertTrue((output_dir / "dribbble_mobile_ui_search.json").exists())
            self.assertTrue((output_dir / "behance_mobile_ui_search.json").exists())
            self.assertTrue((output_dir / "pinterest_mobile_ui_search.json").exists())
            for created in output_dir.rglob("*"):
                self.assertNotIn(" ", created.name, f"Filename contains space: {created.name}")

    async def test_run_sanitizes_filenames_and_preserves_keyword(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            output_dir = Path(tmp_dir)
            config = CrawlerConfig(
                keyword="mobile ui",
                platform="all",
                output_dir=output_dir,
            )

            with (
                patch("crawler.dribbble.load_cookies", return_value=[]),
                patch("crawler.behance.load_cookies", return_value=[]),
                patch("crawler.pinterest.load_cookies", return_value=[]),
            ):
                manager = DesignCrawlerManager(config)

            with (
                patch.object(manager.dribbble, "search", new=AsyncMock(return_value=[])) as d_search,
                patch.object(manager.behance, "search", new=AsyncMock(return_value=[])) as b_search,
                patch.object(manager.pinterest, "search", new=AsyncMock(return_value=[])) as p_search,
                patch.object(manager.google_fonts, "search", new=AsyncMock(return_value=[])) as g_search,
                patch.object(manager.mobbin, "search", new=AsyncMock(return_value=[])) as m_search,
            ):
                result = await manager.run()

            self.assertEqual(result.keyword, "mobile ui")
            self.assertEqual(result.platforms["dribbble"].keyword, "mobile ui")
            self.assertEqual(result.platforms["behance"].keyword, "mobile ui")
            self.assertEqual(result.platforms["pinterest"].keyword, "mobile ui")
            self.assertEqual(result.platforms["google_fonts"].keyword, "mobile ui")
            self.assertEqual(result.platforms["mobbin"].keyword, "mobile ui")
            d_search.assert_awaited_once_with(keyword="mobile ui", max_pages=1)
            b_search.assert_awaited_once_with(keyword="mobile ui", max_pages=1)
            p_search.assert_awaited_once_with(keyword="mobile ui", max_pages=1)
            g_search.assert_awaited_once_with(keyword="mobile ui", max_pages=1)
            m_search.assert_awaited_once_with(keyword="mobile ui", max_pages=1)

            expected_files = [
                output_dir / "dribbble_mobile_ui_search.json",
                output_dir / "behance_mobile_ui_search.json",
                output_dir / "pinterest_mobile_ui_search.json",
                output_dir / "google_fonts_mobile_ui_search.json",
                output_dir / "mobbin_mobile_ui_search.json",
                output_dir / "all_mobile_ui_summary.json",
            ]
            for file_path in expected_files:
                self.assertTrue(file_path.exists(), f"Missing expected file: {file_path}")

            for created in output_dir.rglob("*"):
                self.assertNotIn(" ", created.name, f"Filename contains space: {created.name}")

            summary_data = json.loads((output_dir / "all_mobile_ui_summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary_data["keyword"], "mobile ui")


class TestMainParseArgs(unittest.TestCase):
    def test_default_keyword(self):
        args = main.parse_args([])
        self.assertEqual(args.keyword, "neubrutalism")

    def test_quoted_multi_word_keyword(self):
        args = main.parse_args(["-k", "mobile ui"])
        self.assertEqual(args.keyword, "mobile ui")

    def test_unquoted_multi_word_keyword_with_other_flags(self):
        args = main.parse_args(["-k", "mobile", "ui", "-p", "dribbble"])
        self.assertEqual(args.keyword, "mobile ui")
        self.assertEqual(args.platform, "dribbble")

    def test_platform_pinterest(self):
        args = main.parse_args(["-k", "mobile ui", "-p", "pinterest"])
        self.assertEqual(args.keyword, "mobile ui")
        self.assertEqual(args.platform, "pinterest")

    def test_extra_whitespace_collapsed(self):
        args = main.parse_args(["-k", "  dark   mode  "])
        self.assertEqual(args.keyword, "dark mode")


class TestPinterestParsing(unittest.TestCase):
    def test_parse_search_html_combines_captured_dom_and_embedded_json(self):
        props = {
            "initialReduxState": {
                "pins": {
                    "1020628334322976047": {
                        "id": "1020628334322976047",
                        "title": "Neubrutalist Portfolio Template",
                        "images": {
                            "236x": {"width": 236, "height": 300, "url": "https://i.pinimg.com/236x/53/05/4c/53054ccd.jpg"},
                            "orig": {"width": 1200, "height": 1500, "url": "https://i.pinimg.com/originals/53/05/4c/53054ccd.png"},
                        },
                        "native_creator": {
                            "username": "woopicxcom",
                            "full_name": "Woopicx",
                            "image_medium_url": "https://i.pinimg.com/75x75_RS/99/2d/ef/avatar.jpg",
                        },
                        "repin_count": 135,
                        "reaction_counts": {"1": 4, "11": 2},
                        "comment_count": 3,
                    }
                }
            }
        }
        captured = [
            {
                "id": "1020628334322976047",
                "href": "/pin/1020628334322976047/",
                "ariaLabel": "Neubrutalist Portfolio Template pin page",
                "imgSrc": "https://i.pinimg.com/236x/53/05/4c/53054ccd.jpg",
                "imgSrcset": "",
                "imgAlt": "This may contain: template",
            },
            {
                "id": "999888777",
                "href": "/pin/999888777/",
                "ariaLabel": "Chunky UI Card pin page",
                "imgSrc": "https://i.pinimg.com/236x/aa/bb/cc/aabbcc.jpg",
                "imgSrcset": "https://i.pinimg.com/236x/aa/bb/cc/aabbcc.jpg 1x, https://i.pinimg.com/474x/aa/bb/cc/aabbcc.jpg 2x",
                "imgAlt": "Chunky UI Card",
            },
        ]
        html = f"""
        <html><body>
          <div data-test-id="pin" data-test-pin-id="1020628334322976047">
            <a href="/pin/1020628334322976047/" aria-label="Neubrutalist Portfolio Template pin page">
              <img src="https://i.pinimg.com/236x/53/05/4c/53054ccd.jpg" alt="dup" />
            </a>
          </div>
          <script id="__PWS_INITIAL_PROPS__" type="application/json">{json.dumps(props)}</script>
          <script id="__dk_pinterest_pins__" type="application/json">{json.dumps(captured)}</script>
        </body></html>
        """
        crawler = PinterestCrawler.__new__(PinterestCrawler)
        items = crawler.parse_search_html(html)

        self.assertEqual(len(items), 2)
        first, second = items
        self.assertEqual(first.platform, "pinterest")
        self.assertEqual(first.id, "1020628334322976047")
        self.assertEqual(first.url, "https://www.pinterest.com/pin/1020628334322976047/")
        self.assertEqual(first.preview_image, "https://i.pinimg.com/originals/53/05/4c/53054ccd.png")
        self.assertEqual(first.author.name, "Woopicx")
        self.assertEqual(first.stats.saves, "135")
        self.assertEqual(first.stats.likes, "6")
        self.assertEqual(first.stats.comments, "3")

        # DOM-only fallback strips " pin page" and upgrades safely to 736x (never /originals/*.jpg)
        self.assertEqual(second.id, "999888777")
        self.assertEqual(second.title, "Chunky UI Card")
        self.assertEqual(second.preview_image, "https://i.pinimg.com/736x/aa/bb/cc/aabbcc.jpg")

    def test_parse_detail_html_embedded_rich_media_and_metadata(self):
        props = {
            "initialReduxState": {
                "pins": {
                    "1020628334322976047": {
                        "id": "1020628334322976047",
                        "title": "Neubrutalist Designer Portfolio",
                        "closeup_unified_description": "Full portfolio case study layout.",
                        "dominant_color": "#f9d3f9",
                        "created_at": "Sat, 12 Sep 2026 20:18:26 +0000",
                        "repin_count": 135,
                        "reaction_counts": {"1": 4},
                        "comment_count": 2,
                        "alt_text": "Portfolio hero",
                        "hashtags": ["#neubrutalism", "webdesign"],
                        "category": "design",
                        "pin_join": {"visual_annotation": ["UI Design", "Portfolio"]},
                        "board": {"name": "Landing Page Templates", "url": "/woopicxcom/landing-page-templates/"},
                        "link": "https://woopicx.com/asset/1",
                        "domain": "woopicx.com",
                        "images": {
                            "736x": {"width": 736, "height": 920, "url": "https://i.pinimg.com/736x/53/05/4c/hero.jpg"},
                            "orig": {"width": 1600, "height": 2000, "url": "https://i.pinimg.com/originals/53/05/4c/hero.png"},
                        },
                        "story_pin_data": {
                            "pages": [
                                {
                                    "image_adjusted": {
                                        "images": {
                                            "orig": {"width": 1080, "height": 1920, "url": "https://i.pinimg.com/originals/11/22/33/slide1.png"}
                                        }
                                    }
                                }
                            ]
                        },
                        "carousel_data": {
                            "carousel_slots": [
                                {
                                    "title": "Slot 2",
                                    "images": {
                                        "orig": {"width": 1000, "height": 1000, "url": "https://i.pinimg.com/originals/44/55/66/slot2.jpg"}
                                    },
                                }
                            ]
                        },
                        "videos": {
                            "video_list": {
                                "V_720P": {"width": 720, "height": 1280, "url": "https://v1.pinimg.com/videos/mc/720p/aa/bb/vid.mp4"}
                            }
                        },
                        "native_creator": {"username": "woopicxcom", "full_name": "Woopicx"},
                    }
                }
            }
        }
        html = f"""
        <html><body>
          <script id="__PWS_INITIAL_PROPS__" type="application/json">{json.dumps(props)}</script>
          <div data-test-id="related-pins">
            <img src="https://i.pinimg.com/236x/ff/ff/ff/unrelated.jpg" />
          </div>
        </body></html>
        """
        crawler = PinterestCrawler.__new__(PinterestCrawler)
        search_item = SearchItem(
            platform="pinterest",
            id="1020628334322976047",
            title="Fallback Title",
            url="https://www.pinterest.com/pin/1020628334322976047/",
        )
        detail = crawler.parse_detail_html(html, search_item)

        self.assertEqual(detail.platform, "pinterest")
        self.assertEqual(detail.title, "Neubrutalist Designer Portfolio")
        self.assertEqual(detail.description, "Full portfolio case study layout.")
        self.assertEqual(detail.colors, {"r": 249, "g": 211, "b": 249, "hex": "#F9D3F9"})
        self.assertEqual(detail.stats.saves, "135")
        self.assertEqual(detail.stats.likes, "4")
        self.assertEqual(detail.stats.comments, "2")
        self.assertEqual(
            [m.url for m in detail.media],
            [
                "https://i.pinimg.com/originals/53/05/4c/hero.png",
                "https://i.pinimg.com/originals/11/22/33/slide1.png",
                "https://i.pinimg.com/originals/44/55/66/slot2.jpg",
                "https://v1.pinimg.com/videos/mc/720p/aa/bb/vid.mp4",
            ],
        )
        self.assertEqual(detail.media[0].dimensions, "1600x2000")
        self.assertEqual(detail.media[-1].type, "video")
        self.assertEqual(
            detail.tags,
            ["neubrutalism", "webdesign", "UI Design", "Portfolio", "Landing Page Templates", "design"],
        )

    def test_parse_detail_html_dom_fallback_ignores_unrelated_pins(self):
        html = """
        <html><body>
          <div data-test-id="closeup-title"><h1>Minimal Brutalist Poster</h1></div>
          <div data-test-id="closeup-body-image-container">
            <img src="https://i.pinimg.com/474x/12/34/56/poster.jpg" alt="Main poster" />
          </div>
          <div data-test-id="creator-card-profile">
            <a data-test-id="creator-profile-link" href="/studiox/">
              <div data-test-id="creator-profile-name">Studio X</div>
            </a>
          </div>
          <div data-test-id="masonry-container">
            <img src="https://i.pinimg.com/236x/99/88/77/related1.jpg" alt="Related" />
            <img src="https://i.pinimg.com/736x/88/77/66/related2.jpg" alt="Related 2" />
          </div>
        </body></html>
        """
        crawler = PinterestCrawler.__new__(PinterestCrawler)
        search_item = SearchItem(
            platform="pinterest",
            id="555111222",
            title="Fallback",
            url="https://www.pinterest.com/pin/555111222/",
        )
        detail = crawler.parse_detail_html(html, search_item)

        self.assertEqual(detail.title, "Minimal Brutalist Poster")
        self.assertEqual(len(detail.authors), 1)
        self.assertEqual(detail.authors[0].name, "Studio X")
        self.assertEqual([m.url for m in detail.media], ["https://i.pinimg.com/736x/12/34/56/poster.jpg"])


class TestPinterestMarkdownExport(unittest.TestCase):
    def test_pinterest_exports_single_combined_markdown_file(self):
        pin1 = DetailItem(
            platform="pinterest",
            id="111",
            title="Neo-Brutalism App | Tuckii",
            url="https://www.pinterest.com/pin/111/",
            description="Bold UI pin",
            authors=[AuthorInfo(name="Tuckii", profile_url="https://www.pinterest.com/tuckii/")],
            media=[
                MediaAsset(
                    type="image",
                    url="https://i.pinimg.com/originals/aa/bb/111.png",
                    local_path="/tmp/111.png",
                    alt_text="Mobile UI",
                    dimensions="1024x1536",
                )
            ],
            tags=["App Design"],
            colors={"r": 253, "g": 209, "b": 243, "hex": "#FDD1F3"},
            stats=InteractionStats(likes="193", saves="1366", comments="0"),
            raw_metadata={"source_link": "https://example.com/111", "domain": "example.com"},
        )
        pin2 = DetailItem(
            platform="pinterest",
            id="222",
            title="Brutalist Card",
            url="https://www.pinterest.com/pin/222/",
            authors=[AuthorInfo(name="Studio B")],
            media=[MediaAsset(type="image", url="https://i.pinimg.com/originals/cc/dd/222.jpg")],
        )
        shot = DetailItem(
            platform="dribbble",
            id="333",
            title="Dribbble Shot",
            url="https://dribbble.com/shots/333",
            media=[MediaAsset(type="image", url="https://cdn.dribbble.com/333.png")],
        )

        with tempfile.TemporaryDirectory() as tmp_dir:
            out = Path(tmp_dir)
            exported = export_markdown_files([pin1, pin2, shot], out, keyword="mobile ui")

            pinterest_files = list((out / "markdown" / "pinterest").glob("*.md"))
            dribbble_files = list((out / "markdown" / "dribbble").glob("*.md"))
            self.assertEqual(len(pinterest_files), 1)
            self.assertEqual(pinterest_files[0].name, "mobile_ui.md")
            self.assertEqual(len(dribbble_files), 1)
            self.assertEqual(len(exported), 2)

            content = pinterest_files[0].read_text(encoding="utf-8")
            self.assertIn('<a id="pin-111"></a>', content)
            self.assertIn('<a id="pin-222"></a>', content)
            self.assertIn("## 1. Neo-Brutalism App | Tuckii", content)
            self.assertIn("## 2. Brutalist Card", content)
            # Single-image pin embeds the image once (not duplicated hero + gallery)
            self.assertEqual(content.count("![Mobile UI](https://i.pinimg.com/originals/aa/bb/111.png)"), 1)
            self.assertIn("[Local File](/tmp/111.png)", content)

            index_path = generate_master_index_markdown([pin1, pin2, shot], "mobile ui", out)
            index_text = index_path.read_text(encoding="utf-8")
            self.assertIn("pinterest/mobile_ui.md#pin-111", index_text)
            self.assertIn("pinterest/mobile_ui.md#pin-222", index_text)
            self.assertIn("Neo-Brutalism App \\| Tuckii", index_text)
            self.assertIn("dribbble/333_Dribbble_Shot.md", index_text)


class TestPlatformDefaultLimits(unittest.IsolatedAsyncioTestCase):
    def test_config_default_and_override_detail_limits(self):
        cfg = CrawlerConfig()
        self.assertIsNone(cfg.detail_limit)
        self.assertEqual(cfg.get_detail_limit("dribbble"), DEFAULT_DETAIL_LIMIT)
        self.assertEqual(cfg.get_detail_limit("behance"), DEFAULT_DETAIL_LIMIT)
        self.assertEqual(cfg.get_detail_limit("pinterest"), PINTEREST_DEFAULT_DETAIL_LIMIT)
        self.assertGreaterEqual(cfg.get_detail_limit("pinterest"), 50)

        override_cfg = CrawlerConfig(detail_limit=5)
        self.assertEqual(override_cfg.get_detail_limit("pinterest"), 5)
        self.assertEqual(override_cfg.get_detail_limit("dribbble"), 5)

        zero_cfg = CrawlerConfig(detail_limit=0)
        self.assertEqual(zero_cfg.get_detail_limit("pinterest"), 0)

    def test_cli_limit_defaults_to_none_and_accepts_override(self):
        default_args = main.parse_args(["-p", "pinterest"])
        self.assertIsNone(default_args.limit)

        override_args = main.parse_args(["-p", "pinterest", "-l", "75"])
        self.assertEqual(override_args.limit, 75)

    async def test_pinterest_search_scroll_target_at_least_50(self):
        captured_configs = []

        class _FakeCrawler:
            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return False

            async def arun(self, url, config=None):
                captured_configs.append(config)
                return SimpleNamespace(success=True, html="", error_message=None)

        with (
            patch("crawler.pinterest.load_cookies", return_value=[]),
            patch("crawler.pinterest.AsyncWebCrawler", return_value=_FakeCrawler()),
            patch.object(PinterestCrawler, "parse_search_html", return_value=[]),
        ):
            crawler = PinterestCrawler()
            await crawler.search("neubrutalism")
            await crawler.search("neubrutalism", min_items=80)

        self.assertIn("pinMap.size < 60", captured_configs[0].js_code)
        self.assertIn("pinMap.size < 90", captured_configs[1].js_code)

    async def test_orchestrator_uses_50_default_limit_for_pinterest(self):
        dummy_item = SearchItem(
            platform="pinterest",
            id="1",
            title="Pin 1",
            url="https://www.pinterest.com/pin/1/",
        )
        with tempfile.TemporaryDirectory() as tmp_dir:
            with (
                patch("crawler.dribbble.load_cookies", return_value=[]),
                patch("crawler.behance.load_cookies", return_value=[]),
                patch("crawler.pinterest.load_cookies", return_value=[]),
            ):
                manager = DesignCrawlerManager(CrawlerConfig(platform="pinterest", output_dir=Path(tmp_dir)))

            with (
                patch.object(manager.pinterest, "search", new=AsyncMock(return_value=[dummy_item])) as p_search,
                patch.object(manager.pinterest, "crawl_details", new=AsyncMock(return_value=[])) as p_details,
            ):
                await manager.crawl_platform("pinterest")

            p_search.assert_awaited_once_with(keyword="neubrutalism", max_pages=1)
            p_details.assert_awaited_once_with(search_items=[dummy_item], limit=50, concurrency=3)

            with (
                patch("crawler.dribbble.load_cookies", return_value=[]),
                patch("crawler.behance.load_cookies", return_value=[]),
                patch("crawler.pinterest.load_cookies", return_value=[]),
            ):
                manager_override = DesignCrawlerManager(
                    CrawlerConfig(platform="pinterest", detail_limit=80, output_dir=Path(tmp_dir))
                )

            with (
                patch.object(manager_override.pinterest, "search", new=AsyncMock(return_value=[dummy_item])) as p_search2,
                patch.object(manager_override.pinterest, "crawl_details", new=AsyncMock(return_value=[])) as p_details2,
            ):
                await manager_override.crawl_platform("pinterest")

            p_search2.assert_awaited_once_with(keyword="neubrutalism", max_pages=1, min_items=80)
            p_details2.assert_awaited_once_with(search_items=[dummy_item], limit=80, concurrency=3)


if __name__ == "__main__":
    unittest.main()
