"""Show LilyPond in place of the Koillection name on pages served by the sidecar."""

from __future__ import annotations

import json
import re

BRAND = "LilyPond"

_TITLE_RE = re.compile(r"(<title>)([^<]*)(</title>)", re.IGNORECASE)
_META_RE = re.compile(
    r'(<meta\b[^>]*(?:property|name)="(?:og:title|og:site_name|twitter:title|apple-mobile-web-app-title)"[^>]*content=")Koillection(")',
    re.IGNORECASE,
)


def rebrand_html(page: str) -> str:
    """Replace the visible Koillection name. Leave image paths and URLs alone."""
    page = page.replace("<span>Koillection</span>", f"<span>{BRAND}</span>")
    page = page.replace("Welcome to Koillection", f"Welcome to {BRAND}")
    page = page.replace('alt="Koillection logo"', f'alt="{BRAND} logo"')
    page = _META_RE.sub(rf"\1{BRAND}\2", page)

    def _title(match: re.Match[str]) -> str:
        return match.group(1) + match.group(2).replace("Koillection", BRAND) + match.group(3)

    return _TITLE_RE.sub(_title, page)


def rebrand_manifest(body: bytes) -> bytes:
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return body
    if not isinstance(data, dict):
        return body
    changed = False
    for key in ("name", "short_name"):
        if data.get(key) == "Koillection":
            data[key] = BRAND
            changed = True
    if not changed:
        return body
    return json.dumps(data, indent=2).encode("utf-8") + b"\n"
