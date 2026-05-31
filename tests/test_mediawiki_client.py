import httpx

from game_rag_app.sources.mediawiki import HUIJI_SITES_JSON_URL, HuijiAccessBlockedError, HuijiHomeClient, MediaWikiApiClient


def test_mediawiki_api_client_discovers_pages_with_search_queries() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "query": {
                    "search": [
                        {
                            "title": "新手攻略",
                            "pageid": 1,
                            "snippet": "攻略",
                        },
                        {
                            "title": "模板:导航",
                            "pageid": 2,
                            "snippet": "模板",
                        },
                    ]
                }
            },
        )

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = MediaWikiApiClient(http_client=http_client, category_terms=[], search_terms=["攻略"])

    pages = client.discover_pages("https://arknights.huijiwiki.com/api.php")

    assert [page["title"] for page in pages] == ["新手攻略"]
    params = dict(requests[0].url.params)
    assert params["action"] == "query"
    assert params["list"] == "search"
    assert params["srsearch"] == "攻略"
    assert params["format"] == "json"
    assert "Mozilla/5.0" in requests[0].headers["user-agent"]
    assert "application/json" in requests[0].headers["accept"]


def test_mediawiki_api_client_fetches_page_html() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            json={
                "parse": {
                    "title": "新手攻略",
                    "text": {"*": "<div class='mw-parser-output'><p>正文</p></div>"},
                }
            },
        )

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = MediaWikiApiClient(http_client=http_client)

    html = client.fetch_page_html("https://arknights.huijiwiki.com/api.php", "新手攻略")

    assert "正文" in html
    params = dict(requests[0].url.params)
    assert params["action"] == "parse"
    assert params["page"] == "新手攻略"
    assert params["prop"] == "text"
    assert "Mozilla/5.0" in requests[0].headers["user-agent"]
    assert "application/json" in requests[0].headers["accept"]


def test_huiji_home_client_uses_browser_headers() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, text="<html></html>")

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = HuijiHomeClient("https://www.huijiwiki.com/", http_client=http_client)

    assert client.fetch_home_html() == "<html></html>"
    assert "Mozilla/5.0" in requests[0].headers["user-agent"]
    assert "text/html" in requests[0].headers["accept"]
    assert "zh-CN" in requests[0].headers["accept-language"]


def test_huiji_home_client_fetches_game_discovery_json() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, text='{"groupedList": {}}')

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = HuijiHomeClient("https://www.huijiwiki.com/", http_client=http_client)

    assert client.fetch_game_discovery_data() == '{"groupedList": {}}'
    assert str(requests[0].url) == HUIJI_SITES_JSON_URL
    assert "application/json" in requests[0].headers["accept"]


def test_huiji_home_client_reports_cloudflare_challenge() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            403,
            headers={"cf-mitigated": "challenge"},
            text="<!DOCTYPE html><title>Just a moment...</title>",
            request=request,
        )

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    client = HuijiHomeClient("https://www.huijiwiki.com/", http_client=http_client)

    try:
        client.fetch_home_html()
    except HuijiAccessBlockedError as error:
        assert "Cloudflare" in str(error)
        assert "https://www.huijiwiki.com/" in str(error)
    else:
        raise AssertionError("Expected HuijiAccessBlockedError")
