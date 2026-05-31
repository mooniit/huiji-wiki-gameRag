from game_rag_app.sources.mediawiki import (
    GameEntry,
    MediaWikiApiClient,
    MediaWikiIndexingService,
    clean_mediawiki_html,
    parse_page_candidates,
)
from game_rag_app.storage.db import connect, initialize_schema
from game_rag_app.storage.repositories import KnowledgeBaseRepository


class FakeMediaWikiClient:
    def discover_pages(self, api_url: str) -> list[dict]:
        assert api_url == "https://arknights.huijiwiki.com/api.php"
        return [
            {"title": "新手攻略", "pageid": 1, "fullurl": "https://arknights.huijiwiki.com/wiki/新手攻略"},
            {"title": "模板:导航", "pageid": 2, "fullurl": "https://arknights.huijiwiki.com/wiki/模板:导航"},
        ]

    def fetch_page_html(self, api_url: str, title: str) -> str:
        assert title == "新手攻略"
        return """
        <div class="mw-parser-output">
          <p>先锋干员可以优先培养费用回复能力。</p>
          <table class="navbox"><tr><td>导航模板</td></tr></table>
          <div class="printfooter">页脚信息</div>
        </div>
        """


class FakeVectorStore:
    def __init__(self) -> None:
        self.add_calls: list[dict] = []

    def add_texts(
        self,
        collection_id: str,
        texts: list[str],
        ids: list[str],
        metadatas: list[dict[str, str]],
    ) -> None:
        self.add_calls.append(
            {
                "collection_id": collection_id,
                "texts": texts,
                "ids": ids,
                "metadatas": metadatas,
            }
        )


def test_parse_page_candidates_filters_excluded_titles() -> None:
    response = {
        "query": {
            "search": [
                {"title": "新手攻略", "pageid": 1},
                {"title": "讨论:新手攻略", "pageid": 2},
            ],
            "pages": {
                "3": {
                    "title": "角色培养",
                    "pageid": 3,
                    "fullurl": "https://example.huijiwiki.com/wiki/角色培养",
                }
            },
        }
    }

    candidates = parse_page_candidates(response, api_url="https://example.huijiwiki.com/api.php")

    assert [candidate.title for candidate in candidates] == ["新手攻略", "角色培养"]
    assert candidates[0].url == "https://example.huijiwiki.com/wiki/新手攻略"


def test_clean_mediawiki_html_removes_navigation_and_footer() -> None:
    html = """
    <div class="mw-parser-output">
      <p>正文内容。</p>
      <table class="navbox"><tr><td>导航内容</td></tr></table>
      <div id="catlinks">分类链接</div>
      <div class="printfooter">页脚</div>
    </div>
    """

    text = clean_mediawiki_html(html)

    assert "正文内容" in text
    assert "导航内容" not in text
    assert "分类链接" not in text
    assert "页脚" not in text


def test_mediawiki_indexing_service_creates_wiki_collection(tmp_path) -> None:
    conn = connect(tmp_path / "app.sqlite3")
    initialize_schema(conn)
    vector_store = FakeVectorStore()
    service = MediaWikiIndexingService(conn, vector_store, FakeMediaWikiClient())
    game = GameEntry(
        name="明日方舟",
        home_url="https://arknights.huijiwiki.com/wiki/",
        slug="arknights",
    )

    result = service.index_game(game)

    assert result.indexed_pages == 1
    assert result.skipped_pages == 1
    assert result.added_chunks > 0
    assert vector_store.add_calls[0]["collection_id"] == "wiki:arknights"
    assert vector_store.add_calls[0]["metadatas"][0]["title"] == "新手攻略"
    assert "先锋干员" in vector_store.add_calls[0]["texts"][0]

    kb = KnowledgeBaseRepository(conn).get_by_collection_id("wiki:arknights")
    assert kb is not None
    assert kb.name == "明日方舟"


class FakeResponse:
    def __init__(self, payload: dict) -> None:
        self.payload = payload
        self.status_code = 200
        self.headers = {}
        self.text = ""

    def json(self) -> dict:
        return self.payload

    def raise_for_status(self) -> None:
        return None


class RecordingHttpClient:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def get(self, _url: str, headers=None, params=None):
        self.calls.append(dict(params or {}))
        if params["list"] == "categorymembers":
            return FakeResponse(
                {
                    "query": {
                        "categorymembers": [
                            {"title": "分类攻略页", "pageid": 11},
                            {"title": "模板:导航", "pageid": 12},
                        ]
                    }
                }
            )
        return FakeResponse({"query": {"search": [{"title": "搜索攻略页", "pageid": 21}]}})


def test_mediawiki_api_client_discovers_category_pages_before_search() -> None:
    http_client = RecordingHttpClient()
    client = MediaWikiApiClient(
        http_client=http_client,
        category_terms=["攻略"],
        search_terms=["新手"],
        limit_per_term=10,
        max_pages=2,
    )

    pages = client.discover_pages("https://arknights.huijiwiki.com/api.php")

    assert [call["list"] for call in http_client.calls] == ["categorymembers", "search"]
    assert http_client.calls[0]["cmtitle"] == "分类:攻略"
    assert [page["title"] for page in pages] == ["分类攻略页", "搜索攻略页"]


def test_mediawiki_api_client_stops_when_category_pages_reach_limit() -> None:
    http_client = RecordingHttpClient()
    client = MediaWikiApiClient(
        http_client=http_client,
        category_terms=["攻略"],
        search_terms=["新手"],
        limit_per_term=10,
        max_pages=1,
    )

    pages = client.discover_pages("https://arknights.huijiwiki.com/api.php")

    assert [call["list"] for call in http_client.calls] == ["categorymembers"]
    assert [page["title"] for page in pages] == ["分类攻略页"]
