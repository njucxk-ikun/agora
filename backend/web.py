"""Fixed-host search APIs only. Never open a material-supplied URL on this computer."""

import asyncio
import html
import ipaddress
import json
import hashlib
import re
from urllib.parse import urlsplit
import httpx
from .workspace import clean

CROSSREF = "https://api.crossref.org/works"
KIMI = "https://api.moonshot.cn/v1/tools/"


def url(value):
    try:
        parts = urlsplit(value)
        host = parts.hostname or ""
        if (
            parts.scheme != "https"
            or not re.fullmatch(r"[a-z0-9][a-z0-9.-]*\.[a-z]{2,}", host)
            or host.endswith((".local", ".internal", ".localhost", ".lan", ".home"))
            or parts.username is not None
            or parts.port not in (443, None)
            or re.search(
                r"[\s\\\x00-\x1f]|[?&](?:key|token|password|signature|code|auth|access_token|x-amz-signature)=",
                value,
                re.I,
            )
            or len(value) > 1500
        ):
            raise ValueError()
        try:
            ipaddress.ip_address(host)
        except ValueError:
            return host
        raise ValueError()
    except (ValueError, TypeError):
        raise ValueError("仅支持不含凭据的公开 HTTPS 链接。") from None


def source(kind, link, title, text, date=""):
    host = url(link)
    return dict(
        kind=kind,
        sha256=hashlib.sha256((text or "").encode()).hexdigest(),
        title=(title or host)[:300],
        url=link,
        site=host,
        date=str(date or "")[:40],
        excerpt=(text or "")[:3200],
    )


def parse(provider, obj, query):
    if provider == "fetch":
        if not (obj.get("markdown") or "").strip():
            return []
        return [source("fetch", query, obj.get("title"), obj["markdown"])]
    rows = []
    for item in (
        obj["message"]["items"] if provider == "crossref" else obj["search_results"]
    )[:5]:
        try:
            if provider == "crossref":
                date = item.get("issued", {}).get("date-parts", [[]])[0]
                title = (item.get("title") or ["未题名"])[0]
                summary = html.unescape(
                    re.sub("<[^>]+>", " ", item.get("abstract", ""))
                ).strip()
                journal = (item.get("container-title") or [""])[0]
                rows.append(
                    source(
                        provider,
                        item["URL"],
                        title,
                        (summary or journal or title)[:650],
                        "-".join(str(v) for v in date if v),
                    )
                )
            else:
                excerpt = (
                    "\n".join(chunk["text"] for chunk in item.get("chunks", []))
                    or item.get("snippet")
                    or item.get("text")
                    or ""
                )
                rows.append(
                    source(
                        provider,
                        item["url"],
                        item.get("title"),
                        excerpt[:650],
                        item.get("date"),
                    )
                )
        except (ValueError, KeyError, AttributeError, TypeError, IndexError):
            continue
    return rows


async def request(provider, query, key):
    async with httpx.AsyncClient(timeout=12, follow_redirects=False) as client:
        if provider == "crossref":
            stream = client.stream(
                "GET",
                CROSSREF,
                params={
                    "query.bibliographic": query,
                    "rows": 5,
                    "select": "title,issued,URL,container-title,abstract",
                },
                headers={"User-Agent": "AgoraLocal/0.2 (personal academic research)"},
            )
        else:
            endpoint = {"basic": "search", "pro": "search_pro", "fetch": "fetch"}[
                provider
            ]
            stream = client.stream(
                "POST",
                KIMI + endpoint,
                json={"url" if provider == "fetch" else "text_query": query},
                headers={"Authorization": "Bearer " + key},
            )
        async with stream as response:
            response.raise_for_status()
            if "json" not in response.headers.get("content-type", ""):
                raise ValueError()
            buf = bytearray()
            async for chunk in response.aiter_bytes(65536):
                buf.extend(chunk)
                if len(buf) > 2_000_000:
                    raise ValueError()
            return json.loads(buf)


class Web:
    def __init__(self, providers, archive):
        self.providers = providers
        self.archive = archive
        self.cache = {}
        self.pending = set()

    async def lookup(
        self, project, provider, query, archive, activity, *, reserve=None
    ):
        if provider == "fetch":
            url(query)
        key = (project, provider, query)
        clock = asyncio.get_running_loop().time
        cached = self.cache.get(key)
        if cached and clock() - cached[0] < 900:
            return "cached", cached[1]
        if key in self.pending or len(self.pending) >= 3:
            raise ValueError("相同请求正在执行或检索并发已满。")
        credential = None
        if provider != "crossref":
            credential = self.providers.key("kimi")
            if not credential:
                raise ValueError("Kimi 未配置。")
            if reserve:
                reserve()
            elif not self.archive.consume_web_allowance(project):
                raise ValueError(
                    "付费搜索与抓取未授权或已达到上限。请在后台设置本次额度。"
                )
        self.pending.add(key)
        try:
            obj = await asyncio.wait_for(request(provider, query, credential), 20)
            rows = parse(provider, obj, query)
            clean(json.dumps(rows, ensure_ascii=False), self.providers)
            results = [
                archive.record(project, dict(row, request=activity, query=query))
                for row in rows
            ]
            if len(self.cache) >= 80:
                self.cache.pop(next(iter(self.cache)))
            self.cache[key] = (clock(), results)
            return "done" if results else "empty", results
        except (
            httpx.HTTPError,
            OSError,
            TimeoutError,
            KeyError,
            ValueError,
            TypeError,
            AttributeError,
            IndexError,
        ):
            raise ValueError(
                "检索失败或响应不安全，未自动重试。付费请求请核对平台账单。"
            ) from None
        finally:
            self.pending.discard(key)
