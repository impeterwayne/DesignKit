"""
Main entry point and CLI for the DesignKit Crawl4AI Crawler.
Supports crawling Dribbble, Behance, Pinterest, and Google Fonts for design keywords and detail extraction.
"""

import argparse
import asyncio
import logging
import sys
from pathlib import Path
from typing import Optional
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from crawler.config import CrawlerConfig, OUTPUT_DIR, normalize_platform
from crawler.orchestrator import DesignCrawlerManager

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    datefmt="%H:%M:%S",
)
# Reduce noisy loggers
logging.getLogger("crawl4ai").setLevel(logging.INFO)

console = Console()


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="High-performance crawler for Behance, Dribbble, Pinterest, Google Fonts, and Mobbin.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "-k", "--keyword",
        type=str,
        nargs="+",
        default="neubrutalism",
        help="Search keyword (e.g. neubrutalism, 'mobile ui', 'Space Grotesk', sans serif, or Mobbin URL)",
    )
    parser.add_argument(
        "-p", "--platform",
        type=normalize_platform,
        choices=["all", "dribbble", "behance", "pinterest", "google_fonts", "mobbin"],
        default="all",
        help="Platform(s) to crawl: 'all', 'dribbble', 'behance', 'pinterest', 'google_fonts', or 'mobbin' (aliases: mobb, ggfont, google-fonts, gfonts)",
    )
    parser.add_argument(
        "--pages",
        type=int,
        default=1,
        help="Number of search result pages to fetch per platform",
    )
    parser.add_argument(
        "-l", "--limit",
        type=int,
        default=None,
        help="Max detail pages to crawl per platform (0 = search results only; default: 10 for Dribbble/Behance, 50 for Pinterest)",
    )
    parser.add_argument(
        "-c", "--concurrency",
        type=int,
        default=3,
        help="Concurrent detail page scrapers",
    )
    parser.add_argument(
        "--download-images",
        action="store_true",
        help="Download all high-res project/shot images and media locally",
    )
    parser.add_argument(
        "-o", "--output-dir",
        type=str,
        default=str(OUTPUT_DIR),
        help="Output directory for scraped JSON, CSV, and media",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        default=True,
        help="Run browser in headless mode",
    )
    parser.add_argument(
        "--no-headless",
        action="store_false",
        dest="headless",
        help="Run browser with visible UI window",
    )
    args = parser.parse_args(argv)
    raw_keyword = " ".join(args.keyword) if isinstance(args.keyword, list) else args.keyword
    args.keyword = " ".join(raw_keyword.split())
    return args


def display_banner(config: CrawlerConfig) -> None:
    """Display an attractive CLI start banner."""
    if config.detail_limit is not None:
        limit_display = str(config.detail_limit)
    elif config.platform.lower() == "all":
        limit_display = "10 (50 Pinterest)"
    else:
        limit_display = str(config.get_detail_limit(config.platform))

    console.print(
        Panel.fit(
            f"[bold cyan]DesignKit Crawl4AI Crawler[/bold cyan]\n"
            f"[yellow]Keyword:[/yellow] [bold white]{config.keyword}[/bold white] | "
            f"[yellow]Platform:[/yellow] [bold green]{config.platform.upper()}[/bold green] | "
            f"[yellow]Pages:[/yellow] [bold]{config.max_search_pages}[/bold] | "
            f"[yellow]Detail Limit:[/yellow] [bold]{limit_display}[/bold] | "
            f"[yellow]Download Media:[/yellow] [bold]{'Yes' if config.download_images else 'No'}[/bold]",
            title="[bold magenta]Crawler Configuration[/bold magenta]",
            border_style="cyan",
        )
    )


def display_results(result, output_dir: Path = OUTPUT_DIR) -> None:
    """Display tabular summary of results."""
    table = Table(title="[bold green]Crawl Results Summary[/bold green]", show_header=True, header_style="bold magenta")
    table.add_column("Platform", style="cyan", justify="left")
    table.add_column("Search Items", justify="right")
    table.add_column("Detail Items", justify="right")
    table.add_column("Duration", justify="right")
    table.add_column("Errors", justify="left")

    for plat, pres in result.platforms.items():
        err_str = f"[red]{len(pres.errors)} error(s)[/red]" if pres.errors else "[green]0[/green]"
        table.add_row(
            plat.replace("_", " ").title(),
            str(pres.search_items_count),
            str(pres.detail_items_count),
            f"{pres.duration_seconds}s",
            err_str,
        )

    console.print(table)
    console.print(f"\n[bold green]Total Time Elapsed:[/bold green] {result.duration_seconds}s")
    console.print(f"[bold yellow]Output Directory:[/bold yellow] [underline]{output_dir.resolve()}[/underline]\n")


async def main_async() -> None:
    args = parse_args()

    config = CrawlerConfig(
        keyword=args.keyword,
        platform=args.platform,
        max_search_pages=args.pages,
        detail_limit=args.limit,
        concurrency=args.concurrency,
        download_images=args.download_images,
        output_dir=Path(args.output_dir),
        headless=args.headless,
    )

    display_banner(config)

    manager = DesignCrawlerManager(config)
    result = await manager.run()

    display_results(result, config.output_dir)


def main() -> None:
    # Ensure UTF-8 output encoding on Windows consoles
    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
            sys.stderr.reconfigure(encoding="utf-8")
        except Exception:
            pass

    try:
        asyncio.run(main_async())
    except KeyboardInterrupt:
        console.print("\n[red]Crawl interrupted by user.[/red]")
    except Exception as e:
        console.print(f"\n[bold red]Fatal Error:[/bold red] {e}")
        logging.exception(e)
        sys.exit(1)


if __name__ == "__main__":
    main()
