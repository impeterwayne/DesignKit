"""
Markdown exporter module for scraped design posts.
Generates comprehensive, beautifully formatted Markdown files for each project/shot
along with a master gallery index.
"""

import logging
import re
from pathlib import Path
from typing import Any, List, Optional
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

    # Hero / Cover image preview if available (images/gifs only)
    cover_url = next((m.url for m in item.media if m.type in ("image", "gif")), None)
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

    # Google Fonts typography specs & CSS embed
    if item.platform == "google_fonts" and item.raw_metadata:
        raw = item.raw_metadata
        lines.append("## 🔤 Typography Specifications & CSS Embed\n")
        if raw.get("category"):
            lines.append(f"- **Category:** `{raw['category']}`")
        if raw.get("license"):
            lines.append(f"- **License:** `{str(raw['license']).upper()}`")
        lines.append(f"- **Variable Font:** `{'Yes' if raw.get('is_variable') else 'No'}`")
        if raw.get("axes"):
            axes_str = ", ".join(
                f"{ax.get('tag')} ({ax.get('min')}..{ax.get('max')})"
                for ax in raw["axes"]
                if isinstance(ax, dict) and ax.get("tag")
            )
            if axes_str:
                lines.append(f"- **Variable Axes:** `{axes_str}`")
        if raw.get("weights"):
            lines.append(f"- **Weights:** {', '.join(f'`{w}`' for w in raw['weights'])}")
        if raw.get("styles"):
            lines.append(f"- **Styles:** {', '.join(f'`{s}`' for s in raw['styles'])}")
        if raw.get("subsets"):
            lines.append(f"- **Subsets:** {', '.join(f'`{s}`' for s in raw['subsets'])}")
        if raw.get("languages_count"):
            lines.append(f"- **Supported Languages:** `{raw['languages_count']}`")
        if raw.get("minisite_url"):
            lines.append(f"- **Minisite:** [{raw['minisite_url']}]({raw['minisite_url']})")
        if raw.get("css2_url"):
            lines.append(f"- **CSS2 Stylesheet:** <{raw['css2_url']}>")
            family_name = raw.get("family") or item.title
            cat_fallback = "monospace" if str(raw.get("category") or "").lower() == "monospace" else (
                "serif" if str(raw.get("category") or "").lower() == "serif" else "sans-serif"
            )
            lines.append("")
            lines.append("```html")
            lines.append(f'<link rel="stylesheet" href="{raw["css2_url"]}">')
            lines.append("```")
            lines.append("```css")
            lines.append(f"font-family: '{family_name}', {cat_fallback};")
            lines.append("```")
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
            elif media.type == "font":
                lines.append(f"### Font File {idx+1:02d}")
                lines.append(f"- **{alt}** — [Download Font]({media.url}){local_str}\n")
            else:
                lines.append(f"### Image {idx+1:02d}{dim_str}")
                lines.append(f"![{alt}]({media.url})")
                lines.append(f"*Source: [{media.type.upper()}]({media.url}){local_str}*\n")

    return "\n".join(lines)


def _format_color_str(colors: Any) -> Optional[str]:
    """Format color dict or list into a concise display string."""
    if isinstance(colors, dict):
        r = colors.get("r")
        g = colors.get("g")
        b = colors.get("b")
        if r is not None and g is not None and b is not None:
            hex_val = colors.get("hex") or f"#{r:02x}{g:02x}{b:02x}".upper()
            return f"`{hex_val}` (`rgb({r}, {g}, {b})`)"
    elif isinstance(colors, list) and colors:
        return " ".join(f"`{c}`" for c in colors)
    return None


def render_pinterest_collection_markdown(
    items: List[DetailItem],
    keyword: Optional[str] = None,
) -> str:
    """Generate a single combined Markdown document for a collection of Pinterest pins."""
    lines: List[str] = []
    heading = f"# Pinterest Collection: `{keyword.title()}`" if keyword else "# Pinterest Collection"
    lines.append(f"{heading}\n")
    lines.append(f"Collected **{len(items)} pin(s)** from Pinterest.\n")
    lines.append("---\n")

    for idx, item in enumerate(items, start=1):
        lines.append(f'<a id="pin-{item.id}"></a>')
        lines.append(f"## {idx}. {item.title}\n")

        # Render each media asset once (avoid hero + gallery duplication)
        for asset_idx, media in enumerate(item.media):
            alt = media.alt_text or item.title or f"Pin {item.id} asset {asset_idx + 1}"
            if media.type == "video":
                lines.append(f"<{media.url}>\n")
            else:
                lines.append(f"![{alt}]({media.url})\n")

        # Compact metadata bullets
        pin_meta = f"[`{item.id}`]({item.url})"
        if item.published_date:
            pin_meta += f" · **Published:** `{item.published_date}`"
        lines.append(f"- **Pin:** {pin_meta}")

        if item.authors:
            author_links = [
                f"[{a.name}]({a.profile_url})" if a.profile_url else a.name
                for a in item.authors
                if a.name
            ]
            if author_links:
                lines.append(f"- **Creator:** {', '.join(author_links)}")

        if item.stats:
            stat_parts = []
            if item.stats.likes:
                stat_parts.append(f"❤️ {item.stats.likes}")
            if item.stats.saves:
                stat_parts.append(f"💾 {item.stats.saves}")
            if item.stats.comments:
                stat_parts.append(f"💬 {item.stats.comments}")
            if stat_parts:
                lines.append(f"- **Stats:** {' · '.join(stat_parts)}")

        dims = next((m.dimensions for m in item.media if m.dimensions), None)
        color_str = _format_color_str(item.colors)
        info_parts = []
        if dims:
            info_parts.append(f"`{dims}`")
        if color_str:
            info_parts.append(color_str)
        if info_parts:
            lines.append(f"- **Image Info:** {' · '.join(info_parts)}")

        if item.tags:
            tag_str = " ".join(f"`#{t.replace(' ', '_')}`" for t in item.tags)
            lines.append(f"- **Tags:** {tag_str}")

        raw = item.raw_metadata or {}
        source_link = raw.get("source_link")
        domain = raw.get("domain")
        if source_link:
            label = domain or source_link
            lines.append(f"- **Source:** [{label}]({source_link})")
        elif domain:
            lines.append(f"- **Source:** `{domain}`")

        if item.media:
            asset_links = []
            for m_idx, media in enumerate(item.media, start=1):
                prefix = f"#{m_idx} " if len(item.media) > 1 else ""
                link_part = f"{prefix}[Original]({media.url})"
                if media.local_path:
                    link_part += f" | [Local File]({media.local_path})"
                asset_links.append(link_part)
            lines.append(f"- **Assets:** {'; '.join(asset_links)}")

        lines.append("")

        if item.description and item.description.strip():
            lines.append(f"{item.description.strip()}\n")

        lines.append("---\n")

    return "\n".join(lines)


def get_mobbin_doc_filename(items: List[DetailItem], keyword: Optional[str] = None) -> str:
    """Determine a clean filename for the Mobbin collection markdown file."""
    app_names = list(dict.fromkeys(
        it.raw_metadata.get("app_name") or (it.authors[0].name if it.authors else "")
        for it in items
        if it.raw_metadata.get("app_name") or (it.authors and it.authors[0].name)
    ))
    if len(app_names) == 1:
        return f"{sanitize_slug(app_names[0], 50).lower()}.md"
    if keyword and not keyword.startswith(("http://", "https://", "mobbin.com")):
        return f"{sanitize_slug(keyword, 50).lower()}.md"
    if app_names:
        return f"{sanitize_slug(app_names[0], 50).lower()}.md"
    if keyword:
        clean_kw = keyword.rstrip("/")
        slug = clean_kw.split("/")[-1]
        if slug in ("screens", "flows") and len(clean_kw.split("/")) > 1:
            slug = clean_kw.split("/")[-2]
        return f"{sanitize_slug(slug, 50).lower()}.md"
    return "screens.md"


def render_mobbin_collection_markdown(
    items: List[DetailItem],
    keyword: Optional[str] = None,
) -> str:
    """Generate a single combined Markdown document for a collection of Mobbin screens."""
    lines: List[str] = []

    app_names = list(dict.fromkeys(
        it.raw_metadata.get("app_name") or (it.authors[0].name if it.authors else "")
        for it in items
        if it.raw_metadata.get("app_name") or (it.authors and it.authors[0].name)
    ))
    primary_app = app_names[0] if app_names else ""
    first_item = items[0] if items else None

    app_platform = (first_item.raw_metadata.get("app_platform") if first_item else "") or "iOS"
    app_logo_url = (first_item.raw_metadata.get("app_logo_url") if first_item else "") or (
        first_item.authors[0].avatar_url if first_item and first_item.authors else ""
    )

    if primary_app:
        heading = f"# {primary_app} ({app_platform.upper()}) — UI & UX Screens Gallery"
    elif keyword and not keyword.startswith("http"):
        heading = f"# Mobbin UI Collection: `{keyword.title()}`"
    else:
        heading = "# Mobbin UI & UX Screens Gallery"

    lines.append(f"{heading}\n")

    if app_logo_url:
        lines.append(f'<img src="{app_logo_url}" width="64" alt="{primary_app} Logo" style="border-radius: 14px;" />\n')

    lines.append(f"Curated collection of **{len(items)} screen(s)** extracted from Mobbin with high-resolution assets.\n")

    # Overview table
    lines.append("## 📌 App Overview\n")
    lines.append("| Property | Details |")
    lines.append("| :--- | :--- |")
    if primary_app:
        lines.append(f"| **App Name** | `{primary_app}` |")
    lines.append(f"| **Platform** | `{app_platform.upper()}` |")
    lines.append(f"| **Total Screens** | `{len(items)} screens` |")
    if first_item and first_item.authors and first_item.authors[0].profile_url:
        lines.append(f"| **Mobbin App Page** | [View on Mobbin]({first_item.authors[0].profile_url}) |")

    all_tags = list(dict.fromkeys(tag for it in items for tag in it.tags if tag != primary_app))
    if all_tags:
        lines.append(f"| **Tags & Categories** | {', '.join(f'`#{t.replace(' ', '_')}`' for t in all_tags[:10])} |")
    lines.append("")
    lines.append("---\n")

    # Quick Navigation Index
    lines.append("## 📑 Screens Index\n")
    lines.append("| # | Title | Flow / Category | Direct Link |")
    lines.append("| :---: | :--- | :--- | :--- |")
    for idx, item in enumerate(items, start=1):
        flow_or_cat = item.raw_metadata.get("flow_name") or (item.tags[0] if item.tags else "Screen")
        lines.append(f"| {idx:02d} | [{item.title}](#screen-{item.id}) | `{flow_or_cat}` | [Mobbin]({item.url}) |")
    lines.append("\n---\n")

    # Screens Gallery
    lines.append("## 📱 Screen Gallery\n")
    for idx, item in enumerate(items, start=1):
        lines.append(f'<a id="screen-{item.id}"></a>')
        lines.append(f"### {idx:02d}. {item.title}\n")

        # Media image
        for asset_idx, media in enumerate(item.media):
            alt = media.alt_text or item.title or f"Screen {idx:02d}"
            lines.append(f"![{alt}]({media.url})\n")

        # Screen details
        lines.append(f"- **Screen ID:** [`{item.id}`]({item.url})")
        if item.raw_metadata.get("flow_name"):
            lines.append(f"- **Flow:** `{item.raw_metadata['flow_name']}`")
        if item.tags:
            tag_str = " ".join(f"`#{t.replace(' ', '_')}`" for t in item.tags)
            lines.append(f"- **Tags:** {tag_str}")
        if item.media:
            asset_links = []
            for m_idx, media in enumerate(item.media, start=1):
                prefix = f"#{m_idx} " if len(item.media) > 1 else ""
                dim_str = f" ({media.dimensions})" if media.dimensions else ""
                link_part = f"{prefix}[High-Res Asset{dim_str}]({media.url})"
                if media.local_path:
                    link_part += f" | [Local File]({media.local_path})"
                asset_links.append(link_part)
            lines.append(f"- **Assets:** {'; '.join(asset_links)}")

        if item.description and item.description.strip() and not item.description.startswith("UI/UX screen reference from"):
            lines.append(f"\n{item.description.strip()}")

        lines.append("\n---\n")

    return "\n".join(lines)


def export_markdown_files(
    items: List[DetailItem],
    output_dir: Path,
    platform_subfolder: bool = True,
    keyword: Optional[str] = None,
) -> List[Path]:
    """
    Export DetailItem objects into Markdown files.
    Behance/Dribbble export one file per post; Pinterest and Mobbin export one combined collection file.
    """
    exported_paths: List[Path] = []
    pinterest_items = [it for it in items if it.platform == "pinterest"]
    mobbin_items = [it for it in items if it.platform == "mobbin"]
    other_items = [it for it in items if it.platform not in ("pinterest", "mobbin")]

    for item in other_items:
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

    if pinterest_items:
        kw_slug = sanitize_slug(keyword, 60).lower() if keyword else "pins"
        if platform_subfolder:
            folder = output_dir / "markdown" / "pinterest"
            file_path = folder / f"{kw_slug}.md"
        else:
            folder = output_dir / "markdown"
            file_path = folder / f"pinterest_{kw_slug}.md"

        folder.mkdir(parents=True, exist_ok=True)
        content = render_pinterest_collection_markdown(pinterest_items, keyword=keyword)
        file_path.write_text(content, encoding="utf-8")
        exported_paths.append(file_path)

    if mobbin_items:
        doc_filename = get_mobbin_doc_filename(mobbin_items, keyword=keyword)
        if platform_subfolder:
            folder = output_dir / "markdown" / "mobbin"
            file_path = folder / doc_filename
        else:
            folder = output_dir / "markdown"
            file_path = folder / f"mobbin_{doc_filename}"

        folder.mkdir(parents=True, exist_ok=True)

        # Clean up any previously generated single-screen markdown files for these items
        for it in mobbin_items:
            for old_file in folder.glob(f"{it.id}_*.md"):
                try:
                    old_file.unlink()
                except OSError:
                    pass

        content = render_mobbin_collection_markdown(mobbin_items, keyword=keyword)
        file_path.write_text(content, encoding="utf-8")
        exported_paths.append(file_path)

    logger.info(f"Generated {len(exported_paths)} Markdown document(s) in {output_dir / 'markdown'}")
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
    kw_slug = sanitize_slug(keyword, 60).lower() if keyword else "pins"

    lines = []
    lines.append(f"# Design Gallery & Archive: `{keyword.title()}`\n")
    lines.append(f"Curated collection of **{len(all_items)} posts** scraped from Behance, Dribbble, Pinterest, and Google Fonts.\n")
    lines.append("## 📑 Quick Navigation\n")
    lines.append("- [🎨 Behance Projects](#-behance-projects)")
    lines.append("- [🏀 Dribbble Shots](#-dribbble-shots)")
    lines.append("- [📌 Pinterest Pins](#-pinterest-pins)")
    lines.append("- [🔤 Google Fonts](#-google-fonts)")
    lines.append("- [📱 Mobbin UI Screens](#-mobbin-ui-screens)\n")
    lines.append("---\n")

    # Group by platform
    by_plat = {"behance": [], "dribbble": [], "pinterest": [], "google_fonts": [], "mobbin": []}
    for it in all_items:
        by_plat.setdefault(it.platform, []).append(it)

    plat_meta = {
        "behance": ("🎨", "Behance Projects"),
        "dribbble": ("🏀", "Dribbble Shots"),
        "pinterest": ("📌", "Pinterest Pins"),
        "google_fonts": ("🔤", "Google Fonts"),
        "mobbin": ("📱", "Mobbin UI Screens"),
    }

    for plat_name, plat_items in by_plat.items():
        icon, section_title = plat_meta.get(plat_name, ("🎨", f"{plat_name.capitalize()} Projects"))
        lines.append(f"## {icon} {section_title} ({len(plat_items)} items)\n")
        if plat_name == "pinterest" and plat_items:
            lines.append(f"[📖 Open Full Pinterest Collection](pinterest/{kw_slug}.md)\n")
        elif plat_name == "mobbin" and plat_items:
            mobbin_doc_name = get_mobbin_doc_filename(plat_items, keyword)
            lines.append(f"[📱 Open Full Mobbin Screens Gallery](mobbin/{mobbin_doc_name})\n")
        lines.append("| Preview | Title | Author | Stats | Detail Doc |")
        lines.append("| :---: | :--- | :--- | :--- | :--- |")

        for it in plat_items:
            if plat_name == "pinterest":
                doc_rel_path = f"pinterest/{kw_slug}.md#pin-{it.id}"
            elif plat_name == "mobbin":
                mobbin_doc_name = get_mobbin_doc_filename(plat_items, keyword)
                doc_rel_path = f"mobbin/{mobbin_doc_name}#screen-{it.id}"
            else:
                slug = sanitize_slug(it.title, 40)
                doc_rel_path = f"{plat_name}/{it.id}_{slug}.md"

            preview_img = next((m.url for m in it.media if m.type in ("image", "gif")), "")
            if not preview_img and hasattr(it, "preview_image"):
                preview_img = it.preview_image or ""
            if preview_img:
                img_html = f'<img src="{preview_img}" width="120" />'
            elif plat_name == "google_fonts":
                img_html = "🔤 Font"
            else:
                img_html = "No preview"

            safe_title = it.title[:38].replace("|", "\\|")
            author_str = (it.authors[0].name if it.authors else "Unknown").replace("|", "\\|")
            stats_str = ""
            if it.stats:
                parts = []
                if it.stats.views:
                    parts.append(f"👁️ {it.stats.views}")
                if it.stats.likes:
                    parts.append(f"❤️ {it.stats.likes}")
                if it.stats.saves:
                    parts.append(f"💾 {it.stats.saves}")
                stats_str = " · ".join(parts)

            lines.append(
                f"| {img_html} | **[{safe_title}]({it.url})** | {author_str} | {stats_str} | [📖 Read Doc]({doc_rel_path}) |"
            )
        lines.append("\n---\n")

    index_file.write_text("\n".join(lines), encoding="utf-8")
    logger.info(f"Generated master gallery index at {index_file}")
    return index_file
