"""
Unit and integration tests for Mobbin crawler module.
"""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import parse_qs, urlparse

from crawler.config import (
    MOBBIN_BASE_URL,
    MOBBIN_COOKIES_PATH,
    SUPPORTED_PLATFORMS,
    CrawlerConfig,
    normalize_platform,
)
from crawler.markdown_generator import (
    export_markdown_files,
    generate_master_index_markdown,
    get_mobbin_doc_filename,
    render_mobbin_collection_markdown,
)
from crawler.mobbin import (
    MobbinCrawler,
    normalize_mobbin_image_url,
)
from crawler.models import AuthorInfo, DetailItem, MediaAsset, SearchItem
from crawler.orchestrator import DesignCrawlerManager
from main import parse_args


SAMPLE_SCREEN_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Wolt Delivery iOS Screen | Mobbin</title>
    <meta property="og:image" content="https://mobbin.com/api/og/screen?appName=Wolt%20Delivery&amp;appPlatform=ios&amp;appCategories=Food%20%26%20Drink&amp;appLogoUrl=https%3A%2F%2Fbytescale.mobbin.com%2FFW25bBB%2Fimage%2Fmobbin.com%2Fprod%2Fcontent%2Fapp_logos%2F67e541cf.webp%3Ff%3Dpng%26w%3D1920%26q%3D50&amp;screenUrl=https%3A%2F%2Fbytescale.mobbin.com%2FFW25bBB%2Fimage%2Fmobbin.com%2Fprod%2Fcontent%2Fapp_screens%2F2b4b25a5-fa9c-4860-9d19-2fbab6ee35b1.png%3Ff%3Dpng%26w%3D300%26q%3D50" />
</head>
<body>
    <div class="content">
        <a href="/flows/14064d09-a22f-40ab-ac42-700eb08fa5a8">Wallet</a>
        <img src="https://bytescale.mobbin.com/FW25bBB/image/mobbin.com/prod/file.webp?enc=123" alt="Screen" />
    </div>
</body>
</html>
"""

SAMPLE_FALLBACK_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>AllTrails iOS | Mobbin</title>
</head>
<body>
    <div class="content">
        <script>
            self.__next_f.push([1, "content/app_screens/e0696b7d-0d11-49ce-bb13-f0c9011ddfaf.png"]);
        </script>
        <a href="/flows/onboarding-123">Onboarding</a>
    </div>
</body>
</html>
"""


class TestMobbinImageNormalization(unittest.TestCase):
    """Test Mobbin CDN image URL upscaling."""

    def test_upscale_app_screen_image(self):
        raw = "https://bytescale.mobbin.com/FW25bBB/image/mobbin.com/prod/content/app_screens/2b4b25a5-fa9c-4860-9d19-2fbab6ee35b1.png?f=png&w=300&q=50"
        normalized = normalize_mobbin_image_url(raw)
        self.assertIsNotNone(normalized)
        parsed = urlparse(normalized)
        params = parse_qs(parsed.query)

        self.assertEqual(parsed.path, "/FW25bBB/image/mobbin.com/prod/content/app_screens/2b4b25a5-fa9c-4860-9d19-2fbab6ee35b1.png")
        self.assertEqual(params.get("f"), ["webp"])
        self.assertEqual(params.get("w"), ["1920"])
        self.assertEqual(params.get("q"), ["85"])
        self.assertEqual(params.get("fit"), ["shrink-cover"])

    def test_upscale_app_logo_image(self):
        raw = "https://bytescale.mobbin.com/FW25bBB/image/mobbin.com/prod/content/app_logos/logo123.png?f=webp&w=100"
        normalized = normalize_mobbin_image_url(raw)
        self.assertIsNotNone(normalized)
        parsed = urlparse(normalized)
        params = parse_qs(parsed.query)

        self.assertEqual(params.get("f"), ["png"])
        self.assertEqual(params.get("w"), ["400"])
        self.assertEqual(params.get("q"), ["85"])

    def test_non_bytescale_url_unchanged(self):
        url = "https://example.com/image.png"
        self.assertEqual(normalize_mobbin_image_url(url), url)
        self.assertIsNone(normalize_mobbin_image_url(None))


class TestMobbinHTMLParser(unittest.TestCase):
    """Test Mobbin HTML detail page parsing."""

    def setUp(self):
        self.crawler = MobbinCrawler(headless=True)

    def test_parse_screen_with_opengraph(self):
        item = self.crawler.parse_screen_html(
            screen_id="2b4b25a5-fa9c-4860-9d19-2fbab6ee35b1",
            url="https://mobbin.com/screens/2b4b25a5-fa9c-4860-9d19-2fbab6ee35b1",
            html=SAMPLE_SCREEN_HTML,
        )

        self.assertEqual(item.platform, "mobbin")
        self.assertEqual(item.id, "2b4b25a5-fa9c-4860-9d19-2fbab6ee35b1")
        self.assertIn("Wolt Delivery", item.title)
        self.assertIn("Wallet", item.title)
        self.assertEqual(len(item.authors), 1)
        self.assertEqual(item.authors[0].name, "Wolt Delivery")
        self.assertIn("Food & Drink", item.tags)
        self.assertIn("IOS", item.tags)
        self.assertIn("Flow: Wallet", item.tags)
        self.assertEqual(len(item.media), 1)
        self.assertIn("w=1920", item.media[0].url)
        self.assertIn("q=85", item.media[0].url)
        self.assertIn("f=webp", item.media[0].url)

    def test_parse_screen_with_fallback(self):
        item = self.crawler.parse_screen_html(
            screen_id="e0696b7d-0d11-49ce-bb13-f0c9011ddfaf",
            url="https://mobbin.com/screens/e0696b7d-0d11-49ce-bb13-f0c9011ddfaf",
            html=SAMPLE_FALLBACK_HTML,
        )

        self.assertEqual(item.platform, "mobbin")
        self.assertEqual(item.id, "e0696b7d-0d11-49ce-bb13-f0c9011ddfaf")
        self.assertEqual(len(item.media), 1)
        self.assertIn("e0696b7d-0d11-49ce-bb13-f0c9011ddfaf", item.media[0].url)
        self.assertIn("w=1920", item.media[0].url)


class TestMobbinSearchLogic(unittest.IsolatedAsyncioTestCase):
    """Test Mobbin search and direct URL handling."""

    def setUp(self):
        self.crawler = MobbinCrawler(headless=True)

    @patch("crawler.mobbin.AsyncWebCrawler")
    async def test_direct_screen_url(self, mock_crawler_cls):
        mock_instance = AsyncMock()
        mock_crawler_cls.return_value.__aenter__.return_value = mock_instance
        # Mock screen page with no parent app link -> falls back to single item
        mock_res = MagicMock()
        mock_res.success = True
        mock_res.html = "<html><body><h1>Single Screen</h1></body></html>"
        mock_instance.arun.return_value = mock_res

        direct_url = "https://mobbin.com/screens/0ada0064-2b80-41f9-bfaa-f265f7233afb"
        items = await self.crawler.search(keyword=direct_url)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].platform, "mobbin")
        self.assertEqual(items[0].id, "0ada0064-2b80-41f9-bfaa-f265f7233afb")
        self.assertEqual(items[0].url, direct_url)

    @patch("crawler.mobbin.AsyncWebCrawler")
    async def test_direct_screen_url_resolves_parent_app(self, mock_crawler_cls):
        mock_instance = AsyncMock()
        mock_crawler_cls.return_value.__aenter__.return_value = mock_instance

        # 1. Screen page contains parent app link
        mock_screen_res = MagicMock()
        mock_screen_res.success = True
        mock_screen_res.html = """
        <html>
        <head><title>Base iOS Screen | Mobbin</title></head>
        <body>
            <a href="/apps/base-ios-27ff00a8/2e26e19d/screens">Base</a>
        </body>
        </html>
        """

        # 2. App page contains all screens
        mock_app_res = MagicMock()
        mock_app_res.success = True
        mock_app_res.html = """
        <html>
        <head>
            <title>Base iOS | Mobbin</title>
            <meta property="og:image" content="https://mobbin.com/api/og/app?appName=Base&amp;appPlatform=ios" />
        </head>
        <body>
            <a href="/screens/base-001">Screen 1</a>
            <a href="/screens/base-002">Screen 2</a>
            <img src="https://bytescale.mobbin.com/FW25bBB/image/mobbin.com/prod/content/app_screens/base-003.png" />
        </body>
        </html>
        """

        mock_instance.arun.side_effect = [mock_screen_res, mock_app_res]

        screen_url = "https://mobbin.com/screens/176591f1-31ac-41f1-bb16-5743be8e24e8"
        items = await self.crawler.search(keyword=screen_url)
        self.assertEqual(len(items), 3)
        self.assertEqual(items[0].id, "base-001")
        self.assertEqual(items[1].id, "base-002")
        self.assertEqual(items[2].id, "base-003")
        self.assertTrue(self.crawler._is_app_crawl)

        # Test crawl_details returns all 3 details
        details = await self.crawler.crawl_details(items, limit=20)
        self.assertEqual(len(details), 3)
        self.assertEqual(details[0].authors[0].name, "Base")

    @patch("crawler.mobbin.AsyncWebCrawler")
    async def test_direct_app_url_crawls_all_screens(self, mock_crawler_cls):
        mock_instance = AsyncMock()
        mock_crawler_cls.return_value.__aenter__.return_value = mock_instance

        mock_app_res = MagicMock()
        mock_app_res.success = True
        mock_app_res.html = """
        <html>
        <head>
            <title>Coinbase iOS | Mobbin</title>
            <meta property="og:image" content="https://mobbin.com/api/og/app?appName=Coinbase&amp;appPlatform=ios&amp;appLogoUrl=https://logo.png" />
        </head>
        <body>
            <a href="/screens/screen-001">Screen 1</a>
            <a href="/screens/screen-002">Screen 2</a>
            <img src="https://bytescale.mobbin.com/FW25bBB/image/mobbin.com/prod/content/app_screens/uuid-333.png" />
            <img src="https://bytescale.mobbin.com/FW25bBB/image/mobbin.com/prod/content/app_screens/uuid-444.png" />
        </body>
        </html>
        """
        mock_instance.arun.return_value = mock_app_res

        app_url = "https://mobbin.com/apps/coinbase-ios-1d0a6f78-e687-4d7b-bbff-e9abe5cd09ff/screens/"
        items = await self.crawler.search(keyword=app_url)
        self.assertEqual(len(items), 4)
        self.assertEqual(items[0].id, "screen-001")
        self.assertEqual(items[1].id, "screen-002")
        self.assertEqual(items[2].id, "uuid-333")
        self.assertEqual(items[3].id, "uuid-444")
        self.assertTrue(self.crawler._is_app_crawl)

        # Test crawl_details returns all 4 pre-cached details
        details = await self.crawler.crawl_details(items, limit=20)
        self.assertEqual(len(details), 4)
        self.assertEqual(details[0].authors[0].name, "Coinbase")
        self.assertIn("uuid-333.png", details[2].media[0].url)

    @patch("crawler.mobbin.AsyncWebCrawler")
    async def test_keyword_search_mocks(self, mock_crawler_cls):
        mock_instance = AsyncMock()
        mock_crawler_cls.return_value.__aenter__.return_value = mock_instance

        mock_search_res = MagicMock()
        mock_search_res.success = True
        mock_search_res.html = """
        <html>
            <a href="/screens/screen-aaa">Screen A</a>
            <a href="/screens/screen-bbb">Screen B</a>
        </html>
        """
        mock_instance.arun.return_value = mock_search_res

        items = await self.crawler.search(keyword="wallet", min_items=2)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0].id, "screen-aaa")
        self.assertEqual(items[1].id, "screen-bbb")


class TestMobbinConfigAndCLI(unittest.TestCase):
    """Test Mobbin platform normalization and CLI parsing."""

    def test_platform_normalization(self):
        self.assertEqual(normalize_platform("mobbin"), "mobbin")
        self.assertEqual(normalize_platform("mobb"), "mobbin")
        self.assertEqual(normalize_platform("MOBBIN"), "mobbin")
        self.assertIn("mobbin", SUPPORTED_PLATFORMS)

    def test_cli_argument_parsing(self):
        args = parse_args(["-k", "crypto", "wallet", "-p", "mobbin", "-l", "5"])
        self.assertEqual(args.keyword, "crypto wallet")
        self.assertEqual(args.platform, "mobbin")
        self.assertEqual(args.limit, 5)

    def test_orchestrator_supports_mobbin(self):
        cfg = CrawlerConfig(keyword="wallet", platform="mobbin")
        manager = DesignCrawlerManager(cfg)
        self.assertIn("mobbin", manager.config.platform)
        self.assertTrue(hasattr(manager, "mobbin"))


class TestMobbinMarkdownExport(unittest.TestCase):
    """Test Mobbin markdown consolidation into a single collection file."""

    def setUp(self):
        self.screen1 = DetailItem(
            platform="mobbin",
            id="s-001",
            title="Base - Onboarding",
            url="https://mobbin.com/screens/s-001",
            authors=[AuthorInfo(name="Base", profile_url="https://mobbin.com/apps/base-ios")],
            media=[MediaAsset(type="image", url="https://bytescale.mobbin.com/screen1.png")],
            tags=["Base", "IOS", "Mobile App", "Onboarding"],
            raw_metadata={"app_name": "Base", "app_platform": "ios", "flow_name": "Onboarding"},
        )
        self.screen2 = DetailItem(
            platform="mobbin",
            id="s-002",
            title="Base - Wallet",
            url="https://mobbin.com/screens/s-002",
            authors=[AuthorInfo(name="Base", profile_url="https://mobbin.com/apps/base-ios")],
            media=[MediaAsset(type="image", url="https://bytescale.mobbin.com/screen2.png")],
            tags=["Base", "IOS", "Mobile App", "Wallet"],
            raw_metadata={"app_name": "Base", "app_platform": "ios", "flow_name": "Wallet"},
        )

    def test_get_mobbin_doc_filename(self):
        # App URL or items with app_name Base -> base.md
        fn = get_mobbin_doc_filename([self.screen1, self.screen2], keyword="https://mobbin.com/screens/s-001")
        self.assertEqual(fn, "base.md")

        # Keyword search term -> search_term.md
        fn_kw = get_mobbin_doc_filename([self.screen1], keyword="crypto wallet")
        self.assertEqual(fn_kw, "base.md")

    def test_render_mobbin_collection_markdown(self):
        content = render_mobbin_collection_markdown([self.screen1, self.screen2], keyword="Base")
        self.assertIn("# Base (IOS) — UI & UX Screens Gallery", content)
        self.assertIn("Curated collection of **2 screen(s)**", content)
        self.assertIn('<a id="screen-s-001"></a>', content)
        self.assertIn('<a id="screen-s-002"></a>', content)
        self.assertIn("### 01. Base - Onboarding", content)
        self.assertIn("### 02. Base - Wallet", content)
        self.assertIn("![Base - Onboarding](https://bytescale.mobbin.com/screen1.png)", content)

    def test_export_markdown_files_single_doc(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            out = Path(tmp_dir)
            exported = export_markdown_files(
                [self.screen1, self.screen2],
                out,
                keyword="https://mobbin.com/screens/s-001",
            )
            mobbin_files = list((out / "markdown" / "mobbin").glob("*.md"))
            self.assertEqual(len(mobbin_files), 1)
            self.assertEqual(mobbin_files[0].name, "base.md")
            self.assertEqual(len(exported), 1)

            # Master index links to the single collection file with screen anchors
            index_path = generate_master_index_markdown(
                [self.screen1, self.screen2],
                "https://mobbin.com/screens/s-001",
                out,
            )
            index_text = index_path.read_text(encoding="utf-8")
            self.assertIn("mobbin/base.md#screen-s-001", index_text)
            self.assertIn("mobbin/base.md#screen-s-002", index_text)
            self.assertIn("[📱 Open Full Mobbin Screens Gallery](mobbin/base.md)", index_text)


if __name__ == "__main__":
    unittest.main()
