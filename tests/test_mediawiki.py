from game_rag_app.sources.mediawiki import (
    GameEntry,
    derive_api_url,
    is_excluded_title,
    parse_huiji_games,
)


HTML = """
{
  "groupedList": {
    "热门站点": [
      {"prefix": "ff14", "sitename": "最终幻想XIV中文维基"}
    ],
    "网游与手游": [
      {"prefix": "dnfcn", "sitename": "地下城与勇士维基"},
      {"prefix": "eve", "sitename": "EVE中文维基"}
    ],
    "单机与桌游": [
      {"prefix": "calamity", "sitename": "泰拉瑞亚灾厄Mod"},
      {"prefix": "dnfcn", "sitename": "重复项"}
    ],
    "文学": [
      {"prefix": "asoiaf", "sitename": "冰与火之歌中文维基"}
    ]
  }
}
"""


def test_parse_huiji_games_from_whitelisted_recommend_groups() -> None:
    games = parse_huiji_games(HTML)

    assert games == [
        GameEntry(
            name="地下城与勇士维基",
            home_url="https://dnfcn.huijiwiki.com/",
            slug="dnfcn",
            icon_url="https://av.huijiwiki.com/site_avatar_dnfcn_l.png",
            category="网游与手游",
        ),
        GameEntry(
            name="EVE中文维基",
            home_url="https://eve.huijiwiki.com/",
            slug="eve",
            icon_url="https://av.huijiwiki.com/site_avatar_eve_l.png",
            category="网游与手游",
        ),
        GameEntry(
            name="泰拉瑞亚灾厄Mod",
            home_url="https://calamity.huijiwiki.com/",
            slug="calamity",
            icon_url="https://av.huijiwiki.com/site_avatar_calamity_l.png",
            category="单机与桌游",
        ),
    ]


def test_parse_huiji_games_ignores_site_rank_only_data() -> None:
    html = '{"site_rank":{"site":[{"site_prefix":"ff14","site_name":"最终幻想XIV中文维基"}]}}'

    assert parse_huiji_games(html) == []


def test_derive_api_url_from_home_url() -> None:
    assert derive_api_url("https://asoiaf.huijiwiki.com/wiki/首页") == "https://asoiaf.huijiwiki.com/api.php"


def test_excluded_titles() -> None:
    assert is_excluded_title("讨论:攻略")
    assert is_excluded_title("模板:导航")
    assert is_excluded_title("文件:icon.png")
    assert not is_excluded_title("新手攻略")
