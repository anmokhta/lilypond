"""Hover details for grid-view collection pages."""

from __future__ import annotations

import html
import json
import re
import threading
from typing import Any

from koillection_mcp.client import KoillectionClient

UUID_RE = re.compile(r"^[0-9a-fA-F-]{36}$")
SKIPPED_TYPES = {"textarea", "image", "file", "video", "section", "blank-line"}
LONG_LABELS = {"note", "notes", "description", "descriptions"}
CURRENCY_SYMBOLS = {"USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥"}

_client_lock = threading.Lock()
_client: KoillectionClient | None = None

BUTTON = (
    '<a href="#" id="lilypond-details-toggle" role="button" aria-pressed="false" '
    'title="Show item details on hover">'
    '<i class="fa fa-eye fa-fw" aria-hidden="true"></i>Details</a>'
)

STYLE = """
<style id="lilypond-details-style">
.lilypond-details {
  position: fixed; z-index: 10000; display: none; pointer-events: none;
  max-width: min(22rem, calc(100vw - 16px)); max-height: calc(100vh - 16px); overflow: hidden;
  padding: 0.7rem 0.9rem; border-radius: 8px; border: 1px solid #26a69a;
  background: #222; color: #ddd; box-shadow: 0 6px 20px rgba(0, 0, 0, 0.45);
  font-size: 0.9rem; line-height: 1.35; text-align: left;
}
.lilypond-details.is-open { display: block; }
.lilypond-details-title { color: #26a69a; font-weight: 600; margin-bottom: 0.4rem; }
.lilypond-details-fields { display: grid; grid-template-columns: auto 1fr; gap: 0.2rem 0.8rem; margin: 0; }
.lilypond-details-fields dt { opacity: 0.7; }
.lilypond-details-fields dd { margin: 0; overflow-wrap: anywhere; }
.lilypond-details-note { opacity: 0.7; }
</style>
"""

SCRIPT = r"""
<script id="lilypond-details-script">
(function () {
  var KEY = "lilypond-grid-details";

  function setup() {
    var toggle = document.getElementById("lilypond-details-toggle");
    var grid = document.getElementById("collection-items");
    if (!toggle || !grid) return;
    var collection = toggle.dataset.collection;
    var box = document.createElement("div");
    box.className = "lilypond-details";
    box.setAttribute("role", "tooltip");
    document.body.appendChild(box);

    var cache = {};
    var current = null;
    var timer = null;
    var enabled = false;
    try { enabled = sessionStorage.getItem(KEY) === "1"; } catch (e) {}

    function syncTitles() {
      grid.querySelectorAll("img").forEach(function (img) {
        if (enabled && img.hasAttribute("title")) {
          img.dataset.lilypondTitle = img.getAttribute("title");
          img.removeAttribute("title");
        } else if (!enabled && img.dataset.lilypondTitle !== undefined) {
          img.setAttribute("title", img.dataset.lilypondTitle);
          delete img.dataset.lilypondTitle;
        }
      });
    }

    function render() {
      toggle.classList.toggle("is-active", enabled);
      toggle.setAttribute("aria-pressed", enabled ? "true" : "false");
      syncTitles();
      if (!enabled) hide();
    }

    function hide() {
      clearTimeout(timer);
      current = null;
      box.classList.remove("is-open");
    }

    function place(tile) {
      var r = tile.getBoundingClientRect();
      var b = box.getBoundingClientRect();
      var gap = 10, edge = 8;
      var left = r.right + gap;
      if (left + b.width > window.innerWidth - edge) left = r.left - gap - b.width;
      if (left < edge) left = Math.max(edge, Math.min(r.left, window.innerWidth - b.width - edge));
      var top = Math.max(edge, Math.min(r.top, window.innerHeight - b.height - edge));
      box.style.left = left + "px";
      box.style.top = top + "px";
    }

    function fill(tile, data, note) {
      box.textContent = "";
      var title = document.createElement("div");
      title.className = "lilypond-details-title";
      title.textContent = tile.dataset.title || "";
      box.appendChild(title);
      if (data && data.fields.length) {
        var list = document.createElement("dl");
        list.className = "lilypond-details-fields";
        data.fields.forEach(function (field) {
          var dt = document.createElement("dt");
          dt.textContent = field.label;
          var dd = document.createElement("dd");
          dd.textContent = field.value;
          list.appendChild(dt);
          list.appendChild(dd);
        });
        box.appendChild(list);
      } else {
        var line = document.createElement("div");
        line.className = "lilypond-details-note";
        line.textContent = note || "No details";
        box.appendChild(line);
      }
      box.classList.add("is-open");
      place(tile);
    }

    function load(id) {
      if (!cache[id]) {
        cache[id] = fetch("/_lilypond/details/" + collection + "/" + id, { credentials: "same-origin" })
          .then(function (res) {
            if (!res.ok || (res.headers.get("content-type") || "").indexOf("application/json") === -1) {
              throw new Error("unavailable");
            }
            return res.json();
          })
          .catch(function (err) { delete cache[id]; throw err; });
      }
      return cache[id];
    }

    function show(tile) {
      var link = tile.querySelector('a[href^="/items/"]');
      if (!link) return;
      var id = link.getAttribute("href").split("/")[2];
      current = tile;
      timer = setTimeout(function () {
        if (current !== tile) return;
        fill(tile, null, "Loading…");
        load(id).then(function (data) {
          if (current === tile) fill(tile, data);
        }, function () {
          if (current === tile) fill(tile, null, "Details are unavailable");
        });
      }, 150);
    }

    grid.addEventListener("mouseover", function (event) {
      if (!enabled) return;
      var tile = event.target.closest('[data-filter-target="element"]');
      if (!tile || tile === current) return;
      hide();
      show(tile);
    });
    grid.addEventListener("mouseout", function (event) {
      if (current && !current.contains(event.relatedTarget)) hide();
    });
    window.addEventListener("scroll", hide, true);

    toggle.addEventListener("click", function (event) {
      event.preventDefault();
      enabled = !enabled;
      try { sessionStorage.setItem(KEY, enabled ? "1" : "0"); } catch (e) {}
      render();
    });
    render();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", setup);
  } else {
    setup();
  }
})();
</script>
"""


def details_button(collection_id: str) -> str:
    return BUTTON.replace("<a ", f'<a data-collection="{html.escape(collection_id, quote=True)}" ', 1)


def add_hover_details(page: str) -> str:
    if "</body>" not in page:
        return page
    page = page.replace("</head>", STYLE + "</head>", 1)
    return page.replace("</body>", SCRIPT + "</body>", 1)


def _api() -> KoillectionClient:
    global _client
    with _client_lock:
        if _client is None:
            client = KoillectionClient()
            client._auth_headers()
            _client = client
        return _client


def _columns(client: KoillectionClient, collection: str) -> list[str]:
    cfg = client.get(collection).get("itemsDisplayConfiguration") or {}
    return [str(c) for c in cfg.get("columns") or []]


def _format_price(value: Any, currency: str | None) -> str:
    try:
        amount = float(value)
    except (TypeError, ValueError):
        return str(value)
    code = (currency or "").upper()
    if code in CURRENCY_SYMBOLS:
        digits = 0 if code == "JPY" else 2
        return f"{CURRENCY_SYMBOLS[code]}{amount:,.{digits}f}"
    return f"{amount:,.2f} {code}".strip()


def format_value(datum: dict[str, Any]) -> str | None:
    """Plain-text value for the hover box, or None when the field is skipped."""
    dtype = datum.get("type")
    label = str(datum.get("label") or "").strip().lower()
    if dtype in SKIPPED_TYPES or label in LONG_LABELS:
        return None
    value = datum.get("value")
    if dtype == "checkbox":
        return "Yes" if str(value) in {"1", "true", "True"} else "No"
    if value in (None, ""):
        return None
    if dtype == "price":
        return _format_price(value, datum.get("currency"))
    if dtype in {"list", "choice-list"}:
        values = value
        if isinstance(values, str):
            try:
                values = json.loads(values)
            except ValueError:
                values = [values]
        if not isinstance(values, list):
            values = [values]
        text = ", ".join(str(v) for v in values if v not in (None, ""))
        return text or None
    text = str(value).strip()
    return text or None


def select_fields(rows: list[dict[str, Any]], columns: list[str]) -> list[dict[str, str]]:
    ordered = sorted(rows, key=lambda d: d.get("position") or 0)
    if columns:
        by_label = {str(d.get("label")): d for d in ordered}
        ordered = [by_label[c] for c in columns if c in by_label]
    fields = []
    for datum in ordered:
        value = format_value(datum)
        if value is not None:
            fields.append({"label": str(datum.get("label") or ""), "value": value})
    return fields


def item_details(collection_id: str, item_id: str) -> dict[str, Any]:
    client = _api()
    item = client.get(f"/api/items/{item_id}")
    page_collection = f"/api/collections/{collection_id}"
    columns = _columns(client, page_collection)
    own = item.get("collection")
    if not columns and isinstance(own, str) and own != page_collection:
        columns = _columns(client, own)
    rows = [d for d in client.get_all_members(f"/api/items/{item_id}/data") if isinstance(d, dict)]
    return {"name": item.get("name"), "fields": select_fields(rows, columns)}
