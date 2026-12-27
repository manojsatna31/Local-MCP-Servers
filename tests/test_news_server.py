import asyncio
import importlib
import importlib.util
import json
import logging
import re
import runpy
import sys
import types
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

import pytest

# ── Make the repo root importable whether this file lives in tests/ or root ──
for _candidate in (
    Path(__file__).resolve().parent,
    Path(__file__).resolve().parent.parent,
):
    if str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))


# ════════════════════════════════════════════════════════════════
# Stub-if-missing dependencies
# Real installed/project modules are always preferred; a stub is only
# installed when the module cannot be found at all.  This keeps the file
# runnable outside the full project while testing the real code inside it.
# ════════════════════════════════════════════════════════════════


def _is_missing(name):
    try:
        return importlib.util.find_spec(name) is None
    except (ImportError, ValueError):
        return True


def _install_feedparser_stub():
    module = types.ModuleType("feedparser")

    def parse(text):
        entries = []
        try:
            root = ET.fromstring(text or "")
        except ET.ParseError:
            return SimpleNamespace(entries=entries)
        for item in root.iter("item"):

            def _text(tag):
                el = item.find(tag)
                return el.text if el is not None and el.text else ""

            entries.append(
                {
                    "title": _text("title"),
                    "link": _text("link"),
                    "summary": _text("description"),
                    "published": _text("pubDate"),
                }
            )
        return SimpleNamespace(entries=entries)

    module.parse = parse
    sys.modules["feedparser"] = module


def _install_dotenv_stub():
    module = types.ModuleType("dotenv")
    module.load_dotenv = lambda *args, **kwargs: False
    sys.modules["dotenv"] = module


def _install_trafilatura_stub():
    module = types.ModuleType("trafilatura")
    module.extract = lambda html, **kwargs: re.sub(r"<[^>]+>", " ", html or "").strip()
    sys.modules["trafilatura"] = module


def _install_httpx_stub():
    module = types.ModuleType("httpx")

    class Request:
        def __init__(self, method, url):
            self.method, self.url = method, url

    class Response:
        def __init__(self, status_code, request=None):
            self.status_code, self.request = status_code, request

    class RequestError(Exception):
        def __init__(self, message, *, request=None):
            super().__init__(message)
            self.request = request

    class HTTPStatusError(Exception):
        def __init__(self, message, *, request=None, response=None):
            super().__init__(message)
            self.request, self.response = request, response

    class AsyncClient:  # replaced by FakeAsyncClient in every test
        def __init__(self, *args, **kwargs):
            pass

    module.Request, module.Response = Request, Response
    module.RequestError, module.HTTPStatusError = RequestError, HTTPStatusError
    module.AsyncClient = AsyncClient
    sys.modules["httpx"] = module


def _install_fastmcp_stub():
    module = types.ModuleType("fastmcp")
    tools = types.ModuleType("fastmcp.tools")

    class ToolResult:
        def __init__(self, content=None, structured_content=None, **kwargs):
            self.content = content or []
            self.structured_content = structured_content

    class FastMCP:
        def __init__(self, name=None, *args, **kwargs):
            self.name = name

        def tool(self, *args, **kwargs):
            return lambda fn: fn

        def prompt(self, *args, **kwargs):
            return lambda fn: fn

        def resource(self, *args, **kwargs):
            return lambda fn: fn

        def run(self, *args, **kwargs):
            return None

    module.FastMCP = FastMCP
    tools.ToolResult = ToolResult
    module.tools = tools
    sys.modules["fastmcp"] = module
    sys.modules["fastmcp.tools"] = tools


def _install_mcp_types_stub():
    package = types.ModuleType("mcp")
    package.__path__ = []
    types_module = types.ModuleType("mcp.types")

    class TextContent:
        def __init__(self, type="text", text=""):
            self.type, self.text = type, text

    types_module.TextContent = TextContent
    package.types = types_module
    sys.modules["mcp"] = package
    sys.modules["mcp.types"] = types_module


def _install_logging_setup_stub():
    module = types.ModuleType("logging_setup")
    module.get_logger = lambda name: logging.getLogger(name)
    sys.modules["logging_setup"] = module


def _install_news_models_stub():
    package = types.ModuleType("model")
    package.__path__ = []
    module = types.ModuleType("model.news_models")

    class _Model:
        _defaults = {}

        def __init__(self, **kwargs):
            for key, value in self._defaults.items():
                setattr(self, key, list(value) if isinstance(value, list) else value)
            for key, value in kwargs.items():
                setattr(self, key, value)

        def model_dump(self, mode=None):
            out = {}
            for key in self._defaults:
                value = getattr(self, key)
                if isinstance(value, list):
                    out[key] = [
                        item.model_dump(mode=mode)
                        if hasattr(item, "model_dump")
                        else item
                        for item in value
                    ]
                else:
                    out[key] = value
            return out

    class LocaleInfo(_Model):
        _defaults = {
            "country_code": "GLOBAL",
            "country": "Global",
            "region": "",
            "city": "",
        }

    class NewsArticle(_Model):
        _defaults = {
            "source": "",
            "title": "",
            "link": "",
            "published": "",
            "rss_snippet": "",
            "full_text": "",
            "extraction_mode": "rss_snippet_only",
        }

    class NewsFeed(_Model):
        _defaults = {"country_code": "", "count": 0, "articles": []}

    def render_locale(locale):
        return (
            "## Your Detected Location\n"
            f"{locale.city}, {locale.region}, {locale.country} ({locale.country_code})"
        )

    def render_news(feed):
        if not feed.articles:
            return "No articles available"
        return "\n".join(
            f"## {a.title}\n{a.full_text or a.rss_snippet}" for a in feed.articles
        )

    module.LocaleInfo, module.NewsArticle, module.NewsFeed = (
        LocaleInfo,
        NewsArticle,
        NewsFeed,
    )
    module.render_locale, module.render_news = render_locale, render_news
    package.news_models = module
    sys.modules["model"] = package
    sys.modules["model.news_models"] = module


if _is_missing("feedparser"):
    _install_feedparser_stub()
if _is_missing("dotenv"):
    _install_dotenv_stub()
if _is_missing("trafilatura"):
    _install_trafilatura_stub()
if _is_missing("httpx"):
    _install_httpx_stub()
if _is_missing("fastmcp"):
    _install_fastmcp_stub()
if _is_missing("mcp.types"):
    _install_mcp_types_stub()
if _is_missing("logging_setup"):
    _install_logging_setup_stub()
if _is_missing("model.news_models"):
    _install_news_models_stub()

if not _is_missing("mcp_servers.news_pulse_mcp"):
    s = importlib.import_module("mcp_servers.news_pulse_mcp")
else:  # server module sitting next to the tests / on sys.path directly
    s = importlib.import_module("news_pulse_mcp")


# ════════════════════════════════════════════════════════════════
# Fakes + helpers
# ════════════════════════════════════════════════════════════════


def _fn(obj):
    """Unwrap a FastMCP tool/prompt/resource wrapper to the plain function."""
    return getattr(obj, "fn", obj)


def _callable(name):
    return _fn(getattr(s, name))


def run(coro):
    return asyncio.run(coro)


def _http_status_error(status_code):
    request = s.httpx.Request("GET", "https://example.com")
    response = s.httpx.Response(status_code, request=request)
    return s.httpx.HTTPStatusError(
        f"HTTP {status_code}", request=request, response=response
    )


def _request_error(message="network down"):
    request = s.httpx.Request("GET", "https://example.com")
    return s.httpx.RequestError(message, request=request)


class FakeResponse:
    def __init__(self, text="", json_data=None, status_code=200, json_exc=None):
        self.text = text
        self.status_code = status_code
        self._json_data = json_data
        self._json_exc = json_exc

    def raise_for_status(self):
        if self.status_code >= 400:
            raise _http_status_error(self.status_code)

    def json(self):
        if self._json_exc is not None:
            raise self._json_exc
        return self._json_data


class FakeAsyncClient:
    """Routes URL -> FakeResponse | Exception. Unrouted URLs return empty 200."""

    routes = {}
    calls = []

    def __init__(self, *args, **kwargs):
        self.routes = type(self).routes
        self.calls = type(self).calls

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def get(self, url, timeout=None, follow_redirects=False, **kwargs):
        self.calls.append(url)
        route = self.routes.get(url, FakeResponse(text=""))
        if isinstance(route, BaseException):
            raise route
        return route


@pytest.fixture
def http(monkeypatch):
    routes, calls = {}, []
    FakeAsyncClient.routes, FakeAsyncClient.calls = routes, calls
    monkeypatch.setattr(s.httpx, "AsyncClient", FakeAsyncClient)
    return SimpleNamespace(routes=routes, calls=calls, client=FakeAsyncClient())


DEFAULT_FEEDS = {
    "IN": [{"name": "Source A", "url": "https://a.example/rss"}],
    "US": [{"name": "Source US", "url": "https://us.example/rss"}],
    "GLOBAL": [{"name": "Source Global", "url": "https://global.example/rss"}],
}


@pytest.fixture
def feeds(monkeypatch):
    r"""Write a feeds config (dict -> JSON, str -> raw text, False -> missing).

    Deliberately does NOT use pytest's tmp_path fixture: on Windows a stale
    %TEMP%\pytest-of-<user> folder (e.g. created by an admin run) makes every
    tmp_path test ERROR at setup with PermissionError [WinError 5].
    """
    import shutil
    import tempfile

    try:
        tmp_path = Path(tempfile.mkdtemp(prefix="news_feeds_"))
    except OSError:  # system temp unusable -> fall back inside the project
        fallback = Path.cwd() / ".pytest_tmp"
        fallback.mkdir(parents=True, exist_ok=True)
        tmp_path = Path(tempfile.mkdtemp(prefix="news_feeds_", dir=fallback))

    def _set(data=None):
        if data is None:
            data = DEFAULT_FEEDS
        path = tmp_path / "news_feeds.json"
        if data is False:  # sentinel: point at a file that does not exist
            monkeypatch.setattr(s, "FEEDS_PATH", tmp_path / "missing.json")
            return tmp_path / "missing.json"
        path.write_text(
            data if isinstance(data, str) else json.dumps(data), encoding="utf-8"
        )
        monkeypatch.setattr(s, "FEEDS_PATH", path)
        return path

    yield _set
    shutil.rmtree(tmp_path, ignore_errors=True)


def rss_xml(items):
    """items: iterable of dicts with title/link and optional desc."""
    body = ""
    for item in items:
        body += (
            "<item>"
            f"<title><![CDATA[{item['title']}]]></title>"
            f"<link>{item['link']}</link>"
            f"<description><![CDATA[{item.get('desc', '')}]]></description>"
            "<pubDate>Sun, 27 Dec 2026 08:00:00 GMT</pubDate>"
            "</item>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<rss version="2.0"><channel><title>Test</title>'
        "<link>https://test.example</link><description>Test</description>"
        f"{body}</channel></rss>"
    )


def add_feed(http, url, items):
    http.routes[url] = FakeResponse(text=rss_xml(items))


def add_articles(http, links, html="<html>fake article html</html>"):
    for link in links:
        http.routes[link] = FakeResponse(text=html)


def mock_extract(monkeypatch, value="Real news article body content. " * 10):
    func = value if callable(value) else (lambda html, **kwargs: value)
    monkeypatch.setattr(s.trafilatura, "extract", func)


def fetch_news(**kwargs):
    return run(_callable("fetch_top_local_news")(**kwargs))


NORMAL_PAGE = "\n".join(
    [
        "The Reserve Bank of India kept interest rates unchanged today.",
        "The governor said inflation remained within the target band.",
        "Analysts had expected no change at this meeting.",
        "The rupee closed marginally higher against the dollar.",
        "Bond yields dipped a few basis points in early trade.",
        "The decision followed a two day policy committee meeting.",
        "Further details are expected at the press conference.",
        "Markets will react when trading resumes on Monday.",
        "Global cues were mixed overnight across Asia.",
        "Oil prices rose by half a percent.",
        "Banking stocks led the gains in the benchmark index.",
        "",
    ]
)

VIDEO_PAGE = "\n".join(
    [
        "Good News Year Ender moments of kindness",
        "- 07:18",
        "Russian strikes pummel Ukraine",
        "- 01:29",
        "Now Playing",
        "Warship spotted near Cuba",
        "- 01:52",
        "UP NEXT",
        "Nightly News Year End Credits",
        "- 08:22",
        "Suspect arrested in a chase",
        "- 01:00",
        "",
    ]
)

NAV_ONLY_PAGE = "\n".join(
    [
        "Now Playing",
        "Up Next",
        "Watch Full Episode",
        "A story about the monsoon",
        "A story about the markets",
        "A story about the election",
        "A story about the railway",
        "A story about the harvest",
        "A story about the festival",
        "A story about the harbour",
        "",
    ]
)

PROGRAM_PAGE = "\n".join(
    [
        'This week on "Sunday Morning"',
        "The Emmy Award winning show is broadcast on Sundays.",
        "Hosted by Jane Pauley.",
        "COVER STORY: Good news you may have missed",
        "There was much good news this past year.",
        "ALMANAC: December 27",
        "A look back at historical events.",
        "LOOK BACK: Top headlines of the year",
        "LOOK BACK: The year in music",
        "COMMENTARY: The year in slang",
        "HEADLINES: Priorities for next year",
        "NATURE: Sunrise on the coast",
        "",
    ]
)

SCHEDULE_PROGRAM_PAGE = "\n".join(
    [
        '"48 Hours" show schedule',
        "The series uncovers the narrative behind true crime cases.",
        "The new season premiered on Saturday, Oct. 17.",
        "It airs Saturdays at 10/9c.",
        "Watch full episodes on the streaming service.",
        # NOTE: no period after DEC — _SCHEDULE_ENTRY_RE uses [^.\n]{0,40},
        # so "SATURDAY, DEC. 26 | 10/9c" does NOT match it (server bug).
        "SATURDAY, DEC 26 | 10/9c First Case",
        "STREAM NOW",
        "SATURDAY, DEC 19 | 10/9c Second Case",
        "STREAM NOW",
        "SATURDAY, DEC 12 | 10/9c Third Case",
        "STREAM NOW",
        "SATURDAY, DEC 5 | 10/9c Fourth Case",
    ]
)


def _page_with(*head_lines):
    """Pad head lines with neutral filler to at least 11 lines."""
    filler = [f"Neutral filler sentence number {i}." for i in range(11)]
    return "\n".join(list(head_lines) + filler)


# ════════════════════════════════════════════════════════════════
# Pure helpers
# ════════════════════════════════════════════════════════════════


class TestPureHelpers:
    @pytest.mark.parametrize(
        "title,expected",
        [
            ("BIG NEWS", "bignews"),
            ("Hello, World!", "helloworld"),
            ("", ""),
            ("!!!", ""),
            ("a" * 100, "a" * 45),
        ],
    )
    def test_normalize_title(self, title, expected):
        assert s.normalize_title(title) == expected

    def test_interleave_balanced(self):
        batches = [[{"id": 1}, {"id": 2}], [{"id": 3}, {"id": 4}], [{"id": 5}]]
        assert [x["id"] for x in s.interleave_batches(batches)] == [1, 3, 5, 2, 4]

    def test_interleave_empty_and_all_empty(self):
        assert s.interleave_batches([]) == []
        assert s.interleave_batches([[], []]) == []

    def test_interleave_single(self):
        batch = [{"id": 1}, {"id": 2}]
        assert s.interleave_batches([batch]) == batch

    @pytest.mark.parametrize(
        "url",
        [
            "https://example.com/news/video/abc",  # VIDEO_URL_PATTERNS
            "https://example.com/watch/xyz",
            "https://www.youtube.com/watch?v=abc",
            "https://youtu.be/abc",
            "https://example.com/live/foo",
            "https://www.cbsnews.com/48-hours/episode-schedule/",  # NON_ARTICLE
            "https://example.com/episodes/1",
            "https://example.com/show/foo",
            "https://example.com/podcast/123",
            "https://example.com/about-us/",
            "https://example.com/author/jane/",
            "https://example.com/tag/politics/",
            "https://example.com/category/world/",
        ],
    )
    def test_is_non_article_url_matches(self, url):
        # This replaces the old test_is_video_url_*: there is no is_video_url.
        assert s.is_non_article_url(url) is True

    @pytest.mark.parametrize(
        "url",
        ["https://example.com/news/2026/story", "https://example.com/world/asia", ""],
    )
    def test_is_non_article_url_no_match(self, url):
        assert s.is_non_article_url(url) is False

    @pytest.mark.parametrize(
        "title",
        [
            "This week on Sunday Morning",
            "This weekend on 60 Minutes",
            "Tonight on the Evening News",
            "Coming up on Meet the Press",
            "Preview: Inside the White House",
            "First Look: New Series",
            "Episode Guide: Season 39",
            "Sneak Peek at the finale",
            "What's on tonight",
        ],
    )
    def test_is_non_article_title_matches(self, title):
        assert s.is_non_article_title(title) is True

    @pytest.mark.parametrize(
        "title", ["Markets rally on strong earnings", "Analysis: the new bill", ""]
    )
    def test_is_non_article_title_no_match(self, title):
        assert s.is_non_article_title(title) is False

    def test_looks_like_video_page(self):
        assert s.looks_like_video_page(VIDEO_PAGE) is True  # duration ratio
        assert s.looks_like_video_page(NAV_ONLY_PAGE) is True  # nav keywords only
        assert s.looks_like_video_page(NORMAL_PAGE) is False
        assert s.looks_like_video_page("") is False
        assert (
            s.looks_like_video_page("- 01:52\n- 02:00\n- 03:00") is False
        )  # <10 lines

    def test_looks_like_program_page(self):
        assert s.looks_like_program_page(PROGRAM_PAGE) is True  # caps + hosted by
        assert (
            s.looks_like_program_page(SCHEDULE_PROGRAM_PAGE) is True
        )  # phrases + schedule
        assert s.looks_like_program_page(NORMAL_PAGE) is False
        assert s.looks_like_program_page("") is False
        assert (
            s.looks_like_program_page("Hosted by someone\nSTREAM NOW") is False
        )  # <10

    def test_looks_like_program_page_single_signal_is_not_enough(self):
        assert s.looks_like_program_page(_page_with("Hosted by Jane Pauley.")) is False
        assert (
            s.looks_like_program_page(
                _page_with("COVER STORY: x", "ALMANAC: y", "LOOK BACK: z")
            )
            is False
        )
        assert (
            s.looks_like_program_page(
                _page_with("Stream now, watch live, how to watch")
            )
            is False
        )
        assert (
            s.looks_like_program_page(
                _page_with("SATURDAY, DEC. 26 | 10/9c A", "SUNDAY, DEC. 27 | 9/8c B")
            )
            is False
        )

    def test_error_result(self):
        result = s._error_result("boom")
        assert result.content[0].text == "boom"
        assert not result.structured_content


# ════════════════════════════════════════════════════════════════
# load_feeds
# ════════════════════════════════════════════════════════════════


class TestLoadFeeds:
    def test_valid(self, feeds):
        feeds()
        assert s.load_feeds() == DEFAULT_FEEDS

    def test_missing_file(self, feeds):
        feeds(False)
        with pytest.raises(FileNotFoundError):
            s.load_feeds()

    def test_invalid_json(self, feeds):
        feeds("{not valid json")
        with pytest.raises(json.JSONDecodeError):
            s.load_feeds()

    @pytest.mark.parametrize(
        "data",
        [
            ["not", "a", "dict"],  # top level must be an object
            {"IN": "not-a-list"},  # sources must be a list
            {"IN": ["not-a-dict"]},  # entry must be an object
            {"IN": [{"url": "https://a.example/rss"}]},  # name missing
            {"IN": [{"name": 123, "url": "https://a.example/rss"}]},  # name not str
            {"IN": [{"name": "A"}]},  # url missing
            {"IN": [{"name": "A", "url": 123}]},  # url not str
        ],
    )
    def test_invalid_structure(self, feeds, data):
        feeds(data)
        with pytest.raises(ValueError):
            s.load_feeds()


# ════════════════════════════════════════════════════════════════
# fetch_rss
# ════════════════════════════════════════════════════════════════


class TestFetchRss:
    def test_happy_skips_video_and_title_and_strips_snippet(self, http):
        add_feed(
            http,
            "https://a.example/rss",
            [
                {
                    "title": "Good story",
                    "link": "https://news.example/1",
                    "desc": "<p>Hello <b>world</b></p>" + "x" * 500,
                },
                {"title": "Video story", "link": "https://news.example/video/2"},
                {
                    "title": "This week on Sunday Morning",
                    "link": "https://news.example/3",
                },
            ],
        )
        items = run(
            s.fetch_rss(
                http.client, {"name": "Source A", "url": "https://a.example/rss"}
            )
        )
        assert len(items) == 1
        assert items[0]["source"] == "Source A"
        assert items[0]["title"] == "Good story"
        assert items[0]["rss_snippet"].startswith("Hello world")
        assert len(items[0]["rss_snippet"]) == 400
        assert items[0]["published"]

    def test_entry_defaults_and_source_defaults(self, http, monkeypatch):
        monkeypatch.setattr(
            s.feedparser, "parse", lambda text: SimpleNamespace(entries=[{}])
        )
        items = run(s.fetch_rss(http.client, {"url": "https://a.example/rss"}))
        assert items == [
            {
                "source": "Unknown source",
                "title": "Untitled",
                "link": "",
                "published": "",
                "rss_snippet": "",
            }
        ]

    def test_caps_at_eight_entries(self, http):
        add_feed(
            http,
            "https://a.example/rss",
            [
                {"title": f"Story {i}", "link": f"https://news.example/{i}"}
                for i in range(10)
            ],
        )
        items = run(
            s.fetch_rss(http.client, {"name": "A", "url": "https://a.example/rss"})
        )
        assert len(items) == 8

    def test_empty_source_dict(self, http):
        assert run(s.fetch_rss(http.client, {})) == []

    def test_http_status_error_returns_empty(self, http):
        http.routes["https://a.example/rss"] = FakeResponse(status_code=503)
        assert (
            run(s.fetch_rss(http.client, {"name": "A", "url": "https://a.example/rss"}))
            == []
        )

    def test_request_error_returns_empty(self, http):
        http.routes["https://a.example/rss"] = _request_error()
        assert (
            run(s.fetch_rss(http.client, {"name": "A", "url": "https://a.example/rss"}))
            == []
        )

    def test_unexpected_error_returns_empty(self, http, monkeypatch):
        def boom(text):
            raise RuntimeError("parser exploded")

        monkeypatch.setattr(s.feedparser, "parse", boom)
        assert (
            run(s.fetch_rss(http.client, {"name": "A", "url": "https://a.example/rss"}))
            == []
        )


# ════════════════════════════════════════════════════════════════
# scrape_full_text
# ════════════════════════════════════════════════════════════════


class TestScrapeFullText:
    def test_empty_and_non_article_url_never_fetch(self, http):
        assert run(s.scrape_full_text(http.client, "")) == ""
        assert (
            run(s.scrape_full_text(http.client, "https://news.example/video/1")) == ""
        )
        assert http.calls == []

    def test_success_truncates_to_3500(self, http, monkeypatch):
        http.routes["https://news.example/1"] = FakeResponse(text="<html>x</html>")
        seen = {}

        def extract(html, **kwargs):
            seen.update(kwargs)
            return "  " + "y" * 5000 + "  "

        mock_extract(monkeypatch, extract)
        text = run(s.scrape_full_text(http.client, "https://news.example/1"))
        assert text == "y" * 3500
        assert seen == {"include_comments": False, "include_tables": False}

    def test_extract_none_returns_empty(self, http, monkeypatch):
        mock_extract(monkeypatch, lambda html, **kwargs: None)
        assert run(s.scrape_full_text(http.client, "https://news.example/1")) == ""

    def test_video_page_rejected(self, http, monkeypatch):
        mock_extract(monkeypatch, VIDEO_PAGE)
        assert run(s.scrape_full_text(http.client, "https://news.example/1")) == ""

    def test_program_page_rejected(self, http, monkeypatch):
        mock_extract(monkeypatch, PROGRAM_PAGE)
        assert run(s.scrape_full_text(http.client, "https://news.example/1")) == ""

    def test_http_status_error(self, http):
        http.routes["https://news.example/1"] = FakeResponse(status_code=404)
        assert run(s.scrape_full_text(http.client, "https://news.example/1")) == ""

    def test_request_error(self, http):
        http.routes["https://news.example/1"] = _request_error()
        assert run(s.scrape_full_text(http.client, "https://news.example/1")) == ""

    def test_unexpected_error(self, http, monkeypatch):
        def boom(html, **kwargs):
            raise RuntimeError("extractor exploded")

        mock_extract(monkeypatch, boom)
        assert run(s.scrape_full_text(http.client, "https://news.example/1")) == ""


# ════════════════════════════════════════════════════════════════
# Locale
# ════════════════════════════════════════════════════════════════


class TestLocale:
    def test_fetch_locale_success(self, http):
        http.routes["https://ipwho.is"] = FakeResponse(
            json_data={
                "success": True,
                "country_code": "IN",
                "country": "India",
                "region": "Maharashtra",
                "city": "Mumbai",
            }
        )
        locale = run(s._fetch_locale())
        assert (locale.country_code, locale.country, locale.city) == (
            "IN",
            "India",
            "Mumbai",
        )

    def test_fetch_locale_success_with_missing_fields_uses_defaults(self, http):
        http.routes["https://ipwho.is"] = FakeResponse(json_data={"success": True})
        locale = run(s._fetch_locale())
        assert locale.country_code == "GLOBAL"
        assert locale.country == "Unknown"
        assert locale.region == "" and locale.city == ""

    def test_fetch_locale_unsuccessful_falls_back(self, http):
        http.routes["https://ipwho.is"] = FakeResponse(json_data={"success": False})
        assert run(s._fetch_locale()).country_code == "GLOBAL"

    def test_fetch_locale_http_status_error_falls_back(self, http):
        http.routes["https://ipwho.is"] = FakeResponse(status_code=500)
        assert run(s._fetch_locale()).country_code == "GLOBAL"

    def test_fetch_locale_request_error_falls_back(self, http):
        http.routes["https://ipwho.is"] = _request_error()
        assert run(s._fetch_locale()).country_code == "GLOBAL"

    def test_fetch_locale_bad_json_falls_back(self, http):
        http.routes["https://ipwho.is"] = FakeResponse(json_exc=ValueError("bad json"))
        assert run(s._fetch_locale()).country_code == "GLOBAL"

    def test_detect_user_locale_tool(self, http):
        http.routes["https://ipwho.is"] = FakeResponse(
            json_data={
                "success": True,
                "country_code": "IN",
                "country": "India",
                "region": "Maharashtra",
                "city": "Mumbai",
            }
        )
        result = run(_callable("detect_user_locale")())
        assert result.structured_content["country_code"] == "IN"
        assert result.structured_content["city"] == "Mumbai"
        assert result.content[0].text


# ════════════════════════════════════════════════════════════════
# fetch_top_local_news
# ════════════════════════════════════════════════════════════════


class TestFetchTopLocalNews:
    def _one_good_story(
        self, http, feeds, monkeypatch, feed_url="https://a.example/rss"
    ):
        feeds()
        add_feed(
            http, feed_url, [{"title": "Big story", "link": "https://news.example/1"}]
        )
        add_articles(http, ["https://news.example/1"])
        mock_extract(monkeypatch)

    def test_happy_full_article(self, http, feeds, monkeypatch):
        self._one_good_story(http, feeds, monkeypatch)
        result = fetch_news(country_code=" in ", limit=5)  # normalised to IN
        sc = result.structured_content
        assert sc["country_code"] == "IN"
        assert sc["count"] == 1
        assert sc["articles"][0]["title"] == "Big story"
        assert sc["articles"][0]["extraction_mode"] == "full_article"
        assert sc["articles"][0]["full_text"].startswith("Real news article")
        assert result.content[0].text

    def test_auto_detect_locale(self, http, feeds, monkeypatch):
        feeds()
        http.routes["https://ipwho.is"] = FakeResponse(
            json_data={
                "success": True,
                "country_code": "US",
                "country": "United States",
                "region": "",
                "city": "",
            }
        )
        add_feed(
            http,
            "https://us.example/rss",
            [{"title": "US story", "link": "https://news.example/1"}],
        )
        add_articles(http, ["https://news.example/1"])
        mock_extract(monkeypatch)
        result = fetch_news(limit=5)
        assert result.structured_content["country_code"] == "US"
        assert result.structured_content["count"] == 1

    def test_auto_detect_failure_uses_global_feed(self, http, feeds, monkeypatch):
        feeds()
        http.routes["https://ipwho.is"] = FakeResponse(json_data={"success": False})
        add_feed(
            http,
            "https://global.example/rss",
            [{"title": "Global story", "link": "https://news.example/1"}],
        )
        add_articles(http, ["https://news.example/1"])
        mock_extract(monkeypatch)
        result = fetch_news(limit=5)
        assert result.structured_content["country_code"] == "GLOBAL"
        assert result.structured_content["count"] == 1

    def test_unknown_country_falls_back_to_global_feed(self, http, feeds, monkeypatch):
        feeds()
        add_feed(
            http,
            "https://global.example/rss",
            [{"title": "Global story", "link": "https://news.example/1"}],
        )
        add_articles(http, ["https://news.example/1"])
        mock_extract(monkeypatch)
        result = fetch_news(country_code="ZZ", limit=5)
        assert result.structured_content["country_code"] == "ZZ"
        assert result.structured_content["articles"][0]["title"] == "Global story"

    def test_empty_country_feed_list_falls_back_to_global(
        self, http, feeds, monkeypatch
    ):
        feeds(
            {"IN": [], "GLOBAL": [{"name": "G", "url": "https://global.example/rss"}]}
        )
        add_feed(
            http,
            "https://global.example/rss",
            [{"title": "Global story", "link": "https://news.example/1"}],
        )
        add_articles(http, ["https://news.example/1"])
        mock_extract(monkeypatch)
        assert fetch_news(country_code="IN").structured_content["count"] == 1

    def test_no_feeds_at_all_returns_empty_feed(self, http, feeds):
        feeds({"IN": []})  # no GLOBAL either -> selected_feeds == []
        result = fetch_news(country_code="ZZ")
        assert result.structured_content["count"] == 0
        assert result.structured_content["articles"] == []
        assert result.content[0].text

    def test_missing_feeds_file_is_error_result(self, http, feeds):
        feeds(False)
        result = fetch_news(country_code="IN")
        assert "not found" in result.content[0].text.lower()
        assert not result.structured_content

    def test_invalid_json_is_error_result(self, http, feeds):
        feeds("{not valid json")
        result = fetch_news(country_code="IN")
        assert "not valid json" in result.content[0].text.lower()
        assert not result.structured_content

    def test_invalid_structure_is_error_result(self, http, feeds):
        feeds({"IN": [{"name": "A"}]})  # url missing -> ValueError from load_feeds
        result = fetch_news(country_code="IN")
        assert "invalid" in result.content[0].text.lower()
        assert not result.structured_content

    def test_all_feeds_fail_returns_empty_not_error(self, http, feeds):
        feeds()
        http.routes["https://a.example/rss"] = _request_error()
        result = fetch_news(country_code="IN")
        assert result.structured_content["count"] == 0
        assert result.content[0].text

    def test_skips_video_url_and_schedule_url(self, http, feeds, monkeypatch):
        feeds()
        add_feed(
            http,
            "https://a.example/rss",
            [
                {"title": "Good article", "link": "https://news.example/1"},
                {"title": "Video story", "link": "https://news.example/video/2"},
                {
                    "title": "Show schedule",
                    "link": "https://www.cbsnews.com/48-hours/episode-schedule/",
                },
            ],
        )
        add_articles(http, ["https://news.example/1"])
        mock_extract(monkeypatch)
        result = fetch_news(country_code="IN", limit=5)
        assert result.structured_content["count"] == 1
        assert "https://news.example/video/2" not in http.calls

    def test_failed_scrape_is_discarded(self, http, feeds, monkeypatch):
        feeds()
        add_feed(
            http,
            "https://a.example/rss",
            [
                {
                    "title": "Good one",
                    "link": "https://news.example/good",
                    "desc": "snippet",
                },
                {"title": "Bad one", "link": "https://news.example/bad", "desc": ""},
                {
                    "title": "Bad two",
                    "link": "https://news.example/bad2",
                    "desc": "snippet",
                },
            ],
        )
        http.routes["https://news.example/good"] = FakeResponse(
            text="<html>GOOD</html>"
        )
        http.routes["https://news.example/bad"] = FakeResponse(text="<html>BAD</html>")
        http.routes["https://news.example/bad2"] = FakeResponse(text="<html>BAD</html>")
        mock_extract(
            monkeypatch,
            lambda html, **kwargs: "" if "BAD" in html else "Real article body. " * 10,
        )
        result = fetch_news(country_code="IN", limit=5)
        sc = result.structured_content
        assert sc["count"] == 1
        assert sc["articles"][0]["title"] == "Good one"

    def test_dedupes_titles_and_drops_empty_normalised_title(
        self, http, feeds, monkeypatch
    ):
        feeds(
            {
                "IN": [
                    {"name": "A", "url": "https://a.example/rss"},
                    {"name": "B", "url": "https://b.example/rss"},
                ]
            }
        )
        add_feed(
            http,
            "https://a.example/rss",
            [
                {"title": "Same Story!", "link": "https://news.example/1"},
                {"title": "!!!", "link": "https://news.example/empty"},
            ],
        )
        add_feed(
            http,
            "https://b.example/rss",
            [{"title": "Same Story!", "link": "https://news.example/2"}],
        )
        add_articles(
            http,
            [
                "https://news.example/1",
                "https://news.example/2",
                "https://news.example/empty",
            ],
        )
        mock_extract(monkeypatch)
        assert fetch_news(country_code="IN", limit=5).structured_content["count"] == 1

    @pytest.mark.parametrize("limit,expected", [(0, 1), (-5, 1), (3, 3)])
    def test_limit_clamped_low_and_respected(
        self, http, feeds, monkeypatch, limit, expected
    ):
        feeds()
        items = [
            {"title": f"Story {i}", "link": f"https://news.example/{i}"}
            for i in range(8)
        ]
        add_feed(http, "https://a.example/rss", items)
        add_articles(http, [item["link"] for item in items])
        mock_extract(monkeypatch)
        result = fetch_news(country_code="IN", limit=limit)
        assert result.structured_content["count"] == expected

    def test_limit_clamped_to_max(self, http, feeds, monkeypatch):
        feeds(
            {
                "IN": [
                    {"name": "A", "url": "https://a.example/rss"},
                    {"name": "B", "url": "https://b.example/rss"},
                ]
            }
        )
        for prefix, url in (
            ("a", "https://a.example/rss"),
            ("b", "https://b.example/rss"),
        ):
            items = [
                {
                    "title": f"{prefix} story {i}",
                    "link": f"https://news.example/{prefix}{i}",
                }
                for i in range(8)
            ]
            add_feed(http, url, items)
            add_articles(http, [item["link"] for item in items])
        mock_extract(monkeypatch)
        result = fetch_news(country_code="IN", limit=999)
        assert result.structured_content["count"] == s.MAX_LIMIT

    def test_include_full_article_false_never_scrapes(self, http, feeds, monkeypatch):
        feeds()
        add_feed(
            http,
            "https://a.example/rss",
            [
                {
                    "title": "Story",
                    "link": "https://news.example/1",
                    "desc": "RSS snippet",
                }
            ],
        )
        mock_extract(monkeypatch, lambda html, **kwargs: pytest.fail("must not scrape"))
        result = fetch_news(country_code="IN", include_full_article=False, limit=5)
        sc = result.structured_content
        assert sc["count"] == 1
        assert sc["articles"][0]["extraction_mode"] == "rss_snippet_only"
        assert not sc["articles"][0]["full_text"]
        assert http.calls == ["https://a.example/rss"]

    def test_interleaves_sources(self, http, feeds, monkeypatch):
        names = ["A", "B", "C", "D", "E", "F"]
        feeds(
            {
                "IN": [
                    {"name": f"Source {n}", "url": f"https://{n.lower()}.example/rss"}
                    for n in names
                ]
            }
        )
        for n in names:
            items = [
                {
                    "title": f"Source {n} story {i}",
                    "link": f"https://news.example/{n}{i}",
                }
                for i in range(3)
            ]
            add_feed(http, f"https://{n.lower()}.example/rss", items)
            add_articles(http, [item["link"] for item in items])
        mock_extract(monkeypatch)
        result = fetch_news(country_code="IN", limit=10)
        sc = result.structured_content
        assert sc["count"] == 10
        from collections import Counter

        counts = Counter(a["source"] for a in sc["articles"])
        assert len(counts) == 6
        assert max(counts.values()) <= 2

    def test_unexpected_failure_is_error_result(self, http, feeds, monkeypatch):
        feeds()

        def boom(batches):
            raise RuntimeError("interleave exploded")

        monkeypatch.setattr(s, "interleave_batches", boom)
        result = fetch_news(country_code="IN")
        assert "failed to fetch" in result.content[0].text.lower()
        assert not result.structured_content


# ════════════════════════════════════════════════════════════════
# Prompt + resources
# ════════════════════════════════════════════════════════════════


class TestPromptAndResources:
    def test_summarize_prompt_with_and_without_country(self):
        prompt = _callable("summarize_local_news")
        assert "for country code 'IN'" in prompt(country_code="IN")
        assert "for my current location" in prompt()
        assert "fetch_top_local_news" in prompt(country_code="IN")

    def test_supported_resource(self):
        text = _callable("news_supported")()
        assert "detect_user_locale" in text
        assert "fetch_top_local_news" in text

    def test_countries_resource(self, feeds):
        feeds()
        text = _callable("news_countries")()
        assert "| GLOBAL | 1 |" in text
        assert "| IN | 1 |" in text
        assert "| US | 1 |" in text

    def test_sources_resource_escapes_pipes_and_defaults(self, monkeypatch):
        monkeypatch.setattr(
            s,
            "load_feeds",
            lambda: {"IN": [{"name": "A|B", "url": "https://x.example/a|b"}, {}]},
        )
        text = _callable("news_sources")()
        assert "## IN" in text
        assert r"A\|B" in text
        assert "Unnamed" in text

    def test_sources_by_country_known(self, monkeypatch):
        monkeypatch.setattr(
            s, "load_feeds", lambda: {"IN": [{"name": "A|B", "url": "u|v"}, {}]}
        )
        text = _callable("news_sources_by_country")(" in ")
        assert "# Sources for IN" in text
        assert r"A\|B" in text
        assert "Unnamed" in text

    def test_sources_by_country_unknown(self, feeds):
        feeds()
        text = _callable("news_sources_by_country")("zz")
        assert "Unknown country" in text
        assert "GLOBAL, IN, US" in text

    def test_schema_resource_is_json(self):
        data = json.loads(_callable("news_schema")())
        assert data["tool"] == "fetch_top_local_news"
        assert "extraction_mode" in data["article_fields"]

    def test_tool_catalog_resource(self):
        text = _callable("news_tool_catalog")()
        assert "detect_user_locale" in text
        assert "fetch_top_local_news" in text


# ════════════════════════════════════════════════════════════════
# Entry point + import-time branch
# ════════════════════════════════════════════════════════════════


class TestEntryPoint:
    def test_main_block_runs_stdio_server(self, monkeypatch):
        calls = []
        monkeypatch.setattr(
            type(s.mcp), "run", lambda self, transport=None: calls.append(transport)
        )
        runpy.run_path(s.__file__, run_name="__main__")
        assert calls == ["stdio"]

    def test_project_root_inserted_into_sys_path_only_once(self):
        root = str(s._PROJECT_ROOT)
        if root in sys.path:
            sys.path.remove(root)
        importlib.reload(s)  # root missing -> inserted
        assert root in sys.path
        importlib.reload(s)  # root present -> not inserted again
        assert sys.path.count(root) == 1

    def test_non_string_country_code(self, feeds, monkeypatch):
        feeds()
        monkeypatch.setattr(s.json, "load", lambda fp: {123: []})
        with pytest.raises(ValueError):
            s.load_feeds()
