from dataclasses import dataclass
import json
import re
from urllib.parse import urlparse
from typing import Protocol

from bs4 import BeautifulSoup
import cloudscraper

from game_rag_app.rag.chunking import chunk_text
from game_rag_app.storage.repositories import KnowledgeBaseRepository


EXCLUDED_PREFIXES = (
    "讨论:",
    "用户:",
    "文件:",
    "模板:",
    "帮助:",
    "分类:",
    "MediaWiki:",
    "模块:",
    "Widget:",
    "评论:",
)
DEFAULT_SEARCH_TERMS = [
    "攻略",
    "指南",
    "玩法",
    "机制",
    "角色",
    "装备",
    "道具",
    "任务",
    "地图",
    "关卡",
    "FAQ",
    "新手",
]
DEFAULT_CATEGORY_TERMS = [
    "攻略",
    "指南",
    "玩法",
    "角色",
    "装备",
    "道具",
    "任务",
    "地图",
]
DEFAULT_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36 HuijiWikiGameRAG/0.1"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}
HTML_HEADERS = {
    **DEFAULT_BROWSER_HEADERS,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}
JSON_HEADERS = {
    **DEFAULT_BROWSER_HEADERS,
    "Accept": "application/json,text/plain,*/*",
}
HUIJI_SITES_JSON_URL = "https://spa.huijistatic.com/huiji_home/data/huijiSites.json"
HUIJI_DISCOVERY_GROUPS = ("网游与手游", "单机与桌游")


class HuijiAccessBlockedError(RuntimeError):
    pass


@dataclass(frozen=True)
class GameEntry:
    name: str
    home_url: str
    slug: str
    icon_url: str | None = None
    category: str | None = None


@dataclass(frozen=True)
class PageCandidate:
    title: str
    pageid: int | None
    url: str


@dataclass(frozen=True)
class MediaWikiIndexingResult:
    indexed_pages: int
    skipped_pages: int
    added_chunks: int


class MediaWikiClientProtocol(Protocol):
    def discover_pages(self, api_url: str) -> list[dict]:
        ...

    def fetch_page_html(self, api_url: str, title: str) -> str:
        ...


class MediaWikiApiClient:
    def __init__(
        self,
        http_client=None,
        category_terms: list[str] | None = None,
        search_terms: list[str] | None = None,
        limit_per_term: int = 20,
        max_pages: int = 40,
    ) -> None:
        self.http_client = http_client or cloudscraper.create_scraper()
        self.category_terms = DEFAULT_CATEGORY_TERMS if category_terms is None else category_terms
        self.search_terms = DEFAULT_SEARCH_TERMS if search_terms is None else search_terms
        self.limit_per_term = limit_per_term
        self.max_pages = max_pages

    def discover_pages(self, api_url: str) -> list[dict]:
        pages: list[dict] = []
        seen: set[str] = set()
        for term in self.category_terms:
            response = self.http_client.get(
                api_url,
                headers=JSON_HEADERS,
                params={
                    "action": "query",
                    "format": "json",
                    "list": "categorymembers",
                    "cmtitle": f"分类:{term}",
                    "cmlimit": str(self.limit_per_term),
                    "cmnamespace": "0",
                    "cmprop": "ids|title",
                },
            )
            _raise_for_huiji_status(response)
            _append_page_candidates(pages, seen, parse_page_candidates(response.json(), api_url), self.max_pages)
            if len(pages) >= self.max_pages:
                return pages
        for term in self.search_terms:
            response = self.http_client.get(
                api_url,
                headers=JSON_HEADERS,
                params={
                    "action": "query",
                    "format": "json",
                    "list": "search",
                    "srsearch": term,
                    "srlimit": str(self.limit_per_term),
                    "srprop": "snippet",
                },
            )
            _raise_for_huiji_status(response)
            _append_page_candidates(pages, seen, parse_page_candidates(response.json(), api_url), self.max_pages)
            if len(pages) >= self.max_pages:
                return pages
        return pages

    def fetch_page_html(self, api_url: str, title: str) -> str:
        response = self.http_client.get(
            api_url,
            headers=JSON_HEADERS,
            params={
                "action": "parse",
                "format": "json",
                "page": title,
                "prop": "text",
                "redirects": "1",
            },
        )
        _raise_for_huiji_status(response)
        parsed = response.json().get("parse", {})
        text = parsed.get("text", "")
        if isinstance(text, dict):
            return str(text.get("*", ""))
        return str(text)


class HuijiHomeClient:
    def __init__(self, home_url: str, http_client=None) -> None:
        self.home_url = home_url
        self.http_client = http_client or cloudscraper.create_scraper()

    def fetch_home_html(self) -> str:
        response = self.http_client.get(self.home_url, headers=HTML_HEADERS)
        _raise_for_huiji_status(response)
        return response.text

    def fetch_game_discovery_data(self) -> str:
        response = self.http_client.get(HUIJI_SITES_JSON_URL, headers=JSON_HEADERS)
        _raise_for_huiji_status(response)
        return response.text


def derive_api_url(home_url: str) -> str:
    parsed = urlparse(home_url)
    return f"{parsed.scheme}://{parsed.netloc}/api.php"


def _raise_for_huiji_status(response) -> None:
    if _is_cloudflare_challenge(response):
        raise HuijiAccessBlockedError(
            "Huiji Wiki returned a Cloudflare challenge page for "
            f"{response.request.url}. Open the page in a browser to confirm access, "
            "or try again later if the site is temporarily blocking scripted requests."
        )
    response.raise_for_status()


def _is_cloudflare_challenge(response) -> bool:
    if response.status_code != 403:
        return False
    body = response.text[:1000]
    return (
        response.headers.get("cf-mitigated", "").lower() == "challenge"
        or "Just a moment" in body
        or "__cf_chl" in body
    )


def parse_huiji_games(html: str) -> list[GameEntry]:
    try:
        data = json.loads(html)
    except json.JSONDecodeError:
        return []
    grouped = data.get("groupedList", {})
    if not isinstance(grouped, dict):
        return []
    result: list[GameEntry] = []
    seen: set[str] = set()
    for group_name in HUIJI_DISCOVERY_GROUPS:
        sites = grouped.get(group_name, [])
        if not isinstance(sites, list):
            continue
        for site in sites:
            if not isinstance(site, dict):
                continue
            slug = str(site.get("prefix", "")).strip()
            name = str(site.get("sitename", "")).strip()
            if not slug or not name or slug in seen:
                continue
            seen.add(slug)
            result.append(
                GameEntry(
                    name=name,
                    home_url=f"https://{slug}.huijiwiki.com/",
                    slug=slug,
                    icon_url=f"https://av.huijiwiki.com/site_avatar_{slug}_l.png",
                    category=group_name,
                )
            )
    return result


def _append_page_candidates(
    pages: list[dict],
    seen: set[str],
    candidates: list[PageCandidate],
    max_pages: int,
) -> None:
    for candidate in candidates:
        if len(pages) >= max_pages:
            return
        if candidate.title in seen:
            continue
        seen.add(candidate.title)
        pages.append(
            {
                "title": candidate.title,
                "pageid": candidate.pageid,
                "fullurl": candidate.url,
            }
        )


def is_excluded_title(title: str) -> bool:
    return title.startswith(EXCLUDED_PREFIXES)


def parse_page_candidates(response: dict, api_url: str) -> list[PageCandidate]:
    query = response.get("query", {})
    raw_items: list[dict] = []
    raw_items.extend(query.get("search", []))
    raw_items.extend(query.get("categorymembers", []))
    pages = query.get("pages", {})
    if isinstance(pages, dict):
        raw_items.extend(pages.values())

    seen: set[str] = set()
    candidates: list[PageCandidate] = []
    for item in raw_items:
        title = str(item.get("title", "")).strip()
        if not title or is_excluded_title(title) or title in seen:
            continue
        seen.add(title)
        url = str(item.get("fullurl") or _page_url_from_title(api_url, title))
        pageid = item.get("pageid")
        candidates.append(PageCandidate(title=title, pageid=int(pageid) if pageid is not None else None, url=url))
    return candidates


def clean_mediawiki_html(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    root = soup.select_one(".mw-parser-output") or soup
    for selector in [
        "script",
        "style",
        "table.navbox",
        ".navbox",
        ".metadata",
        ".printfooter",
        "#catlinks",
        ".catlinks",
        ".mw-editsection",
        ".reference",
        ".references",
    ]:
        for element in root.select(selector):
            element.decompose()
    text = root.get_text("\n", strip=True)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return normalize_mediawiki_text("\n".join(lines))


def normalize_mediawiki_text(text: str) -> str:
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()


def _page_url_from_title(api_url: str, title: str) -> str:
    parsed = urlparse(api_url)
    safe_title = title.replace(" ", "_")
    return f"{parsed.scheme}://{parsed.netloc}/wiki/{safe_title}"


class MediaWikiIndexingService:
    def __init__(self, conn, vector_store, mediawiki_client: MediaWikiClientProtocol) -> None:
        self.knowledge_bases = KnowledgeBaseRepository(conn)
        self.vector_store = vector_store
        self.mediawiki_client = mediawiki_client

    def index_game(self, game: GameEntry) -> MediaWikiIndexingResult:
        api_url = derive_api_url(game.home_url)
        collection_id = f"wiki:{game.slug}"
        self.knowledge_bases.create_wiki_kb(game.slug, game.name, game.home_url, api_url)

        indexed_pages = 0
        skipped_pages = 0
        added_chunks = 0
        for item in self.mediawiki_client.discover_pages(api_url):
            title = str(item.get("title", "")).strip()
            if not title or is_excluded_title(title):
                skipped_pages += 1
                continue
            html = self.mediawiki_client.fetch_page_html(api_url, title)
            text = clean_mediawiki_html(html)
            chunks = chunk_text(text, source_id=title)
            if not chunks:
                skipped_pages += 1
                continue
            page_url = str(item.get("fullurl") or _page_url_from_title(api_url, title))
            ids = [f"{collection_id}:{item.get('pageid', title)}:{chunk.index}" for chunk in chunks]
            texts = [chunk.text for chunk in chunks]
            metadatas = [
                {
                    "collection_id": collection_id,
                    "source_type": "wiki",
                    "title": title,
                    "url": page_url,
                    "chunk_hash": chunk.chunk_hash,
                    "pageid": str(item.get("pageid", "")),
                }
                for chunk in chunks
            ]
            self.vector_store.add_texts(collection_id, texts=texts, ids=ids, metadatas=metadatas)
            indexed_pages += 1
            added_chunks += len(chunks)

        return MediaWikiIndexingResult(
            indexed_pages=indexed_pages,
            skipped_pages=skipped_pages,
            added_chunks=added_chunks,
        )
