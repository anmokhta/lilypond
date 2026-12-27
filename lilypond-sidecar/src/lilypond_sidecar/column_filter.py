"""Column picker for the filter box on collection pages."""

from __future__ import annotations

import html
import re

FILTER_INPUT_RE = re.compile(r'<input\b[^>]*data-action="keyup->filter#filter"[^>]*>', re.IGNORECASE)
HEADER_RE = re.compile(r"<th\b[^>]*>(.*?)</th>", re.DOTALL)
COLUMN_RE = re.compile(r'data-column="([^"]*)"')

STYLE = """
<style id="lilypond-column-filter-style">
.lilypond-filter-group { display: inline-flex; align-items: center; gap: 0.5rem; margin: 20px 10px 3px; max-width: calc(100% - 20px); }
.lilypond-filter-group input#lilypond-filter-input { margin: 0 !important; min-width: 0; }
.lilypond-filter-group select.lilypond-column-filter {
  display: inline-block; width: auto; max-width: 12rem; height: 42px; margin: 0;
  padding: 0 0.9rem; border: none; border-radius: 25px; font-size: 15px;
  background-color: rgba(127, 127, 127, 0.15); color: inherit; cursor: pointer;
}
</style>
"""

SCRIPT = r"""
<script id="lilypond-column-filter-script">
(function () {
  function normalize(value) {
    return String(value || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  }

  function checkboxMatches(cell, query) {
    var on = ["1", "true"].indexOf(String(cell.dataset.value).toLowerCase()) !== -1;
    var words = on ? ["yes", "owned", "true", "1"] : ["no", "not", "not owned", "false", "0"];
    return words.some(function (word) { return word.indexOf(query) === 0; });
  }

  function cellMatches(cell, query) {
    if (!cell) return false;
    var checkbox = cell.querySelector(".checkbox-value");
    if (checkbox) return checkboxMatches(checkbox, query);
    var text = cell.textContent.replace(/\s+/g, " ").trim();
    var marker = cell.querySelector("[data-value]");
    var raw = marker ? marker.dataset.value : "";
    if (text === "-" && !raw) return false;
    if (normalize(text).indexOf(query) !== -1) return true;
    if (marker && marker.dataset.type === "number") return normalize(raw).indexOf(query) !== -1;
    return false;
  }

  function setup() {
    var input = document.getElementById("lilypond-filter-input");
    var select = document.getElementById("lilypond-column-filter");
    var table = document.querySelector("table.items-table");
    var grid = document.getElementById("collection-items");
    var source = document.getElementById("lilypond-filter-source");
    if (!input || !select || !(table || (grid && source))) return;

    var rowsById = {};
    if (source) {
      source.content.querySelectorAll("tbody tr").forEach(function (row) {
        var link = row.querySelector('a[href^="/items/"]');
        if (link) rowsById[link.getAttribute("href").split("/")[2]] = row;
      });
    }

    function rowFor(element) {
      if (table && table.contains(element)) return element;
      if (grid && source && grid.contains(element)) {
        var link = element.querySelector('a[href^="/items/"]');
        return link ? rowsById[link.getAttribute("href").split("/")[2]] || null : null;
      }
      return undefined;
    }

    var look = window.getComputedStyle(input);
    select.style.backgroundColor = look.backgroundColor;
    select.style.color = look.color;
    select.style.height = look.height;
    select.value = "name";

    var defaultPlaceholder = input.placeholder;
    var scope = input.closest('[data-controller~="filter"]') || document;

    function apply() {
      var query = normalize(input.value).trim();
      var column = select.value;
      scope.querySelectorAll('[data-filter-target="element"]').forEach(function (element) {
        var match = true;
        if (query) {
          var row = column !== "name" ? rowFor(element) : undefined;
          if (row === null) {
            match = false;
          } else if (row) {
            var cell = Array.prototype.find.call(row.children, function (td) {
              return td.dataset.column === column;
            });
            match = cellMatches(cell, query);
          } else {
            match = normalize(element.dataset.title).indexOf(query) !== -1;
          }
        }
        element.classList.toggle("hidden", !match);
      });
      window.dispatchEvent(new Event("filter"));
    }

    input.addEventListener("input", apply);
    select.addEventListener("change", function () {
      var label = select.options[select.selectedIndex].text;
      input.placeholder = select.value === "name" ? defaultPlaceholder : "Filter by " + label;
      apply();
    });
    if (input.value) apply();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", setup);
  } else {
    setup();
  }
})();
</script>
"""


def _esc(value: str) -> str:
    return html.escape(value, quote=True)


def list_columns(table: str) -> list[tuple[str, str]]:
    """Return (column key, label) pairs from the list header, Name first."""
    head_end = table.find("</thead>")
    head = table[:head_end] if head_end != -1 else table
    columns: list[tuple[str, str]] = []
    seen: set[str] = set()
    for header in HEADER_RE.findall(head):
        match = COLUMN_RE.search(header)
        if not match:
            continue
        key = html.unescape(match.group(1))
        if key in seen:
            continue
        seen.add(key)
        # The label is the text before the sort arrows.
        label = " ".join(html.unescape(header.split("<", 1)[0]).split()) or key
        columns.append((key, label))
    columns.sort(key=lambda pair: pair[0] != "name")
    if not columns or columns[0][0] != "name":
        columns.insert(0, ("name", "Name"))
    return columns


def add_column_filter(page: str, table: str, *, hidden_source: bool = False) -> str:
    """Put a column dropdown next to the filter box and take over filtering.

    In grid view, `table` is kept in a hidden template that supplies column values.
    """
    match = FILTER_INPUT_RE.search(page)
    if not match or "</body>" not in page:
        return page
    columns = list_columns(table)
    options = "".join(
        f'<option value="{_esc(key)}"{" selected" if key == "name" else ""}>{_esc(label)}</option>'
        for key, label in columns
    )
    original = match.group(0)
    input_tag = original.replace('data-action="keyup->filter#filter"', 'id="lilypond-filter-input"', 1)
    select = (
        '<select id="lilypond-column-filter" class="browser-default lilypond-column-filter" '
        f'aria-label="Filter column" title="Filter column">{options}</select>'
    )
    group = f'<span class="lilypond-filter-group">{select}{input_tag}</span>'
    page = page[: match.start()] + group + page[match.end() :]
    page = page.replace("</head>", STYLE + "</head>", 1)
    extra = SCRIPT
    if hidden_source:
        extra = f'<template id="lilypond-filter-source">{table}</template>' + SCRIPT
    return page.replace("</body>", extra + "</body>", 1)
