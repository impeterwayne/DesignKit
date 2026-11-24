#!/usr/bin/env python3
"""
search_icons.py -- CLI fallback and SVG validator for the `icon-search` skill.

Queries the public Iconify API (https://api.iconify.design) using Python stdlib
only (no third-party dependencies), supports multi-synonym and multi-prefix
searches for comparing icon candidates before implementation, fetches standalone
SVGs with local sanity checks, and validates SVG files for viewBox,
currentColor usage, complexity, and unsafe markup.

Subcommands:
    search <query...> [--prefix P | --prefixes P1,P2] [--limit 15] [--start 0] [--category C] [--json]
    info <prefix> [--json]
    fetch <prefix:icon> [-o PATH] [--color C] [--width W] [--height H]
    check <svg_path> [--json]
    --self-test
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

API_BASE = "https://api.iconify.design"
ICON_ID_RE = re.compile(r"^([a-z0-9-]+):([a-z0-9-]+)$")
PREFIX_RE = re.compile(r"^[a-z0-9-]+$")
HEX_COLOR_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b")
PRIMITIVE_TAGS = frozenset(
    {"path", "circle", "rect", "line", "polyline", "polygon", "ellipse"}
)
MAX_RECOMMENDED_PRIMITIVES = 20
DEFAULT_TIMEOUT = 15


def parse_icon_id(raw: str) -> tuple[str, str]:
    """Validate and split `<prefix>:<icon>` into `(prefix, icon)`."""
    cleaned = raw.strip()
    if cleaned.startswith("iconify:"):
        cleaned = cleaned[len("iconify:") :].strip()
    m = ICON_ID_RE.match(cleaned)
    if not m:
        raise ValueError(
            f"invalid icon id {raw!r}; expected '<prefix>:<icon>' using lowercase a-z, 0-9, and '-'"
        )
    return m.group(1), m.group(2)


def validate_prefix(raw: str) -> str:
    """Validate an Iconify collection prefix."""
    cleaned = raw.strip()
    if not PREFIX_RE.match(cleaned):
        raise ValueError(
            f"invalid icon prefix {raw!r}; expected lowercase a-z, 0-9, and '-'"
        )
    return cleaned


def build_search_url(
    query: str,
    *,
    prefix: str | None = None,
    prefixes: list[str] | None = None,
    limit: int = 15,
    start: int = 0,
    category: str | None = None,
) -> str:
    """Build the Iconify `/search` endpoint URL."""
    q = query.strip()
    if not q:
        raise ValueError("search query must not be empty")
    if limit < 1 or limit > 999:
        raise ValueError(f"limit must be between 1 and 999, got {limit}")
    if start < 0:
        raise ValueError(f"start must be >= 0, got {start}")

    params: list[tuple[str, str]] = [("query", q), ("limit", str(limit))]
    if start:
        params.append(("start", str(start)))
    if prefix:
        params.append(("prefix", validate_prefix(prefix)))
    elif prefixes:
        cleaned = [validate_prefix(p) for p in prefixes if p.strip()]
        if cleaned:
            params.append(("prefixes", ",".join(cleaned)))
    if category and category.strip():
        params.append(("category", category.strip()))
    return f"{API_BASE}/search?{urllib.parse.urlencode(params)}"


def build_info_url(prefix: str) -> str:
    """Build the Iconify `/collection` metadata URL for a single prefix."""
    p = validate_prefix(prefix)
    return f"{API_BASE}/collection?{urllib.parse.urlencode([('prefix', p), ('info', 'true')])}"


def build_svg_url(
    prefix: str,
    icon: str,
    *,
    color: str | None = None,
    width: str | None = None,
    height: str | None = None,
) -> str:
    """Build the Iconify standalone SVG URL `https://api.iconify.design/<prefix>/<icon>.svg`."""
    p = validate_prefix(prefix)
    if not PREFIX_RE.match(icon):
        raise ValueError(f"invalid icon name {icon!r}")
    params: list[tuple[str, str]] = []
    if color:
        params.append(("color", color))
    if width:
        params.append(("width", width))
    if height:
        params.append(("height", height))
    base = f"{API_BASE}/{p}/{icon}.svg"
    return f"{base}?{urllib.parse.urlencode(params)}" if params else base


def merge_search_payloads(payloads: list[dict]) -> dict:
    """Merge multiple Iconify `/search` responses, deduplicating icons while preserving order."""
    seen: set[str] = set()
    merged_icons: list[str] = []
    merged_collections: dict[str, dict] = {}
    queries: list[str] = []
    total_reported = 0

    for payload in payloads:
        for icon in payload.get("icons") or []:
            if icon not in seen:
                seen.add(icon)
                merged_icons.append(icon)
        for prefix, meta in (payload.get("collections") or {}).items():
            if prefix not in merged_collections and isinstance(meta, dict):
                merged_collections[prefix] = meta
        req = payload.get("request") or {}
        if isinstance(req, dict) and req.get("query"):
            queries.append(str(req["query"]))
        total_reported += int(payload.get("total") or len(payload.get("icons") or []))

    out: dict = {
        "icons": merged_icons,
        "total": total_reported if len(payloads) <= 1 else len(merged_icons),
        "collections": merged_collections,
    }
    if len(payloads) > 1:
        out["queries"] = queries
        out["raw_total_sum"] = total_reported
    return out


def _local_tag(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1].lower()
    return tag.lower()


def inspect_svg(svg_text: str) -> dict:
    """
    Validate an SVG document for structure, safety, viewBox, and token hygiene.

    Returns:
        {
            "ok": bool,
            "errors": list[str],
            "warnings": list[str],
            "viewBox": str | None,
            "square": bool,
            "primitives": int,
            "uses_current_color": bool,
            "bytes": int,
        }
    """
    errors: list[str] = []
    warnings: list[str] = []
    raw = svg_text or ""
    byte_len = len(raw.encode("utf-8"))

    if not raw.strip():
        return {
            "ok": False,
            "errors": ["empty SVG content"],
            "warnings": [],
            "viewBox": None,
            "square": False,
            "primitives": 0,
            "uses_current_color": False,
            "bytes": byte_len,
        }

    try:
        root = ET.fromstring(raw.strip())
    except ET.ParseError as exc:
        return {
            "ok": False,
            "errors": [f"invalid XML: {exc}"],
            "warnings": [],
            "viewBox": None,
            "square": False,
            "primitives": 0,
            "uses_current_color": False,
            "bytes": byte_len,
        }

    if _local_tag(root.tag) != "svg":
        errors.append(f"root element is <{_local_tag(root.tag)}>, expected <svg>")

    view_box = root.attrib.get("viewBox") or root.attrib.get("viewbox")
    square = False
    if not view_box:
        errors.append("missing viewBox attribute")
    else:
        parts = view_box.replace(",", " ").split()
        if len(parts) != 4:
            errors.append(f"invalid viewBox {view_box!r}; expected 4 numbers")
        else:
            try:
                _, _, w, h = (float(x) for x in parts)
                if w <= 0 or h <= 0:
                    errors.append(f"viewBox dimensions must be positive, got {w}x{h}")
                else:
                    square = abs(w - h) < 1e-6
                    if not square:
                        warnings.append(f"non-square viewBox ({view_box})")
            except ValueError:
                errors.append(f"non-numeric viewBox {view_box!r}")

    primitives = 0
    uses_current_color = False
    hardcoded_hexes: set[str] = set()

    for elem in root.iter():
        tag = _local_tag(elem.tag)
        if tag == "script":
            errors.append("unsafe <script> element found")
        elif tag == "image":
            errors.append("embedded <image> element found; icons must be pure vector")
        if tag in PRIMITIVE_TAGS:
            primitives += 1

        for attr_name, attr_val in elem.attrib.items():
            aname = _local_tag(attr_name)
            aval = attr_val.strip()
            low = aval.lower()
            if aname.startswith("on"):
                errors.append(f"unsafe event handler attribute {attr_name!r}")
            if "javascript:" in low:
                errors.append(f"unsafe javascript: URI in {attr_name!r}")
            if aname in {"fill", "stroke", "color", "stop-color"}:
                if "currentcolor" in low:
                    uses_current_color = True
                for match in HEX_COLOR_RE.findall(aval):
                    hardcoded_hexes.add(match)
            if aname == "style":
                if "currentcolor" in low:
                    uses_current_color = True
                if "javascript:" in low:
                    errors.append("unsafe javascript: reference in style attribute")
                for match in HEX_COLOR_RE.findall(aval):
                    hardcoded_hexes.add(match)

    if primitives == 0:
        errors.append("SVG contains no vector geometry primitives")
    elif primitives > MAX_RECOMMENDED_PRIMITIVES:
        warnings.append(
            f"high primitive count ({primitives} > {MAX_RECOMMENDED_PRIMITIVES}); may blur at 16px"
        )

    if hardcoded_hexes and not uses_current_color:
        warnings.append(
            f"hardcoded hex color(s) ({', '.join(sorted(hardcoded_hexes)[:4])}) instead of currentColor"
        )

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "viewBox": view_box,
        "square": square,
        "primitives": primitives,
        "uses_current_color": uses_current_color,
        "bytes": byte_len,
    }


def _collection_badge(prefix: str, meta: dict) -> str:
    title = meta.get("name") or prefix
    lic = (meta.get("license") or {}).get("spdx") or (meta.get("license") or {}).get("title") or "unknown"
    cnt = meta.get("total", "?")
    grid = meta.get("height")
    parts = [f"{cnt} icons"]
    if grid:
        parts.append(f"{grid}px")
    parts.append(f"license: {lic}")
    return f"[{prefix}] {title} ({', '.join(parts)})"


def format_search_result(payload: dict) -> str:
    """Format an Iconify `/search` JSON response (single or multi-prefix) cleanly."""
    icons = payload.get("icons") or []
    total = payload.get("total", len(icons))
    collections = payload.get("collections") or {}
    grouped: dict[str, list[str]] = {}
    for icon in icons:
        prefix = icon.split(":", 1)[0] if ":" in icon else "other"
        grouped.setdefault(prefix, []).append(icon)

    queries = payload.get("queries")
    header = f"Found {len(icons)} unique candidate(s)"
    if queries:
        header += f" across {len(queries)} queries ({', '.join(queries)})"
    else:
        header += f" (total {total})"
    lines = [header + ":"]

    if len(grouped) > 1:
        for prefix, items in grouped.items():
            meta = collections.get(prefix, {})
            lines.append(f"\n{_collection_badge(prefix, meta)} — {len(items)} match(es):")
            for icon in items:
                lines.append(f"  - {icon}")
    else:
        for icon in icons:
            prefix = icon.split(":", 1)[0] if ":" in icon else ""
            meta = collections.get(prefix, {})
            lic = (meta.get("license") or {}).get("spdx") or (meta.get("license") or {}).get("title") or ""
            grid = meta.get("height")
            details = []
            if grid:
                details.append(f"{grid}px")
            if lic:
                details.append(lic)
            suffix = f"  [{', '.join(details)}]" if details else ""
            lines.append(f"  - {icon}{suffix}")

        if collections:
            lines.append("\nCollections:")
            for prefix, meta in sorted(collections.items()):
                lines.append(f"  {_collection_badge(prefix, meta)}")
    return "\n".join(lines)


def format_collection_info(prefix: str, payload: dict) -> str:
    """Format an Iconify `/collection` JSON response."""
    info = payload.get("info") or {}
    name = info.get("name") or payload.get("title") or prefix
    total = info.get("total") or payload.get("total") or "?"
    lic_obj = info.get("license") or {}
    lic = lic_obj.get("spdx") or lic_obj.get("title") or "unknown"
    author = (info.get("author") or {}).get("name") or "unknown"
    height = info.get("height") or "?"
    categories = payload.get("categories") or {}
    lines = [
        f"Collection: {prefix} ({name})",
        f"Total icons: {total}",
        f"Grid height: {height}",
        f"License:     {lic}",
        f"Author:      {author}",
    ]
    if isinstance(categories, dict) and categories:
        cat_summary = ", ".join(f"{k} ({len(v)})" for k, v in list(categories.items())[:12])
        lines.append(f"Categories:  {cat_summary}")
    samples = info.get("samples") or []
    if samples:
        lines.append(f"Samples:     {', '.join(f'{prefix}:{s}' for s in samples[:8])}")
    return "\n".join(lines)


def _http_get_text(url: str, timeout: int = DEFAULT_TIMEOUT) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "DesignKit-icon-search/1.0 (+https://github.com/impeterwayne/DesignKit)",
            "Accept": "application/json, image/svg+xml, text/plain",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"HTTP {exc.code} from {url}: {exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"network error fetching {url}: {exc.reason}") from exc


def cmd_search(args: argparse.Namespace) -> int:
    prefixes = [p.strip() for p in args.prefixes.split(",") if p.strip()] if args.prefixes else None
    payloads: list[dict] = []
    for query in args.queries:
        url = build_search_url(
            query,
            prefix=args.prefix,
            prefixes=prefixes,
            limit=args.limit,
            start=args.start,
            category=args.category,
        )
        payloads.append(json.loads(_http_get_text(url)))

    payload = payloads[0] if len(payloads) == 1 else merge_search_payloads(payloads)
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(format_search_result(payload))
    return 0


def cmd_info(args: argparse.Namespace) -> int:
    prefix = validate_prefix(args.prefix)
    payload = json.loads(_http_get_text(build_info_url(prefix)))
    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        print(format_collection_info(prefix, payload))
    return 0


def cmd_fetch(args: argparse.Namespace) -> int:
    prefix, icon = parse_icon_id(args.icon_id)
    url = build_svg_url(
        prefix, icon, color=args.color, width=args.width, height=args.height
    )
    svg_text = _http_get_text(url)
    report = inspect_svg(svg_text)
    if not report["ok"]:
        print(
            f"error: fetched SVG for {prefix}:{icon} failed validation: {'; '.join(report['errors'])}",
            file=sys.stderr,
        )
        return 1

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(svg_text if svg_text.endswith("\n") else svg_text + "\n", encoding="utf-8")
        print(
            f"wrote {out_path}  source=iconify:{prefix}:{icon}  "
            f"viewBox={report['viewBox']}  primitives={report['primitives']}  bytes={report['bytes']}"
        )
        for warn in report["warnings"]:
            print(f"warning: {warn}", file=sys.stderr)
    else:
        sys.stdout.write(svg_text)
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    path = Path(args.svg_path)
    if not path.is_file():
        print(f"error: file not found: {path}", file=sys.stderr)
        return 1
    report = inspect_svg(path.read_text(encoding="utf-8"))
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        status = "OK" if report["ok"] else "FAIL"
        print(
            f"{status}: {path}  viewBox={report['viewBox']}  square={report['square']}  "
            f"primitives={report['primitives']}  currentColor={report['uses_current_color']}"
        )
        for err in report["errors"]:
            print(f"  ERROR: {err}", file=sys.stderr)
        for warn in report["warnings"]:
            print(f"  WARN:  {warn}", file=sys.stderr)
    return 0 if report["ok"] else 1


def run_self_test() -> int:
    """Offline deterministic fixture suite (no network calls)."""
    passed = 0

    def check(cond: bool, label: str) -> None:
        nonlocal passed
        if not cond:
            raise AssertionError(f"fixture failed: {label}")
        passed += 1

    # 1. parse_icon_id
    check(parse_icon_id("lucide:settings") == ("lucide", "settings"), "basic id")
    check(parse_icon_id("iconify:material-symbols:home-outline") == ("material-symbols", "home-outline"), "prefixed id")
    for bad in ("", "lucide", "Lucide:Settings", "lucide:bad name", "../etc:passwd", "a:b:c"):
        raised = False
        try:
            parse_icon_id(bad)
        except ValueError:
            raised = True
        check(raised, f"reject invalid id {bad!r}")

    # 2. URL builders
    s_url = build_search_url("gear", prefix="lucide", limit=12)
    check("query=gear" in s_url and "prefix=lucide" in s_url and "limit=12" in s_url, "search url")
    i_url = build_info_url("tabler")
    check(i_url.endswith("/collection?prefix=tabler&info=true"), "info url")
    v_url = build_svg_url("lucide", "home", color="currentColor", width="24")
    check(v_url.startswith(f"{API_BASE}/lucide/home.svg?") and "width=24" in v_url, "svg url")

    # 3. CLI multi-query parser
    parsed_multi = build_parser().parse_args(["search", "flame", "fire", "zap", "--prefix", "lucide"])
    check(parsed_multi.queries == ["flame", "fire", "zap"] and parsed_multi.prefix == "lucide", "multi-query parse")

    # 4. merge_search_payloads & format_search_result (single + multi-prefix grouped)
    p1 = {
        "icons": ["lucide:flame", "lucide:sparkles"],
        "total": 2,
        "request": {"query": "flame"},
        "collections": {
            "lucide": {"name": "Lucide", "total": 1500, "height": 24, "license": {"spdx": "ISC"}}
        },
    }
    p2 = {
        "icons": ["lucide:flame", "lucide:zap", "tabler:flame"],
        "total": 3,
        "request": {"query": "zap"},
        "collections": {
            "lucide": {"name": "Lucide", "total": 1500, "height": 24, "license": {"spdx": "ISC"}},
            "tabler": {"name": "Tabler Icons", "total": 5500, "height": 24, "license": {"spdx": "MIT"}},
        },
    }
    merged = merge_search_payloads([p1, p2])
    check(
        merged["icons"] == ["lucide:flame", "lucide:sparkles", "lucide:zap", "tabler:flame"]
        and set(merged["collections"]) == {"lucide", "tabler"}
        and merged["queries"] == ["flame", "zap"],
        "merge_search_payloads dedup & collections",
    )

    formatted_single = format_search_result(p1)
    check("lucide:flame" in formatted_single and "ISC" in formatted_single and "Lucide" in formatted_single, "format single search")

    formatted_multi = format_search_result(merged)
    check(
        "[lucide] Lucide" in formatted_multi
        and "[tabler] Tabler Icons" in formatted_multi
        and "across 2 queries (flame, zap)" in formatted_multi,
        "format grouped multi-prefix search",
    )

    # 5. inspect_svg valid
    good_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
        'fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"/></svg>'
    )
    rep_good = inspect_svg(good_svg)
    check(rep_good["ok"] and rep_good["square"] and rep_good["uses_current_color"] and not rep_good["warnings"], "good svg")

    # 6. inspect_svg warnings (hardcoded hex + non-square + high primitives)
    paths = "".join('<path d="M0 0h1"/>' for _ in range(22))
    warn_svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 16" fill="#FF0000">{paths}</svg>'
    rep_warn = inspect_svg(warn_svg)
    check(rep_warn["ok"] and not rep_warn["square"] and len(rep_warn["warnings"]) == 3, "warn svg")

    # 7. inspect_svg errors (empty, bad xml, missing viewBox, script, event handler, embedded image)
    check(not inspect_svg("")["ok"], "empty svg")
    check(not inspect_svg("<svg><broken")["ok"], "malformed xml")
    check(not inspect_svg('<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0"/></svg>')["ok"], "missing viewBox")
    check(not inspect_svg('<svg viewBox="0 0 24 24"><script>alert(1)</script><path d="M0 0"/></svg>')["ok"], "script tag")
    check(not inspect_svg('<svg viewBox="0 0 24 24" onload="x()"><path d="M0 0"/></svg>')["ok"], "onload attr")
    check(not inspect_svg('<svg viewBox="0 0 24 24"><image href="x.png"/></svg>')["ok"], "image tag")

    print(f"search_icons.py self-test: {passed}/{passed} fixtures passed")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Iconify CLI search/fetch fallback and SVG validator for DesignKit."
    )
    parser.add_argument("--self-test", action="store_true", help="run offline fixture tests and exit")
    sub = parser.add_subparsers(dest="command")

    p_search = sub.add_parser("search", help="search Iconify icons via api.iconify.design")
    p_search.add_argument("queries", nargs="+", help="one or more search keywords / synonyms")
    p_search.add_argument("--prefix", help="restrict to one icon set prefix (e.g. lucide)")
    p_search.add_argument("--prefixes", help="comma-separated prefixes to restrict search")
    p_search.add_argument("--limit", type=int, default=15, help="max icons per query (default: 15)")
    p_search.add_argument("--start", type=int, default=0, help="pagination offset")
    p_search.add_argument("--category", help="optional Iconify category filter")
    p_search.add_argument("--json", action="store_true", help="print raw JSON response")

    p_info = sub.add_parser("info", help="inspect collection metadata for one prefix")
    p_info.add_argument("prefix", help="icon set prefix (e.g. lucide, tabler, ph)")
    p_info.add_argument("--json", action="store_true", help="print raw JSON response")

    p_fetch = sub.add_parser("fetch", help="download and validate a standalone SVG from Iconify")
    p_fetch.add_argument("icon_id", help="icon ID as <prefix>:<icon>")
    p_fetch.add_argument("-o", "--output", help="write validated SVG to file (default: stdout)")
    p_fetch.add_argument("--color", help="optional Iconify color query parameter")
    p_fetch.add_argument("--width", help="optional Iconify width query parameter")
    p_fetch.add_argument("--height", help="optional Iconify height query parameter")

    p_check = sub.add_parser("check", help="validate a local SVG file")
    p_check.add_argument("svg_path", help="path to local .svg file")
    p_check.add_argument("--json", action="store_true", help="print JSON report")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()
    if not args.command:
        parser.print_help()
        return 2

    try:
        if args.command == "search":
            return cmd_search(args)
        if args.command == "info":
            return cmd_info(args)
        if args.command == "fetch":
            return cmd_fetch(args)
        if args.command == "check":
            return cmd_check(args)
    except (ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
