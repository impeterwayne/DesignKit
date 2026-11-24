"""Unit tests for Google Fonts crawler, CLI aliases, markdown, downloader, and orchestrator."""

import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from tests.test_keyword_spaces import _install_missing_third_party_stubs  # noqa: E402

_install_missing_third_party_stubs()

import main  # noqa: E402
from crawler.config import (  # noqa: E402
    GOOGLE_FONTS_BASE_URL,
    GOOGLE_FONTS_CSS2_URL,
    GOOGLE_FONTS_PAGE_SIZE,
    GOOGLE_FONTS_SPECIMEN_URL,
    CrawlerConfig,
    normalize_platform,
)
from crawler.downloader import download_detail_media  # noqa: E402
from crawler.google_fonts import GoogleFontsCrawler  # noqa: E402
from crawler.markdown_generator import (  # noqa: E402
    export_markdown_files,
    generate_master_index_markdown,
    render_post_markdown,
)
from crawler.models import DetailItem, MediaAsset, SearchItem  # noqa: E402
from crawler.orchestrator import DesignCrawlerManager  # noqa: E402


SAMPLE_CATALOG = [
    {
        "family": "Inter",
        "category": "Sans Serif",
        "stroke": "Sans Serif",
        "classifications": [],
        "subsets": ["menu", "cyrillic", "latin", "latin-ext", "vietnamese"],
        "fonts": {"400": {}, "400i": {}, "700": {}, "700i": {}},
        "axes": [
            {"tag": "opsz", "min": 14.0, "max": 32.0, "defaultValue": 14.0},
            {"tag": "wght", "min": 100.0, "max": 900.0, "defaultValue": 400.0},
        ],
        "designers": ["Rasmus Andersson"],
        "dateAdded": "2020-02-11",
        "lastModified": "2025-09-10",
        "popularity": 3,
        "trending": 4,
    },
    {
        "family": "Space Grotesk",
        "category": "Sans Serif",
        "stroke": "Sans Serif",
        "classifications": [],
        "subsets": ["menu", "latin", "latin-ext", "vietnamese"],
        "fonts": {"300": {}, "400": {}, "500": {}, "600": {}, "700": {}},
        "axes": [{"tag": "wght", "min": 300.0, "max": 700.0, "defaultValue": 400.0}],
        "designers": ["Florian Karsten"],
        "dateAdded": "2020-11-18",
        "lastModified": "2025-09-05",
        "popularity": 25,
        "trending": 1,
    },
    {
        "family": "ABeeZee",
        "category": "Sans Serif",
        "stroke": "Sans Serif",
        "classifications": [],
        "subsets": ["menu", "latin", "latin-ext"],
        "fonts": {"400": {}, "400i": {}},
        "axes": [],
        "designers": ["Anja Meiners"],
        "dateAdded": "2012-09-30",
        "lastModified": "2025-09-08",
        "popularity": 67,
        "trending": 342,
    },
    {
        "family": "Roboto Slab",
        "category": "Serif",
        "stroke": "Slab Serif",
        "classifications": [],
        "subsets": ["menu", "latin"],
        "fonts": {"100": {}, "400": {}, "700": {}},
        "axes": [{"tag": "wght", "min": 100.0, "max": 900.0, "defaultValue": 400.0}],
        "designers": ["Christian Robertson"],
        "dateAdded": "2013-07-17",
        "lastModified": "2025-09-01",
        "popularity": 12,
        "trending": 20,
    },
]

SAMPLE_TAGS = {
    "ABeeZee": [("/Expressive/Playful", 85), ("/Expressive/Calm", 81)],
    "Space Grotesk": [("/Expressive/Futuristic", 90)],
}


class TestGoogleFontsHelpersAndAliases(unittest.TestCase):
    def test_platform_aliases_and_cli_parse_args(self):
        for alias in (
            "google_fonts",
            "google-fonts",
            "googlefonts",
            "ggfont",
            "ggfonts",
            "gg_font",
            "gg-font",
            "gfonts",
            " GGFont ",
        ):
            self.assertEqual(normalize_platform(alias), "google_fonts")

        args = main.parse_args(["-p", "ggfont", "-k", "Space", "Grotesk"])
        self.assertEqual(args.platform, "google_fonts")
        self.assertEqual(args.keyword, "Space Grotesk")

        args2 = main.parse_args(["-p", "google-fonts", "-k", "sans serif"])
        self.assertEqual(args2.platform, "google_fonts")
        self.assertEqual(args2.keyword, "sans serif")

    def test_url_builders_and_xssi_strip(self):
        self.assertEqual(
            GoogleFontsCrawler.build_search_url("  Space   Grotesk  "),
            f"{GOOGLE_FONTS_BASE_URL}/?query=Space%20Grotesk",
        )
        self.assertEqual(
            GoogleFontsCrawler.build_specimen_url("Space Grotesk"),
            f"{GOOGLE_FONTS_SPECIMEN_URL}/Space+Grotesk",
        )
        self.assertEqual(GoogleFontsCrawler.slugify_family("Space Grotesk"), "space-grotesk")

        self.assertEqual(GoogleFontsCrawler._strip_xssi_prefix(")]}'\n{\"a\": 1}"), '{"a": 1}')
        self.assertEqual(GoogleFontsCrawler._strip_xssi_prefix('{"a": 1}'), '{"a": 1}')

    def test_build_css2_url_variants(self):
        # Variable with italics (Inter)
        inter_url = GoogleFontsCrawler.build_css2_url(
            "Inter",
            fonts={"400": {}, "400i": {}, "700": {}},
            axes=[{"tag": "wght", "min": 100.0, "max": 900.0}],
        )
        self.assertEqual(
            inter_url,
            f"{GOOGLE_FONTS_CSS2_URL}?family=Inter:ital,wght@0,100..900;1,100..900&display=swap",
        )

        # Variable without italics (Space Grotesk)
        sg_url = GoogleFontsCrawler.build_css2_url(
            "Space Grotesk",
            fonts={"400": {}, "700": {}},
            axes=[{"tag": "wght", "min": 300.0, "max": 700.0}],
        )
        self.assertEqual(
            sg_url,
            f"{GOOGLE_FONTS_CSS2_URL}?family=Space+Grotesk:wght@300..700&display=swap",
        )

        # Static with regular + italic
        abeezee_url = GoogleFontsCrawler.build_css2_url(
            "ABeeZee",
            fonts={"400": {}, "400i": {}},
            axes=[],
        )
        self.assertEqual(
            abeezee_url,
            f"{GOOGLE_FONTS_CSS2_URL}?family=ABeeZee:ital,wght@0,400;1,400&display=swap",
        )

        # Static multi-weight normal only
        static_multi = GoogleFontsCrawler.build_css2_url(
            "Lato",
            fonts={"300": {}, "400": {}, "700": {}},
            axes=[],
        )
        self.assertEqual(
            static_multi,
            f"{GOOGLE_FONTS_CSS2_URL}?family=Lato:wght@300;400;700&display=swap",
        )

        # Static single regular 400
        static_400 = GoogleFontsCrawler.build_css2_url(
            "Mono",
            fonts={"400": {}},
            axes=[],
        )
        self.assertEqual(static_400, f"{GOOGLE_FONTS_CSS2_URL}?family=Mono&display=swap")


class TestGoogleFontsSearchAndFiltering(unittest.TestCase):
    def test_search_matches_family_category_subset_variable_and_tags(self):
        # Exact family match ranks first
        res_inter = GoogleFontsCrawler.filter_catalog(SAMPLE_CATALOG, "Inter")
        self.assertEqual([r.title for r in res_inter], ["Inter"])
        self.assertEqual(res_inter[0].platform, "google_fonts")
        self.assertEqual(res_inter[0].id, "inter")
        self.assertEqual(res_inter[0].url, "https://fonts.google.com/specimen/Inter")

        # Multi-word family match
        res_sg = GoogleFontsCrawler.filter_catalog(SAMPLE_CATALOG, "Space Grotesk")
        self.assertEqual([r.title for r in res_sg], ["Space Grotesk"])

        # Category + subset multi-token match
        res_vn = GoogleFontsCrawler.filter_catalog(SAMPLE_CATALOG, "vietnamese sans serif")
        self.assertEqual([r.title for r in res_vn], ["Inter", "Space Grotesk"])

        # Variable keyword
        res_var = GoogleFontsCrawler.filter_catalog(SAMPLE_CATALOG, "variable")
        self.assertEqual([r.title for r in res_var], ["Inter", "Roboto Slab", "Space Grotesk"])

        # Expressive tag match
        res_playful = GoogleFontsCrawler.filter_catalog(
            SAMPLE_CATALOG, "playful", tags_by_family=SAMPLE_TAGS
        )
        self.assertEqual([r.title for r in res_playful], ["ABeeZee"])

        # Browse keywords: popular vs trending
        res_pop = GoogleFontsCrawler.filter_catalog(SAMPLE_CATALOG, "popular")
        self.assertEqual([r.title for r in res_pop], ["Inter", "Roboto Slab", "Space Grotesk", "ABeeZee"])

        res_trend = GoogleFontsCrawler.filter_catalog(SAMPLE_CATALOG, "trending")
        self.assertEqual([r.title for r in res_trend], ["Space Grotesk", "Inter", "Roboto Slab", "ABeeZee"])

        # No match
        self.assertEqual(GoogleFontsCrawler.filter_catalog(SAMPLE_CATALOG, "zzzznonexistent"), [])

    def test_pagination_limit_uses_page_size(self):
        many = [
            {
                "family": f"Font {i}",
                "category": "Sans Serif",
                "popularity": i,
                "subsets": ["latin"],
                "fonts": {"400": {}},
                "axes": [],
                "designers": [],
            }
            for i in range(1, 60)
        ]
        page1 = GoogleFontsCrawler.filter_catalog(many, "popular", max_pages=1)
        page2 = GoogleFontsCrawler.filter_catalog(many, "popular", max_pages=2)
        self.assertEqual(len(page1), GOOGLE_FONTS_PAGE_SIZE)
        self.assertEqual(len(page2), GOOGLE_FONTS_PAGE_SIZE * 2)


class TestGoogleFontsDetailAndExport(unittest.TestCase):
    def test_parse_detail_data_variable_font(self):
        search_item = SearchItem(
            platform="google_fonts",
            id="space-grotesk",
            title="Space Grotesk",
            url="https://fonts.google.com/specimen/Space+Grotesk",
        )
        detail_json = {
            "family": "Space Grotesk",
            "category": "Sans Serif",
            "stroke": "Sans Serif",
            "classifications": [],
            "license": "ofl",
            "isOpenSource": True,
            "description": "<p>Space Grotesk is a proportional sans-serif typeface.</p>\n<p>Designed in 2018.</p>",
            "designers": [
                {
                    "name": "Florian Karsten",
                    "bio": '<p>Studio bio. <a href="https://fonts.floriankarsten.com">Typefaces</a></p>',
                    "imageUrl": "https://lh3.googleusercontent.com/avatar",
                }
            ],
            "axes": [{"tag": "wght", "min": 300.0, "max": 700.0, "defaultValue": 400.0}],
            "fonts": {"300": {}, "400": {}, "700": {}},
            "coverage": {"latin": "0,32", "vietnamese": "0,32"},
            "stats": {
                "requests": {"2026-11-21": 1_500_000, "2026-11-22": 2_250_000},
                "integrations_count": 45_000,
            },
            "languages": ["en_Latn", "vi_Latn"],
            "minisiteUrl": "https://floriankarsten.com",
            "lastModified": "2025-09-05",
            "size": 123456,
        }
        download_json = {
            "zipName": "Space_Grotesk.zip",
            "manifest": {
                "files": [{"filename": "OFL.txt", "contents": "..."}],
                "fileRefs": [
                    {
                        "filename": "static/SpaceGrotesk-Regular.ttf",
                        "url": "https://fonts.gstatic.com/s/spacegrotesk/v22/static-reg.ttf",
                    },
                    {
                        "filename": "SpaceGrotesk[wght].ttf",
                        "url": "https://fonts.gstatic.com/s/spacegrotesk/v22/var.ttf",
                    },
                ],
            },
        }
        detail = GoogleFontsCrawler.parse_detail_data(
            search_item=search_item,
            detail_data=detail_json,
            download_data=download_json,
            catalog_meta=SAMPLE_CATALOG[1],
            family_tags=SAMPLE_TAGS["Space Grotesk"],
        )

        self.assertEqual(detail.platform, "google_fonts")
        self.assertEqual(detail.title, "Space Grotesk")
        self.assertEqual(
            detail.description,
            "Space Grotesk is a proportional sans-serif typeface.\n\nDesigned in 2018.",
        )
        self.assertEqual(len(detail.authors), 1)
        self.assertEqual(detail.authors[0].name, "Florian Karsten")
        self.assertEqual(detail.authors[0].profile_url, "https://fonts.floriankarsten.com")
        self.assertEqual(detail.authors[0].avatar_url, "https://lh3.googleusercontent.com/avatar")
        # Prefers variable font over static/ when available
        self.assertEqual(len(detail.media), 1)
        self.assertEqual(detail.media[0].type, "font")
        self.assertEqual(detail.media[0].alt_text, "SpaceGrotesk[wght].ttf")
        self.assertEqual(detail.media[0].url, "https://fonts.gstatic.com/s/spacegrotesk/v22/var.ttf")
        self.assertIn("Variable Font", detail.tools)
        self.assertIn("Axis: wght (300..700)", detail.tools)
        self.assertIn("License: OFL", detail.tools)
        self.assertEqual(detail.stats.views, "2.25M req/day · 45.0K sites")
        self.assertEqual(detail.published_date, "2020-11-18")
        self.assertEqual(detail.raw_metadata["weights"], ["300", "400", "700"])
        self.assertEqual(detail.raw_metadata["languages_count"], 2)
        self.assertEqual(len(detail.raw_metadata["font_files"]), 2)
        self.assertIn("Futuristic", detail.tags)

    def test_parse_detail_data_static_fallback_and_missing_download(self):
        search_item = SearchItem(
            platform="google_fonts",
            id="abeezee",
            title="ABeeZee",
            url="https://fonts.google.com/specimen/ABeeZee",
        )
        download_json = {
            "zipName": "ABeeZee.zip",
            "manifest": {
                "fileRefs": [
                    {"filename": "ABeeZee-Regular.ttf", "url": "https://fonts.gstatic.com/abeezee-reg.ttf"},
                    {"filename": "ABeeZee-Italic.ttf", "url": "https://fonts.gstatic.com/abeezee-it.ttf"},
                ]
            },
        }
        detail = GoogleFontsCrawler.parse_detail_data(
            search_item=search_item,
            detail_data=None,
            download_data=download_json,
            catalog_meta=SAMPLE_CATALOG[2],
        )
        self.assertEqual(detail.authors[0].name, "Anja Meiners")
        self.assertEqual(len(detail.media), 2)
        self.assertIn("Static Font", detail.tools)

        detail_no_dl = GoogleFontsCrawler.parse_detail_data(
            search_item=search_item,
            detail_data=None,
            download_data=None,
            catalog_meta=SAMPLE_CATALOG[2],
        )
        self.assertEqual(detail_no_dl.media, [])

    def test_markdown_rendering_excludes_ttf_from_img_tags(self):
        detail = DetailItem(
            platform="google_fonts",
            id="space-grotesk",
            title="Space Grotesk",
            url="https://fonts.google.com/specimen/Space+Grotesk",
            description="Proportional sans-serif typeface.",
            media=[
                MediaAsset(
                    type="font",
                    url="https://fonts.gstatic.com/s/spacegrotesk/v22/var.ttf",
                    alt_text="SpaceGrotesk[wght].ttf",
                )
            ],
            raw_metadata={
                "family": "Space Grotesk",
                "category": "Sans Serif",
                "license": "ofl",
                "is_variable": True,
                "axes": [{"tag": "wght", "min": 300.0, "max": 700.0}],
                "weights": ["300", "400", "700"],
                "styles": ["300", "400", "700"],
                "subsets": ["latin", "vietnamese"],
                "languages_count": 42,
                "css2_url": "https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@300..700&display=swap",
            },
        )

        post_md = render_post_markdown(detail)
        self.assertIn("## 🔤 Typography Specifications & CSS Embed", post_md)
        self.assertIn('<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@300..700&display=swap">', post_md)
        self.assertIn("[Download Font](https://fonts.gstatic.com/s/spacegrotesk/v22/var.ttf)", post_md)
        self.assertNotIn("![", post_md)

        with tempfile.TemporaryDirectory() as tmp_dir:
            out = Path(tmp_dir)
            exported = export_markdown_files([detail], out, keyword="Space Grotesk")
            self.assertEqual(len(exported), 1)
            self.assertEqual(exported[0].parent.name, "google_fonts")

            index_path = generate_master_index_markdown([detail], "Space Grotesk", out)
            index_text = index_path.read_text(encoding="utf-8")
            self.assertIn("## 🔤 Google Fonts (1 items)", index_text)
            self.assertIn("google_fonts/space-grotesk_Space_Grotesk.md", index_text)
            self.assertNotIn('<img src="https://fonts.gstatic.com', index_text)


class TestGoogleFontsDownloaderAndOrchestrator(unittest.IsolatedAsyncioTestCase):
    async def test_downloader_uses_font_alt_text_filename(self):
        detail = DetailItem(
            platform="google_fonts",
            id="inter",
            title="Inter",
            url="https://fonts.google.com/specimen/Inter",
            media=[
                MediaAsset(
                    type="font",
                    url="https://fonts.gstatic.com/s/inter/v20/UcCo3FwrK3iLTfvlaQc78lA2.ttf",
                    alt_text="Inter-VariableFont_opsz,wght.ttf",
                )
            ],
        )

        with tempfile.TemporaryDirectory() as tmp_dir:
            out = Path(tmp_dir)

            async def _fake_download(session, url, dest_path, semaphore, max_retries=3):
                dest_path.parent.mkdir(parents=True, exist_ok=True)
                dest_path.write_bytes(b"TTFDATA")
                return dest_path

            fake_session = MagicMock()
            fake_session.__aenter__ = AsyncMock(return_value=fake_session)
            fake_session.__aexit__ = AsyncMock(return_value=False)

            with (
                patch("crawler.downloader.aiohttp.ClientSession", return_value=fake_session),
                patch("crawler.downloader.download_file", side_effect=_fake_download),
            ):
                await download_detail_media([detail], out, concurrency=2)

            self.assertIsNotNone(detail.media[0].local_path)
            saved_path = Path(detail.media[0].local_path)
            self.assertTrue(saved_path.exists())
            self.assertEqual(saved_path.name, "001_Inter-VariableFont_opsz,wght.ttf")

    async def test_orchestrator_supports_google_fonts_and_alias(self):
        search_item = SearchItem(
            platform="google_fonts",
            id="inter",
            title="Inter",
            url="https://fonts.google.com/specimen/Inter",
        )
        detail_item = DetailItem(
            platform="google_fonts",
            id="inter",
            title="Inter",
            url="https://fonts.google.com/specimen/Inter",
            media=[MediaAsset(type="font", url="https://fonts.gstatic.com/inter.ttf", alt_text="Inter.ttf")],
        )

        with tempfile.TemporaryDirectory() as tmp_dir:
            out = Path(tmp_dir)
            with (
                patch("crawler.dribbble.load_cookies", return_value=[]),
                patch("crawler.behance.load_cookies", return_value=[]),
                patch("crawler.pinterest.load_cookies", return_value=[]),
            ):
                manager = DesignCrawlerManager(
                    CrawlerConfig(keyword="Inter", platform="ggfont", output_dir=out)
                )

            with (
                patch.object(manager.google_fonts, "search", new=AsyncMock(return_value=[search_item])) as g_search,
                patch.object(manager.google_fonts, "crawl_details", new=AsyncMock(return_value=[detail_item])) as g_details,
            ):
                res = await manager.run()

            g_search.assert_awaited_once_with(keyword="Inter", max_pages=1)
            g_details.assert_awaited_once_with(search_items=[search_item], limit=10, concurrency=3)
            self.assertIn("google_fonts", res.platforms)
            self.assertTrue((out / "google_fonts_Inter_search.json").exists())
            self.assertTrue((out / "google_fonts_Inter_details.json").exists())
            self.assertTrue((out / "all_Inter_summary.json").exists())
            self.assertTrue((out / "markdown" / "INDEX.md").exists())


if __name__ == "__main__":
    unittest.main()
