"""Temporary List/Grid switch for owner collection pages."""

from __future__ import annotations

import html
import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qsl, urlencode

from koillection_mcp.client import KoillectionClient

COLLECTION_PAGE_RE = re.compile(r"^/collections/([0-9a-fA-F-]{36})(?:/items)?/?$")
GRID_START = '<div id="collection-items" class="grid-container-items">'
LIST_START = '<table class="highlight items-table"'
DIV_RE = re.compile(r"<div\b[^>]*>|</div>", re.IGNORECASE)
ITEM_LINK_RE = re.compile(r'href="/items/([0-9a-fA-F-]{36})"')
TITLE_RE = re.compile(r'data-title="([^"]*)"')
IMG_RE = re.compile(r"<img\b[^>]*>", re.IGNORECASE)
SRC_RE = re.compile(r'\bsrc="([^"]*)"')
CHIP_RE = re.compile(r'<span class="tag chip">x(\d+)</span>')
QTY_RE = re.compile(r'data-column="koi-quantity">\s*<span data-value="(\d+)"')
OWNED_CELL_RE = re.compile(
    r'data-column="Owned"[^>]*>.*?checkbox-value" data-value="([^"]*)"',
    re.DOTALL,
)
OWNED_TRUE = {"1", "true", "True"}

DELETE_MESSAGE = "Are you sure you want to delete this item ? It will be permanently lost..."

STYLE = """
<style id="lilypond-view-switch-style">
.lilypond-view-toolbar { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 0.6rem; margin: 0 0 1rem; }
.lilypond-view-switch { display: flex; justify-content: flex-end; gap: 0.5rem; margin: 0; }
.lilypond-view-switch a {
  display: inline-flex; align-items: center; gap: 0.35rem;
  padding: 0.3rem 0.8rem; border-radius: 4px; border: 1px solid #26a69a;
  color: #26a69a; background: transparent;
  font-size: 0.95rem; line-height: 1.4; text-decoration: none;
}
.lilypond-view-switch a:hover { background: rgba(38, 166, 154, 0.15); }
.lilypond-view-switch a.is-active { background: #26a69a; color: #fff; font-weight: 600; }
</style>
"""


@dataclass
class PageItem:
    id: str
    name: str
    thumb: str | None
    loaned: bool = False
    quantity: int | None = None


def collection_id_from_path(path: str) -> str | None:
    match = COLLECTION_PAGE_RE.match(path)
    return match.group(1) if match else None


def normalize_view(value: str | None) -> str | None:
    lowered = (value or "").strip().lower()
    return lowered if lowered in {"list", "grid"} else None


def normalize_owned(value: str | None) -> str | None:
    lowered = (value or "").strip().lower().replace("_", "-")
    if lowered in {"owned", "1"}:
        return "owned"
    if lowered in {"not-owned", "notowned", "0"}:
        return "not-owned"
    return None


def _esc(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _find_items_block(page: str) -> tuple[str, int, int] | None:
    start = page.find(GRID_START)
    if start != -1:
        depth = 0
        for match in DIV_RE.finditer(page, start):
            depth += -1 if match.group(0).startswith("</") else 1
            if depth == 0:
                return "grid", start, match.end()
        return None
    start = page.find(LIST_START)
    if start != -1:
        end = page.find("</table>", start)
        if end != -1:
            return "list", start, end + len("</table>")
    return None


def _parse_items(mode: str, block: str) -> list[PageItem]:
    marker = '<div data-filter-target="element"' if mode == "grid" else '<tr class="list-element'
    items: list[PageItem] = []
    for chunk in block.split(marker)[1:]:
        link = ITEM_LINK_RE.search(chunk)
        title = TITLE_RE.search(chunk)
        if not link or not title:
            return []
        thumb = None
        loaned = False
        img = IMG_RE.search(chunk)
        if img:
            src = SRC_RE.search(img.group(0))
            if src:
                thumb = html.unescape(src.group(1))
            loaned = "loaned" in img.group(0)
        qty = (CHIP_RE if mode == "grid" else QTY_RE).search(chunk)
        items.append(
            PageItem(
                id=link.group(1),
                name=html.unescape(title.group(1)),
                thumb=thumb,
                loaned=loaned,
                quantity=int(qty.group(1)) if qty else None,
            )
        )
    return items


def _page_href(path: str, query: str, *, view: str | None = None, owned: str | None = None) -> str:
    params = [
        (k, v)
        for k, v in parse_qsl(query, keep_blank_values=True)
        if k not in {"itemsView", "itemsOwned"}
    ]
    if view:
        params.append(("itemsView", view))
    if owned:
        params.append(("itemsOwned", owned))
    encoded = urlencode(params)
    return f"{path}?{encoded}" if encoded else path


def _switch_link(href: str, label: str, active: bool, icon: str | None = None) -> str:
    current = ' class="is-active" aria-current="true"' if active else ""
    glyph = f'<i class="fa fa-{icon} fa-fw" aria-hidden="true"></i>' if icon else ""
    return f'<a href="{_esc(href)}"{current} title="{_esc(label)}">{glyph}{_esc(label)}</a>'


def _buttons(path: str, query: str, active_view: str, owned_filter: str | None, show_owned: bool) -> str:
    current_view = normalize_view(
        dict(parse_qsl(query, keep_blank_values=True)).get("itemsView")
    ) or active_view
    parts = ['<div class="lilypond-view-toolbar">']
    if show_owned:
        parts.append('<div class="lilypond-view-switch" role="group" aria-label="Owned filter">')
        for value, label in ((None, "All"), ("owned", "Owned"), ("not-owned", "Not owned")):
            parts.append(
                _switch_link(
                    _page_href(path, query, view=current_view, owned=value),
                    label,
                    owned_filter == value,
                )
            )
        parts.append("</div>")
    parts.append('<div class="lilypond-view-switch" role="group" aria-label="Item view">')
    for view, icon, label in (("grid", "th", "Grid"), ("list", "list", "List")):
        parts.append(
            _switch_link(
                _page_href(path, query, view=view, owned=owned_filter),
                label,
                view == active_view,
                icon,
            )
        )
    parts.append("</div></div>")
    return "".join(parts)


def _render_grid(items: list[PageItem], show_names: bool, show_qty: bool) -> str:
    out = [GRID_START]
    for item in items:
        name = _esc(item.name)
        src = _esc(item.thumb or "/build/images/default.png")
        loaned = "loaned" if item.loaned else ""
        chip = ""
        if show_qty and item.quantity and item.quantity > 1:
            chip = f'<span class="tag chip">x{item.quantity}</span>'
        out.append(
            f'<div data-filter-target="element" data-title="{name}">'
            '<div class="collection-item element valign-wrapper">'
            f'<a href="/items/{item.id}"><img src="{src}" loading="lazy" title="{name}" class="{loaned}">{chip}</a>'
            "</div>"
            + (f'<span class="item-name">{name}</span>' if show_names else "")
            + "</div>"
        )
    out.append("</div>")
    return "".join(out)


def _format_price(value: Any, currency: str | None) -> str:
    if value in (None, ""):
        return "-"
    try:
        amount = float(value)
    except (TypeError, ValueError):
        return _esc(value)
    code = (currency or "").upper()
    symbols = {"USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥"}
    if code in symbols:
        digits = 0 if code == "JPY" else 2
        return f"{symbols[code]}{amount:,.{digits}f}"
    return f"{amount:,.2f} {_esc(code)}".strip()


def _format_datum(datum: dict[str, Any] | None) -> str:
    if not datum:
        return '<span data-value=""></span>-'
    dtype = datum.get("type")
    value = datum.get("value")
    if dtype == "checkbox":
        icon = "check font-green" if str(value) in {"1", "true", "True"} else "close font-red"
        return f'<span class="checkbox-value" data-value="{_esc(value)}" data-type="number"><i class="fa fa-{icon} fa-fw"></i></span>'
    if dtype == "price":
        return f'<span data-value="{_esc(value)}" data-type="number"></span>{_format_price(value, datum.get("currency"))}'
    if dtype in {"number", "rating"}:
        return f'<span data-value="{_esc(value)}" data-type="number"></span>{_esc(value)}'
    if dtype == "link":
        text = str(value or "")
        short = text if len(text) <= 50 else text[:50] + "..."
        href = _esc(text) if text.lower().startswith(("http://", "https://")) else "#"
        return f'<span data-value="{_esc(text)}" data-type="string"></span><a href="{href}" target="_blank" rel="noopener">{_esc(short)}</a>'
    if dtype in {"list", "choice-list"}:
        values = value
        if isinstance(values, str):
            try:
                values = json.loads(values)
            except ValueError:
                values = [values]
        values = [str(v) for v in (values or [])]
        marker = f'<span data-value="{_esc("".join(values))}" data-type="string"></span>'
        if len(values) > 1:
            return marker + '<ul class="datum-list">' + "".join(f"<li>{_esc(v)}</li>" for v in values) + "</ul>"
        return marker + (_esc(values[0]) if values else "")
    text = _esc(value)
    shown = text.replace("\n", "<br>") if dtype == "textarea" else text
    return f'<span data-value="{text}" data-type="string"></span>{shown}'


def _sorter(column: str, active: bool = False) -> str:
    col = _esc(column)
    up = "active" if active else ""
    return (
        "<span>"
        f'<i class="fa fa-long-arrow-up {up}" data-column="{col}" data-direction="asc" data-action="click->table#sort" data-table-target="sorter"></i> '
        f'<i class="fa fa-long-arrow-down" data-column="{col}" data-direction="desc" data-action="click->table#sort" data-table-target="sorter"></i>'
        "</span>"
    )


def _render_list(
    items: list[PageItem],
    cfg: dict[str, Any],
    data: dict[str, dict[str, dict[str, Any]]],
    visibility_html: str,
) -> str:
    columns = [str(c) for c in cfg.get("columns") or []]
    # Without configured columns, fall back to a plain picture-and-name list.
    show_qty = bool(columns) and bool(cfg.get("showItemQuantities"))
    show_vis = bool(columns) and bool(cfg.get("showVisibility")) and bool(visibility_html)
    show_actions = bool(columns) and bool(cfg.get("showActions"))

    out = ['<table class="highlight items-table" data-controller="table"><thead><tr><th></th>']
    out.append(f"<th>Name {_sorter('name', not cfg.get('sortingProperty'))}</th>")
    if show_qty:
        out.append(f"<th>Quantity {_sorter('koi-quantity')}</th>")
    for column in columns:
        out.append(f'<th class="center hide-on-small-and-down">{_esc(column)} {_sorter(column)}</th>')
    if show_vis:
        out.append('<th class="center">Visibility</th>')
    if show_actions:
        out.append('<th class="center">Actions</th>')
    out.append("</tr></thead><tbody>")

    for item in items:
        link = f"/items/{item.id}"
        anchor = f'<a class="table-link" href="{link}"></a>'
        name = _esc(item.name)
        short = _esc(item.name if len(item.name) <= 50 else item.name[:50] + "...")
        thumb = ""
        if item.thumb and not item.thumb.endswith("/build/images/default.png"):
            loaned = "loaned" if item.loaned else ""
            thumb = f'<img src="{_esc(item.thumb)}" loading="lazy" class="{loaned}">'
        out.append(
            f'<tr class="list-element resize-element" data-title="{name}" data-filter-target="element">'
            f"<td>{anchor}{thumb}</td>"
            f'<td data-column="name"><span data-value="{name}" data-type="string">{anchor}{short}</span></td>'
        )
        if show_qty:
            qty = item.quantity or 1
            out.append(f'<td data-column="koi-quantity"><span data-value="{qty}" data-type="number">{anchor}{qty}</span></td>')
        row = data.get(item.id, {})
        for column in columns:
            datum = row.get(column)
            cell_anchor = "" if datum and datum.get("type") == "link" else anchor
            out.append(
                f'<td class="center hide-on-small-and-down" data-column="{_esc(column)}">{cell_anchor}{_format_datum(datum)}</td>'
            )
        if show_vis:
            out.append(f'<td class="center">{visibility_html}</td>')
        if show_actions:
            out.append(
                '<td class="table-actions center">'
                f'<a href="{link}/edit" title="Edit"><i class="fa fa-pencil fa-fw"></i></a> '
                f'<a href="#modal-delete" class="modal-trigger button" title="Delete" data-path="{link}/delete" '
                f'data-message="{_esc(DELETE_MESSAGE)}"><i class="fa fa-trash fa-fw"></i></a></td>'
            )
        out.append("</tr>")
    out.append("</tbody></table>")
    return "".join(out)


def _is_owned(datum: dict[str, Any] | None) -> bool:
    return bool(datum) and datum.get("type") == "checkbox" and str(datum.get("value")) in OWNED_TRUE


def _owned_flags_from_list(block: str, items: list[PageItem]) -> dict[str, bool] | None:
    if 'data-column="Owned"' not in block:
        return None
    flags: dict[str, bool] = {}
    marker = '<tr class="list-element'
    chunks = block.split(marker)[1:]
    if len(chunks) != len(items):
        return None
    for item, chunk in zip(items, chunks, strict=True):
        match = OWNED_CELL_RE.search(chunk)
        flags[item.id] = bool(match) and match.group(1) in OWNED_TRUE
    return flags


def _item_has_owned_checkbox(client: KoillectionClient, item: PageItem) -> bool:
    rows = client.get_all_members(f"/api/items/{item.id}/data")
    return any(
        isinstance(row, dict) and row.get("label") == "Owned" and row.get("type") == "checkbox"
        for row in rows
    )


def _owned_flags_from_data(data: dict[str, dict[str, dict[str, Any]]], items: list[PageItem]) -> dict[str, bool]:
    return {item.id: _is_owned(data.get(item.id, {}).get("Owned")) for item in items}


def _load_data(client: KoillectionClient, items: list[PageItem]) -> dict[str, dict[str, dict[str, Any]]]:
    client._auth_headers()  # log in once before fanning out

    def fetch(item: PageItem) -> tuple[str, dict[str, dict[str, Any]]]:
        rows = client.get_all_members(f"/api/items/{item.id}/data")
        return item.id, {str(d.get("label")): d for d in rows if isinstance(d, dict)}

    with ThreadPoolExecutor(max_workers=8) as pool:
        return dict(pool.map(fetch, items))


def enhance_collection_html(
    page: str,
    *,
    path: str,
    query: str,
    items_view: str | None,
    items_owned: str | None,
    username: str,
) -> str:
    collection_id = collection_id_from_path(path)
    if collection_id is None or "lilypond-view-switch" in page:
        return page
    # Only enhance pages rendered for the account the sidecar is logged in as.
    if f"/user/{username}/collections/{collection_id}" not in page:
        return page
    found = _find_items_block(page)
    if found is None:
        return page
    saved, start, end = found
    block = page[start:end]
    active = saved
    replacement = block
    owned_filter = items_owned
    show_owned = False
    items = _parse_items(saved, block)
    client: KoillectionClient | None = None

    try:
        data: dict[str, dict[str, dict[str, Any]]] = {}
        owned_flags = _owned_flags_from_list(block, items) if saved == "list" else None
        if owned_flags is not None:
            show_owned = True
        elif items:
            client = KoillectionClient()
            show_owned = _item_has_owned_checkbox(client, items[0])

        if not show_owned:
            owned_filter = None

        visible = items
        need_render = bool(items_view and items_view != saved)
        if show_owned and owned_filter and items:
            if owned_flags is None:
                if client is None:
                    client = KoillectionClient()
                data = _load_data(client, items)
                owned_flags = _owned_flags_from_data(data, items)
            want_owned = owned_filter == "owned"
            visible = [item for item in items if owned_flags.get(item.id, False) == want_owned]
            need_render = True

        if need_render and items:
            if client is None:
                client = KoillectionClient()
            collection = client.get(f"/api/collections/{collection_id}")
            cfg = collection.get("itemsDisplayConfiguration") or {}
            target_view = items_view or saved
            if target_view == "grid":
                show_names = True
                owner = collection.get("owner")
                if isinstance(owner, str):
                    user = client.get(owner)
                    show_names = bool(user.get("displayItemsNameInGridView", True))
                replacement = _render_grid(visible, show_names, bool(cfg.get("showItemQuantities")))
            else:
                if cfg.get("columns") and not data:
                    data = _load_data(client, visible)
                vis = re.search(r'<span class="visibility"[^>]*>.*?</span>', page, re.DOTALL)
                replacement = _render_list(visible, cfg, data, vis.group(0) if vis else "")
            active = target_view
    except Exception:  # noqa: BLE001 - fall back to the stock view
        replacement = block
        active = saved
        owned_filter = None
    finally:
        if client is not None:
            client.close()

    updated = page[:start] + _buttons(path, query, active, owned_filter, show_owned) + replacement + page[end:]
    return updated.replace("</head>", STYLE + "</head>", 1)
