"""
Markdown exporter module for scraped design posts.
Generates comprehensive, beautifully formatted Markdown files for each project/shot
along with a master gallery index.
"""

import logging
import re
from pathlib import Path
from typing import List, Optional
from crawler.models import DetailItem

logger = logging.getLogger("crawler.markdown")


def sanitize_slug(text: str, max_len: int = 50) -> str:
    """Sanitize string for filename use."""
    clean = re.sub(r'[\\/*?:"<>|]', "", text)
    clean = re.sub(r"[\s_]+", "_", clean).strip("._ ")
    return clean[:max_len] if clean else "post"


def render_post_markdown(item: DetailItem) -> str:
    """Generate a rich Markdown document for a single scraped item."""
    lines = []

    # Title
    lines.append(f"# {item.title}\n")

    # Hero / Cover image preview if available
    cover_url = None
    if item.media:
        cover_url = item.media[0].url
    if cover_url:
        lines.append(f"![{item.title}]({cover_url})\n")

    # Overview Table
    lines.append("## 📌 Project Overview\n")
    lines.append("| Property | Details |")
    lines.append("| :--- | :--- |")
    lines.append(f"| **Platform** | `{item.platform.upper()}` |")
    lines.append(f"| **ID** | `{item.id}` |")
    lines.append(f"| **Original Link** | [{item.title}]({item.url}) |")

    # Authors
    if item.authors:
        author_links = []
        for a in item.authors:
            if a.profile_url:
                author_links.append(f"[{a.name}]({a.profile_url})")
            else:
                author_links.append(a.name)
            if a.location:
                author_links[-1] += f" *({a.location})*"
        lines.append(f"| **Creator(s)** | {', '.join(author_links)} |")

    # Team / Agency
    if item.team:
        team_str = f"[{item.team.name}]({item.team.profile_url})" if item.team.profile_url else item.team.name
        lines.append(f"| **Team / Agency** | {team_str} |")

    if item.published_date:
        lines.append(f"| **Published** | `{item.published_date}` |")

    lines.append(f"| **Media Count** | {len(item.media)} asset(s) |")
    lines.append("")

    # Stats
    if item.stats:
        lines.append("## 📊 Engagement & Stats\n")
        stats_list = []
        if item.stats.likes:
            stats_list.append(f"- **❤️ Likes / Appreciations:** {item.stats.likes}")
        if item.stats.views:
            stats_list.append(f"- **👁️ Views:** {item.stats.views}")
        if item.stats.comments:
            stats_list.append(f"- **💬 Comments:** {item.stats.comments}")
        if item.stats.saves:
            stats_list.append(f"- **💾 Saves / Bookmarks:** {item.stats.saves}")

        if stats_list:
            lines.extend(stats_list)
            lines.append("")

    # Tools & Creative software
    if item.tools:
        lines.append("## 🛠️ Tools Used\n")
        lines.append(", ".join(f"`{t}`" for t in item.tools))
        lines.append("")

    # Tags / Keywords
    if item.tags:
        lines.append("## 🏷️ Tags & Categories\n")
        lines.append(" ".join(f"`#{t.replace(' ', '_')}`" for t in item.tags))
        lines.append("")

    # Colors
    if item.colors:
        lines.append("## 🎨 Color Palette\n")
        if isinstance(item.colors, dict):
            r = item.colors.get("r")
            g = item.colors.get("g")
            b = item.colors.get("b")
            if r is not None and g is not None and b is not None:
                hex_val = f"#{r:02x}{g:02x}{b:02x}".upper()
                lines.append(f"- **Primary / Dominant:** `{hex_val}` (`rgb({r}, {g}, {b})`)")
        elif isinstance(item.colors, list):
            lines.append(" ".join(f"`{c}`" for c in item.colors))
        lines.append("")

    # Description
    if item.description and item.description.strip():
        lines.append("## 📝 Description & Story\n")
        lines.append(item.description.strip())
        lines.append("")

    # Full Media Gallery
    if item.media:
        lines.append(f"## 🖼️ Media Gallery ({len(item.media)} Assets)\n")
        for idx, media in enumerate(item.media):
            dim_str = f" ({media.dimensions})" if media.dimensions else ""
            local_str = f" | [Local File]({media.local_path})" if media.local_path else ""
            alt = media.alt_text or f"Asset {idx+1}"

            if media.type == "video":
                lines.append(f"### Video {idx+1}{dim_str}")
                lines.append(f"<{media.url}>\n")
            else:
                lines.append(f"### Image {idx+1:02d}{dim_str}")
                lines.append(f"![{alt}]({media.url})")
                lines.append(f"*Source: [{media.type.upper()}]({media.url}){local_str}*\n")

    return "\n".join(lines)


def export_markdown_files(
    items: List[DetailItem],
    output_dir: Path,
    platform_subfolder: bool = True
) -> List[Path]:
    """
    Export a list of DetailItem objects into individual Markdown files.
    """
    exported_paths: List[Path] = []

    for idx, item in enumerate(items):
        folder = output_dir / "markdown"
        if platform_subfolder:
            folder = folder / item.platform

        folder.mkdir(parents=True, exist_ok=True)

        slug = sanitize_slug(item.title, 40)
        filename = f"{item.id}_{slug}.md"
        file_path = folder / filename

        content = render_post_markdown(item)
        file_path.write_text(content, encoding="utf-8")
        exported_paths.append(file_path)

    logger.info(f"Generated {len(exported_paths)} Markdown documents in {output_dir / 'markdown'}")
    return exported_paths


def generate_master_index_markdown(
    all_items: List[DetailItem],
    keyword: str,
    output_dir: Path
) -> Path:
    """
    Generate a master gallery index INDEX.md with card tables linking to each post.
    """
    md_dir = output_dir / "markdown"
    md_dir.mkdir(parents=True, exist_ok=True)
    index_file = md_dir / "INDEX.md"

    lines = []
    lines.append(f"# Design Gallery & Archive: `{keyword.title()}`\n")
    lines.append(f"Curated collection of **{len(all_items)} posts** scraped from Behance and Dribbble.\n")
    lines.append("## 📑 Quick Navigation\n")
    lines.append("- [🎨 Behance Projects](#-behance-projects)")
    lines.append("- [🏀 Dribbble Shots](#-dribbble-shots)\n")
    lines.append("---\n")

    # Group by platform
    by_plat = {"behance": [], "dribbble": []}
    for it in all_items:
        by_plat.setdefault(it.platform, []).append(it)

    for plat_name, plat_items in by_plat.items():
        icon = "🎨" if plat_name == "behance" else "🏀"
        lines.append(f"## {icon} {plat_name.capitalize()} Projects ({len(plat_items)} items)\n")
        lines.append("| Preview | Title | Author | Stats | Detail Doc |")
        lines.append("| :---: | :--- | :--- | :--- | :--- |")

        for it in plat_items:
            slug = sanitize_slug(it.title, 40)
            doc_rel_path = f"{plat_name}/{it.id}_{slug}.md"
            preview_img = it.media[0].url if it.media else (it.preview_image if hasattr(it, 'preview_image') else "")
            img_html = f'<img src="{preview_img}" width="120" />' if preview_img else "No preview"
            
            author_str = it.authors[0].name if it.authors else "Unknown"
            stats_str = ""
            if it.stats:
                parts = []
                if it.stats.views:
                    parts.append(f"👁️ {it.stats.views}")
                if it.stats.likes:
                    parts.append(f"❤️ {it.stats.likes}")
                stats_str = " · ".join(parts)

            lines.append(
                f"| {img_html} | **[{it.title[:38]}]({it.url})** | {author_str} | {stats_str} | [📖 Read Doc]({doc_rel_path}) |"
            )
        lines.append("\n---\n")

    index_file.write_text("\n".join(lines), encoding="utf-8")
    logger.info(f"Generated master gallery index at {index_file}")
    return index_file
