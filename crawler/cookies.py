"""
Cookie loader and sanitizer module.
Converts browser/extension cookie exports into Playwright / Crawl4AI compliant cookie dictionaries.
"""

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

logger = logging.getLogger("crawler.cookies")


def sanitize_cookie(raw: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Sanitize a single raw cookie dictionary into Playwright/Crawl4AI format.
    
    Playwright cookie schema:
    - name (str, required)
    - value (str, required)
    - url (str, optional)
    - domain (str, optional)
    - path (str, optional)
    - expires (float, optional, unix timestamp)
    - httpOnly (bool, optional)
    - secure (bool, optional)
    - sameSite ("Strict" | "Lax" | "None", optional)
    """
    if not isinstance(raw, dict):
        return None

    name = raw.get("name")
    value = raw.get("value")

    if not name or value is None:
        return None

    cookie: Dict[str, Any] = {
        "name": str(name),
        "value": str(value),
    }

    # Domain & Path
    domain = raw.get("domain")
    if domain:
        cookie["domain"] = str(domain)
    
    path = raw.get("path")
    if path:
        cookie["path"] = str(path)
    else:
        cookie["path"] = "/"

    # Security flags
    if "secure" in raw:
        cookie["secure"] = bool(raw["secure"])
    if "httpOnly" in raw:
        cookie["httpOnly"] = bool(raw["httpOnly"])

    # Expiration timestamp
    expires = raw.get("expirationDate") or raw.get("expires")
    if expires is not None:
        try:
            cookie["expires"] = float(expires)
        except (ValueError, TypeError):
            pass

    # SameSite policy normalization
    same_site = raw.get("sameSite")
    if same_site:
        same_site_str = str(same_site).strip().lower()
        if "strict" in same_site_str:
            cookie["sameSite"] = "Strict"
        elif "lax" in same_site_str:
            cookie["sameSite"] = "Lax"
        elif "none" in same_site_str or "no_restriction" in same_site_str:
            cookie["sameSite"] = "None"
        # If "unspecified" or unrecognized, leave unset for browser default

    return cookie


def load_cookies(file_path: Union[str, Path]) -> List[Dict[str, Any]]:
    """
    Load and sanitize cookies from a JSON file.
    
    Args:
        file_path: Path to the cookie JSON file.
        
    Returns:
        List of sanitized cookie dicts.
    """
    path = Path(file_path)
    if not path.exists():
        logger.warning(f"Cookie file not found at: {path}")
        return []

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        if not isinstance(data, list):
            logger.warning(f"Expected list of cookies in {path}, got {type(data).__name__}")
            return []

        sanitized_cookies = []
        for item in data:
            c = sanitize_cookie(item)
            if c:
                sanitized_cookies.append(c)

        logger.info(f"Loaded {len(sanitized_cookies)} valid cookies from {path.name}")
        return sanitized_cookies

    except Exception as e:
        logger.error(f"Failed to load cookies from {path}: {e}")
        return []
