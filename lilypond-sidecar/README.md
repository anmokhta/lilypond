# lilypond-sidecar (Goal 1 Track B)

Compose-friendly web sidecar that sits in front of stock Koillection. It shows the **LilyPond** name on Koillection pages, adds temporary **List / Grid** buttons, an **Owned** filter, an owned / not-owned price split, a **column filter**, and a **Details** hover view on collection pages, and keeps the Display-order helper. AI Organizer/Importer are later slices. Full plan: [`../goal-1-track-b.md`](../goal-1-track-b.md).

```text
[browser] → :3120  lilypond-sidecar proxy ──HTTP──► koillection:80
                         └── /_lilypond/* UI ──REST──► Koillection API
```

## What it does

1. **Fronts Koillection** on the usual address:
   - Pages still come from Koillection. The name shown in the header, login welcome, browser tab, and home-screen title is **LilyPond**.
   - API calls, images, and other files pass through unchanged.
2. **List / Grid buttons** on your own collection pages (`/collections/<id>` and `/collections/<id>/items`):
   - **Grid** and **List** appear just above the items.
   - Clicking one changes the view for that visit (`?itemsView=list` or `?itemsView=grid`).
   - The collection’s saved default stays the same. WATCHES stays a list by default. Most other collections stay a picture grid by default.
   - Switching back to the saved view shows Koillection’s original page.
   - WATCHES list keeps its current columns, including price.
   - Collections that have never had list columns set up get a plain list of picture and name.
   - Shared collection links stay as Koillection shows them today.
3. **All / Owned / Not owned buttons** next to Grid and List, only on collections whose items have an Owned checkbox:
   - **All** shows every item. **Owned** shows only owned items. **Not owned** shows only items that are not owned.
   - The filter lasts for that visit only (`?itemsOwned=owned` or `?itemsOwned=not-owned`).
   - Grid, List, and the owned filter can be used together.
4. **Owned / not-owned price split** in the Info block of your own collection pages (`/collections/<id>`):
   - When a collection has items with an Owned checkbox, each price total is shown as two rows, such as **List Price (not owned)** and **List Price (owned)**.
   - Items with Owned checked count toward `(owned)`. All other items in that collection count toward `(not owned)`.
   - Totals cover every item in the collection, multiply each price by the item quantity, and keep each currency separate.
   - Prices from child collections are included, as in Koillection’s own totals. Each child is split only if its items have an Owned checkbox.
   - The totals always cover the whole collection, even while the Owned filter is on.
   - Collections without an Owned checkbox keep Koillection’s single price total.
   - Shared collection links keep Koillection’s single price total.
   - If the sidecar cannot load the items, the page keeps Koillection’s price total.
5. **Column filter** to the left of the filter box:
   - The dropdown lists **Name** and the list's columns, and starts on **Name**.
   - Typing filters the chosen column.
   - Grid view shows the dropdown when the collection has list columns set. Otherwise it keeps the plain name filter.
6. **Details button** in grid view:
   - When on, hovering over an item shows its list columns, or its short fields if there are no list columns.
   - Long-text fields, pictures, files, and empty fields are left out.
7. **Display-order helper** under `/_lilypond/display-order`:
   - Lists top-level collections and their children.
   - Assigns a numeric **Display order** on each child (collection-level `/api/data` datum, type `number`).
   - Sets the parent’s `childrenDisplayConfiguration.sortingProperty` to `Display order` (ASC).
   - Always shows a dry-run preview; apply only after you type `apply`.

Koillection itself stays unchanged, so updating the stock Koillection image does not remove these features. No fork, no Docker socket, no shared DB/uploads volumes.

## Local run

```bash
cd lilypond-sidecar
cp .env.example .env   # or reuse ../koillection-mcp/.env via dotenv fallback
# set KOILLECTION_PASSWORD
uv sync
uv run lilypond-sidecar          # http://127.0.0.1:3121
uv run python scripts/smoke_display_order.py
```

Env (same names as the MCP):

| Variable | Purpose |
|---|---|
| `KOILLECTION_BASE_URL` | API base: `http://koillection:80` in Compose |
| `KOILLECTION_UPSTREAM_URL` | optional HTML upstream (defaults to `KOILLECTION_BASE_URL`) |
| `KOILLECTION_USERNAME` | `anmokhta` |
| `KOILLECTION_PASSWORD` | from secrets — never commit |
| `LILYPOND_SIDECAR_LOG_FILE` | optional JSONL path (default `./logs/calls.jsonl`) |
| `HOST` / `PORT` | bind (default `0.0.0.0:3121`) |

## Compose / Portainer (tertius)

See [`docker-compose.example.yml`](docker-compose.example.yml). Summary:

- Join external network `koillection_default` (or add the service to the existing Koillection stack).
- Publish host port **3120** for the Koillection front.
- Leave the stock Koillection container on the shared network without publishing 3120 itself.
- Own volume for logs only.
- **Never** mount `/var/run/docker.sock`.
- Koillection must not `depends_on` this service for readiness.
- **Andrew must approve** any Portainer/stack change before deploy.

Build from repo root:

```bash
docker build -f lilypond-sidecar/Dockerfile -t lilypond-sidecar:local .
```

On tertius the sidecar is in the Koillection stack and publishes `3120:3121`. Koillection is reached only on the Docker network. After rebuilding the image, recreate the `lilypond-sidecar` container to pick up the change. `/health` reports whether the sidecar can reach Koillection.

## Safety

- Dry-run preview before every apply.
- Secrets only in env / Portainer — not in the image or git.
- `/_lilypond/*` requires a logged-in Koillection session for `KOILLECTION_USERNAME`.
- Stopping the sidecar takes port 3120 offline. To roll back, publish `"3120:80"` on `koillection` again and move the sidecar to `"3121:3121"`.
- A future Koillection update can change the page layout. These features would still be in the sidecar, but they might need a small sidecar fix if the page layout changes.

## Next

Slice 1: AI Importer (Test 2 — owned-flag flips with preview). Organizer after that. Custom Koillection fork (B2) remains parked.
