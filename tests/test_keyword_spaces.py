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
from crawler.config import BEHANCE_SEARCH_URL, DRIBBLE_SEARCH_URL, CrawlerConfig  # noqa: E402
from crawler.dribbble import DribbbleCrawler  # noqa: E402
from crawler.orchestrator import DesignCrawlerManager  # noqa: E402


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
            ):
                manager = DesignCrawlerManager(config)

            with (
                patch.object(manager.dribbble, "search", new=AsyncMock(return_value=[])) as d_search,
                patch.object(manager.behance, "search", new=AsyncMock(return_value=[])) as b_search,
            ):
                dribbble_result = await manager.crawl_platform("dribbble")
                behance_result = await manager.crawl_platform("behance")

            self.assertEqual(dribbble_result.keyword, "mobile ui")
            self.assertEqual(behance_result.keyword, "mobile ui")
            d_search.assert_awaited_once_with(keyword="mobile ui", max_pages=1)
            b_search.assert_awaited_once_with(keyword="mobile ui", max_pages=1)
            self.assertTrue((output_dir / "dribbble_mobile_ui_search.json").exists())
            self.assertTrue((output_dir / "behance_mobile_ui_search.json").exists())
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
            ):
                manager = DesignCrawlerManager(config)

            with (
                patch.object(manager.dribbble, "search", new=AsyncMock(return_value=[])) as d_search,
                patch.object(manager.behance, "search", new=AsyncMock(return_value=[])) as b_search,
            ):
                result = await manager.run()

            self.assertEqual(result.keyword, "mobile ui")
            self.assertEqual(result.platforms["dribbble"].keyword, "mobile ui")
            self.assertEqual(result.platforms["behance"].keyword, "mobile ui")
            d_search.assert_awaited_once_with(keyword="mobile ui", max_pages=1)
            b_search.assert_awaited_once_with(keyword="mobile ui", max_pages=1)

            expected_files = [
                output_dir / "dribbble_mobile_ui_search.json",
                output_dir / "behance_mobile_ui_search.json",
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

    def test_extra_whitespace_collapsed(self):
        args = main.parse_args(["-k", "  dark   mode  "])
        self.assertEqual(args.keyword, "dark mode")


if __name__ == "__main__":
    unittest.main()
