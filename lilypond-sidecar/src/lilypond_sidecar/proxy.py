"""Reverse proxy that fronts stock Koillection and injects the view switch."""

from __future__ import annotations

import logging
import os
from http.cookiejar import CookieJar, DefaultCookiePolicy

import httpx
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response, StreamingResponse

from lilypond_sidecar import branding, view_switch

log = logging.getLogger("lilypond_sidecar.proxy")

HOP_BY_HOP = {
    b"connection",
    b"keep-alive",
    b"proxy-authenticate",
    b"proxy-authorization",
    b"te",
    b"trailer",
    b"transfer-encoding",
    b"upgrade",
}

_client: httpx.AsyncClient | None = None


def upstream_base() -> str:
    return (
        os.getenv("KOILLECTION_UPSTREAM_URL")
        or os.getenv("KOILLECTION_BASE_URL")
        or "http://koillection:80"
    ).rstrip("/")


def _http() -> httpx.AsyncClient:
    global _client
    if _client is None:
        # Never keep cookies here: each browser session must stay separate.
        jar = CookieJar(policy=DefaultCookiePolicy(allowed_domains=[]))
        _client = httpx.AsyncClient(
            follow_redirects=False,
            timeout=httpx.Timeout(120.0, connect=10.0),
            cookies=jar,
            limits=httpx.Limits(max_connections=50),
        )
        _client.headers.clear()
    return _client


def _request_headers(request: Request, *, identity: bool) -> list[tuple[bytes, bytes]]:
    headers = []
    for key, value in request.headers.raw:
        lowered = key.lower()
        if lowered in HOP_BY_HOP:
            continue
        if identity and lowered == b"accept-encoding":
            continue
        headers.append((key, value))
    if identity:
        headers.append((b"accept-encoding", b"identity"))
    return headers


def _response_headers(upstream: httpx.Response, *, drop: set[bytes] = frozenset()) -> list[tuple[bytes, bytes]]:
    return [
        (key, value)
        for key, value in upstream.headers.raw
        if key.lower() not in HOP_BY_HOP and key.lower() not in drop
    ]


async def proxy_to_koillection(request: Request) -> Response:
    """Forward the request to Koillection; enhance owner collection pages."""
    path = request.scope["path"]
    raw_path = request.scope.get("raw_path") or path.encode()
    query = request.scope.get("query_string", b"")
    target = httpx.URL(upstream_base()).copy_with(raw_path=raw_path + (b"?" + query if query else b""))

    enhance = request.method == "GET" and view_switch.collection_id_from_path(path) is not None
    rewrite = request.method in {"GET", "HEAD"}
    has_body = "content-length" in request.headers or "transfer-encoding" in request.headers
    client = _http()
    upstream_request = client.build_request(
        request.method,
        target,
        headers=_request_headers(request, identity=enhance or rewrite),
        content=request.stream() if has_body else None,
    )
    try:
        upstream = await client.send(upstream_request, stream=True)
    except httpx.HTTPError as exc:
        log.warning("Koillection upstream unavailable: %s", exc)
        return PlainTextResponse("LilyPond is not reachable right now.", status_code=502)

    content_type = upstream.headers.get("content-type", "")
    html = "text/html" in content_type
    manifest = path.rstrip("/").endswith("/manifest.json") or path == "/manifest.json"
    if request.method == "GET" and upstream.status_code == 200 and (html or manifest):
        try:
            body = await upstream.aread()
        finally:
            await upstream.aclose()
        try:
            if html:
                page = body.decode("utf-8")
                if enhance:
                    page = await run_in_threadpool(
                        view_switch.enhance_collection_html,
                        page,
                        path=path,
                        query=query.decode("latin-1"),
                        items_view=view_switch.normalize_view(request.query_params.get("itemsView")),
                        items_owned=view_switch.normalize_owned(request.query_params.get("itemsOwned")),
                        username=os.getenv("KOILLECTION_USERNAME", ""),
                    )
                page = branding.rebrand_html(page)
                body = page.encode("utf-8")
            elif manifest:
                body = branding.rebrand_manifest(body)
        except Exception:  # noqa: BLE001 - never break the stock page
            log.exception("Sidecar page rewrite failed")
        response = Response(content=body, status_code=upstream.status_code)
        response.raw_headers = _response_headers(
            upstream, drop={b"content-length", b"content-encoding"}
        ) + [(b"content-length", str(len(body)).encode())]
        return response

    response = StreamingResponse(
        upstream.aiter_raw(),
        status_code=upstream.status_code,
        background=BackgroundTask(upstream.aclose),
    )
    response.raw_headers = _response_headers(upstream)
    return response


async def has_koillection_session(request: Request) -> bool:
    """True when the browser's Koillection cookie is logged in as the sidecar user."""
    cookie = request.headers.get("cookie")
    if not cookie:
        return False
    try:
        upstream = await _http().get(
            f"{upstream_base()}/collections",
            headers={"cookie": cookie, "accept-encoding": "identity"},
        )
    except httpx.HTTPError:
        return False
    username = os.getenv("KOILLECTION_USERNAME", "")
    return upstream.status_code == 200 and f"/user/{username}/" in upstream.text
