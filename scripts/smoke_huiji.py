from __future__ import annotations

import json
from pathlib import Path
import sys

import cloudscraper

from game_rag_app.rag.config import AppConfig
from game_rag_app.sources.mediawiki import (
    HuijiAccessBlockedError,
    HuijiHomeClient,
    MediaWikiApiClient,
    clean_mediawiki_html,
    parse_huiji_games,
)


def main() -> None:
    config = AppConfig()
    with cloudscraper.create_scraper() as http_client:
        discovery_data = HuijiHomeClient(config.huiji_home_url, http_client=http_client).fetch_game_discovery_data()
        games = parse_huiji_games(discovery_data)
        if not games:
            raise RuntimeError("Huiji discovery data parsed 0 games from target sections.")

        api_url = "https://asoiaf.huijiwiki.com/api.php"
        client = MediaWikiApiClient(http_client=http_client, search_terms=["攻略", "角色"], limit_per_term=3)
        pages = client.discover_pages(api_url)
        if not pages:
            raise RuntimeError("ASOIAF API returned 0 candidate pages for smoke search.")

        html = client.fetch_page_html(api_url, pages[0]["title"])
        text = clean_mediawiki_html(html)
        if not text:
            raise RuntimeError(f"Fetched page produced empty clean text: {pages[0]['title']}")

        result = {
            "huiji_home_games_found": len(games),
            "first_games": [game.name for game in games[:5]],
            "first_icons": [game.icon_url for game in games[:5]],
            "asoiaf_candidates_found": len(pages),
            "first_candidate": pages[0]["title"],
            "clean_text_preview": text[:120],
        }
        output_path = Path("data") / "huiji_smoke_result.json"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        output_text = json.dumps(result, ensure_ascii=False, indent=2)
        output_path.write_text(output_text, encoding="utf-8")
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
        print(output_text)


if __name__ == "__main__":
    try:
        main()
    except HuijiAccessBlockedError as error:
        print(f"Huiji smoke blocked: {error}", file=sys.stderr)
        raise SystemExit(2)
