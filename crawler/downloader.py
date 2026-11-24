"""
Asynchronous media downloader for project images, GIFs, and videos.
"""

import asyncio
import logging
import re
from pathlib import Path
from typing import List, Optional
import aiohttp

from crawler.models import DetailItem, MediaAsset

logger = logging.getLogger("crawler.downloader")


def sanitize_filename(name: str, max_len: int = 100) -> str:
    """Sanitize a string for safe use as a filename or folder name."""
    clean = re.sub(r'[\\/*?:"<>|]', "_", name)
    clean = re.sub(r"\s+", "_", clean).strip("._ ")
    return clean[:max_len] if clean else "media"


async def download_file(
    session: aiohttp.ClientSession,
    url: str,
    dest_path: Path,
    semaphore: asyncio.Semaphore,
    max_retries: int = 3
) -> Optional[Path]:
    """Download a single media file asynchronously with retries."""
    if dest_path.exists() and dest_path.stat().st_size > 0:
        return dest_path

    dest_path.parent.mkdir(parents=True, exist_ok=True)

    async with semaphore:
        for attempt in range(1, max_retries + 1):
            try:
                headers = {
                    "User-Agent": (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
                    )
                }
                async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=45)) as resp:
                    if resp.status == 200:
                        content = await resp.read()
                        with open(dest_path, "wb") as f:
                            f.write(content)
                        return dest_path
                    else:
                        logger.warning(f"Download HTTP {resp.status} for {url} (attempt {attempt}/{max_retries})")
            except Exception as e:
                logger.warning(f"Download error on {url} (attempt {attempt}/{max_retries}): {e}")
            await asyncio.sleep(1.0 * attempt)

    return None


async def download_detail_media(
    detail_items: List[DetailItem],
    base_output_dir: Path,
    concurrency: int = 5
) -> None:
    """
    Download media assets for a list of detail items in parallel.
    Saves files to: <base_output_dir>/media/<platform>/<project_id>_<title>/
    """
    semaphore = asyncio.Semaphore(concurrency)
    media_dir = base_output_dir / "media"
    tasks = []

    async with aiohttp.ClientSession() as session:
        for item in detail_items:
            folder_name = f"{item.id}_{sanitize_filename(item.title, 40)}"
            item_dir = media_dir / item.platform / folder_name

            for idx, asset in enumerate(item.media):
                url = asset.url
                if not url:
                    continue

                # Determine extension
                clean_url = url.split("?")[0]
                ext = Path(clean_url).suffix
                if not ext or len(ext) > 5:
                    if asset.type == "font":
                        ext = ".ttf"
                    elif asset.type == "video":
                        ext = ".mp4"
                    elif asset.type == "gif":
                        ext = ".gif"
                    else:
                        ext = ".jpg"

                stem_source = (
                    Path(asset.alt_text).stem
                    if asset.type == "font" and asset.alt_text
                    else Path(clean_url).stem
                )
                filename = f"{idx + 1:03d}_{sanitize_filename(stem_source, 40)}{ext}"
                dest_path = item_dir / filename

                async def _worker(a: MediaAsset, d_path: Path, src_url: str):
                    saved = await download_file(session, src_url, d_path, semaphore)
                    if saved:
                        a.local_path = str(saved.resolve())

                tasks.append(_worker(asset, dest_path, url))

        if tasks:
            logger.info(f"Downloading {len(tasks)} media assets with concurrency {concurrency}...")
            await asyncio.gather(*tasks, return_exceptions=True)
            logger.info(f"Media download complete.")
