"""Batch 3 案10（姉妹媒体 Hacker News / Reddit 疎結合シグナル・SSRF防止・Web/LINE連携）テスト。"""

import datetime
import json
import re
import shutil
import subprocess
from pathlib import Path

import build_pages
import curate_morning_brief
import line_notifier
import sister_signals

REPO_ROOT = Path(__file__).resolve().parents[1]
REAL_INDEX_HTML = REPO_ROOT / "docs" / "index.html"


def test_fetch_sister_signals_parses_rss_and_note_api_with_ssrf_guards(monkeypatch):
    """RSS と note v3 API をモックで検証し、不正ホスト・不正 note_id へアクセスしないことを確認。"""
    now = datetime.datetime(2026, 12, 1, 7, 10, tzinfo=sister_signals.JST)
    rss_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel>
      <item>
        <title>Hacker News日本語解説 2026-12-01</title>
        <link>https://note.com/fujikawa/n/nhn12345678</link>
        <pubDate>Mon, 30 Nov 2026 21:25:00 GMT</pubDate>
      </item>
      <item>
        <title>Reddit日本語解説 2026-12-01</title>
        <link>https://note.com/fujikawa/n/nrd87654321</link>
        <pubDate>Mon, 30 Nov 2026 21:35:00 GMT</pubDate>
      </item>
      <item>
        <title>Hacker News日本語解説 攻撃ホスト</title>
        <link>https://evil.example.com/n/nevil99999</link>
        <pubDate>Mon, 30 Nov 2026 21:30:00 GMT</pubDate>
      </item>
      <item>
        <title>Reddit日本語解説 パストラバーサル</title>
        <link>https://note.com/fujikawa/n/..%2Fadmin</link>
        <pubDate>Mon, 30 Nov 2026 21:30:00 GMT</pubDate>
      </item>
      <item>
        <title>Hacker News日本語解説 3日前</title>
        <link>https://note.com/fujikawa/n/nold0000000</link>
        <pubDate>Fri, 27 Nov 2026 21:25:00 GMT</pubDate>
      </item>
    </channel></rss>
    """
    hn_json = {
        "data": {
            "body": (
                '<h2>OpenAI Releases Fast Model</h2>'
                '<p><a href="https://openai.com/index/fast-model?utm_source=rss">公式</a></p>'
                '<h2>DeepSeek V3.2 Benchmark</h2>'
                '<p><a href="https://github.com/deepseek-ai/v3">Repo</a></p>'
            )
        }
    }
    rd_json = {
        "data": {
            "body": (
                '<h2>Local Llama Quantization Guide</h2>'
                '<p><a href="https://huggingface.co/meta-llama/guide">HF</a></p>'
            )
        }
    }

    called_urls = []

    def fake_get(url, timeout=4.0):
        called_urls.append((url, timeout))
        if url == sister_signals.NOTE_RSS_URL:
            return rss_xml
        if url == "https://note.com/api/v3/notes/nhn12345678":
            return json.dumps(hn_json)
        if url == "https://note.com/api/v3/notes/nrd87654321":
            return json.dumps(rd_json)
        raise AssertionError(f"許可されない URL へのアクセス: {url}")

    monkeypatch.setattr(sister_signals, "_http_get_text", fake_get)

    res = sister_signals.fetch_sister_signals(now=now)
    assert [u for u, _ in called_urls] == [
        sister_signals.NOTE_RSS_URL,
        "https://note.com/api/v3/notes/nhn12345678",
        "https://note.com/api/v3/notes/nrd87654321",
    ]
    assert all(0 < t <= 4.0 for _, t in called_urls)
    assert len(res["sister_links"]) == 2
    assert res["sister_links"][0]["name"] == "Hacker News日本語解説"
    assert res["sister_links"][1]["name"] == "Reddit日本語解説"
    assert len(res["items"]) == 3
    assert res["items"][0]["label"] == "HNでも話題"
    assert res["items"][2]["label"] == "Redditでも話題"


def test_fetch_sister_signals_failure_and_budget_never_raises(monkeypatch):
    """ネットワーク障害・不正XML・時間予算超過時も例外を出さず空結果を返す。"""
    def fail_get(url, timeout=4.0):
        raise TimeoutError("simulated timeout")

    monkeypatch.setattr(sister_signals, "_http_get_text", fail_get)
    assert sister_signals.fetch_sister_signals() == {"sister_links": [], "items": []}

    monkeypatch.setattr(sister_signals, "_http_get_text", lambda u, timeout=4.0: "<broken-xml")
    assert sister_signals.fetch_sister_signals() == {"sister_links": [], "items": []}

    assert sister_signals.fetch_sister_signals(budget_sec=0.0) == {"sister_links": [], "items": []}


def test_http_get_text_caps_response_bytes(monkeypatch):
    """_http_get_text() がレスポンス読み込みを 2MB 上限に制限することを確認。"""
    read_limits = []

    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, n=-1):
            read_limits.append(n)
            return b"ok"

    monkeypatch.setattr(sister_signals.urllib.request, "urlopen", lambda req, timeout=4.0: FakeResp())
    assert sister_signals._http_get_text("https://note.com/fujikawa/rss") == "ok"
    assert read_limits == [2 * 1024 * 1024]


def test_match_community_signal_url_and_token_matching(monkeypatch):
    """URL 正規化一致・具体語を含む3語以上一致・頻出AI語のみの誤マッチ防止を検証。"""
    items = [
        {
            "source": "HN",
            "title": "DeepSeek R2 Inference Engine",
            "urls": ["https://www.github.com/deepseek-ai/r2/"],
            "note_url": "https://note.com/fujikawa/n/nhn1234",
            "label": "HNでも話題",
        },
        {
            "source": "Reddit",
            "title": "Claude Sonnet 4.5 Coding Benchmarks",
            "urls": ["https://anthropic.com/news/sonnet"],
            "note_url": "https://note.com/fujikawa/n/nrd5678",
            "label": "Redditでも話題",
        },
        {
            "source": "HN",
            "title": "OpenAI ChatGPT Agent Coding Guide",
            "urls": ["https://openai.com/news/agent-guide"],
            "note_url": "https://note.com/fujikawa/n/nhn9999",
            "label": "HNでも話題",
        },
    ]

    # URL 正規化一致（www. / 末尾 / / utm_source 無視）
    sig_url = sister_signals.match_community_signal(
        {"title_ja": "日本語のみ見出し", "url": "https://github.com/deepseek-ai/r2?utm_source=x"},
        items,
    )
    assert sig_url == {"source": "HN", "label": "HNでも話題", "url": "https://note.com/fujikawa/n/nhn1234"}

    # 具体語を含む3語以上一致（claude, sonnet, benchmarks）
    sig_tok = sister_signals.match_community_signal(
        {"title_ja": "AnthropicがClaude Sonnet新世代のBenchmarksを公開", "url": "https://techcrunch.com/a"},
        items,
    )
    assert sig_tok == {"source": "Reddit", "label": "Redditでも話題", "url": "https://note.com/fujikawa/n/nrd5678"}

    # 頻出2語（Claude Coding）だけでは誤マッチしない
    assert sister_signals.match_community_signal(
        {"title_ja": "Claude Codingの最新活用法", "url": "https://example.com/x"},
        items,
    ) is None

    # 3語一致しても一般AI語・社名だけ（OpenAI, ChatGPT, Agent）では誤マッチしない
    assert sister_signals.match_community_signal(
        {"title_ja": "OpenAI ChatGPT Agentの新プラン", "url": "https://example.com/y"},
        items,
    ) is None

    # enrich_brief_with_sister_signals の結合確認
    monkeypatch.setattr(
        sister_signals,
        "fetch_sister_signals",
        lambda now=None: {
            "sister_links": [
                {"name": "Hacker News日本語解説", "title": "HN解説", "url": "https://note.com/fujikawa/n/nhn1234"}
            ],
            "items": items,
        },
    )
    brief = {
        "theme": "T",
        "articles": [
            {"title_ja": "Claude Sonnet 4.5 Coding Benchmarks解説", "url": "https://example.com/1"},
            {"title_ja": "無関係な国内ニュース", "url": "https://example.com/2"},
        ],
    }
    enriched = sister_signals.enrich_brief_with_sister_signals(brief)
    assert len(enriched["sister_links"]) == 1
    assert enriched["articles"][0]["community_signal"]["label"] == "Redditでも話題"
    assert "community_signal" not in enriched["articles"][1]


def test_curate_save_morning_brief_preserves_sister_links_and_signals(tmp_path, monkeypatch):
    """save_morning_brief() が sister_links と記事 community_signal を JSON へ保存する。"""
    monkeypatch.setattr(curate_morning_brief, "NEWS_BOT_OUTPUT_DIR", str(tmp_path))
    brief = {
        "theme": "T",
        "morning_comment": "C",
        "sister_links": [
            {"name": "Hacker News日本語解説", "title": "HN朝刊", "url": "https://note.com/fujikawa/n/nhn1234"}
        ],
        "articles": [
            {
                "title_ja": "記事A",
                "summary_ja": "要約A",
                "url": "https://example.com/a",
                "community_signal": {
                    "source": "HN",
                    "label": "HNでも話題",
                    "url": "https://note.com/fujikawa/n/nhn1234",
                },
            }
        ],
    }
    json_path = Path(curate_morning_brief.save_morning_brief(brief))
    saved = json.loads(json_path.read_text(encoding="utf-8"))
    assert saved["sister_links"] == brief["sister_links"]
    assert saved["articles"][0]["community_signal"]["label"] == "HNでも話題"


def test_build_pages_and_index_html_render_sister_signals_with_xss_and_compat(tmp_path, monkeypatch):
    """build_pages.py と docs/index.html(Node VM) で姉妹リンク・バッジ描画・XSS防御・旧JSON互換を検証。"""
    output_dir = tmp_path / "output"
    docs_dir = tmp_path / "docs"
    (docs_dir / "columns").mkdir(parents=True)
    output_dir.mkdir()
    shutil.copy(REAL_INDEX_HTML, docs_dir / "index.html")

    brief = {
        "theme": "テーマ",
        "morning_comment": "コメント",
        "sister_links": [
            {"name": "Hacker News日本語解説", "title": "HN今日の話題 <script>alert(1)</script>", "url": "https://note.com/fujikawa/n/nhn1234"},
            {"name": "不正リンク", "title": "XSS", "url": "javascript:alert(2)"},
        ],
        "articles": [
            {
                "title_ja": "記事1",
                "category": "研究・技術",
                "summary_ja": "要約1",
                "source": "OpenAI",
                "url": "https://openai.com/1",
                "community_signal": {
                    "source": "HN",
                    "label": 'HNでも話題<img src=x onerror=alert(3)>',
                    "url": "https://note.com/fujikawa/n/nhn1234",
                },
            },
            {
                "title_ja": "記事2（不正シグナルURL）",
                "category": "ビジネス活用",
                "summary_ja": "要約2",
                "source": "TechCrunch",
                "url": "https://techcrunch.com/2",
                "community_signal": {
                    "source": "Reddit",
                    "label": "Redditでも話題",
                    "url": "javascript:alert(4)",
                },
            },
            {
                "title_ja": "記事3（旧形式）",
                "category": "日本市場",
                "summary_ja": "要約3",
                "source": "NHK",
                "url": "https://www.nhk.or.jp/3",
            },
        ],
    }
    (output_dir / "morning_brief_20261201.json").write_text(
        json.dumps(brief, ensure_ascii=False), encoding="utf-8"
    )
    monkeypatch.setattr(build_pages, "output_dir_path", str(output_dir))
    monkeypatch.setattr(build_pages, "__file__", str(tmp_path / "build_pages.py"))

    build_pages.build_pages()

    exported = json.loads((docs_dir / "2026-12-01.json").read_text(encoding="utf-8"))
    assert len(exported["sister_links"]) == 1
    assert exported["articles"][0]["community_signal"]["url"] == "https://note.com/fujikawa/n/nhn1234"
    assert exported["articles"][1]["community_signal"]["url"] == ""
    assert "community_signal" not in exported["articles"][2]

    rendered = (docs_dir / "index.html").read_text(encoding="utf-8")
    assert build_pages.OGP_FILENAME not in rendered
    prerender = rendered.split("<!-- PRERENDER_START -->")[1].split("<!-- PRERENDER_END -->")[0]
    assert "news-community-badge" in prerender
    assert "sister-links-panel" in prerender
    assert "<script>alert" not in prerender
    assert "<img " not in prerender
    assert "javascript:alert" not in prerender

    # Node VM で docs/index.html のクライアント描画を検証（3要素環境互換含む）
    node = shutil.which("node")
    assert node
    script_match = re.search(r"<script>\s*(.*?)\s*</script>", REAL_INDEX_HTML.read_text(encoding="utf-8"), re.DOTALL)
    assert script_match
    runner = r"""
const fs = require("fs");
const vm = require("vm");
const script = fs.readFileSync(0, "utf8");
const payload = JSON.parse(process.env.TEST_PAYLOAD);
const elements = {
    "update-time": { textContent: "" },
    "today-theme": { className: "", innerHTML: "" },
    "news-container": { innerHTML: "" },
};
const context = {
    URLSearchParams,
    window: { location: { search: "" } },
    document: { getElementById: (id) => elements[id] || null, querySelectorAll: () => [] },
    fetch: async () => ({ json: async () => payload }),
};
(async () => {
    vm.runInNewContext(script, context);
    await new Promise(r => setTimeout(r, 20));
    process.stdout.write(elements["news-container"].innerHTML);
})();
"""
    proc = subprocess.run(
        [node, "-e", runner],
        input=script_match.group(1),
        text=True,
        capture_output=True,
        env={"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin", "TEST_PAYLOAD": json.dumps(exported, ensure_ascii=False)},
        check=True,
    )
    js_html = proc.stdout
    assert "news-community-badge" in js_html
    assert "sister-links-panel" in js_html
    assert "Hacker News日本語解説：HN今日の話題" in js_html
    assert "<script>alert" not in js_html
    assert "<img " not in js_html
    assert "javascript:alert" not in js_html
    assert "undefined" not in js_html

    # 旧 JSON（sister_links / community_signal 欠損）でも空要素を出さない
    legacy_payload = {"updated": "2026年11月01日", "articles": [{"title": "旧", "category": "研究・技術", "summary": "S", "source": "X", "url": "https://example.com"}]}
    proc_legacy = subprocess.run(
        [node, "-e", runner],
        input=script_match.group(1),
        text=True,
        capture_output=True,
        env={"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin", "TEST_PAYLOAD": json.dumps(legacy_payload, ensure_ascii=False)},
        check=True,
    )
    assert "news-community-badge" not in proc_legacy.stdout
    assert "sister-links-panel" not in proc_legacy.stdout


def test_line_notifier_sister_signals_and_45kb_degradation(monkeypatch):
    """LINE FlexCarousel に姉妹バッジ・姉妹リンクボタンが入り、45KB 縮退時は省略される。"""
    articles = [
        {
            "title_ja": f"記事タイトル{i}",
            "summary_ja": f"要約テキスト{i} " * 4,
            "one_liner": f"一言{i}",
            "action_item": f"一手{i}",
            "category": "研究・技術",
            "url": f"https://example.com/{i}",
            **(
                {"community_signal": {"source": "HN", "label": "HNでも話題", "url": "https://note.com/fujikawa/n/nhn1234"}}
                if i == 1
                else {}
            ),
        }
        for i in range(1, 7)
    ]
    sister_links = [
        {"name": "Hacker News日本語解説", "title": "HN", "url": "https://note.com/fujikawa/n/nhn1234"},
        {"name": "Reddit日本語解説", "title": "RD", "url": "https://note.com/fujikawa/n/nrd5678"},
        {"name": "不正URL", "title": "BAD", "url": "javascript:alert(1)"},
    ]

    msg = line_notifier.create_news_carousel(
        articles,
        theme="テーマ",
        morning_comment="コメント",
        report_date="2026-12-01",
        sister_links=sister_links,
    )
    raw = json.loads(msg.to_json())
    bubbles = raw["contents"]["contents"]
    assert "[HNでも話題]" in json.dumps(bubbles[1], ensure_ascii=False)

    last_footer_buttons = bubbles[-1]["footer"]["contents"]
    uris = [b["action"]["uri"] for b in last_footer_buttons]
    labels = [b["action"]["label"] for b in last_footer_buttons]
    assert "https://note.com/fujikawa/n/nhn1234" in uris
    assert "https://note.com/fujikawa/n/nrd5678" in uris
    assert not any("javascript:" in u for u in uris)
    assert len(last_footer_buttons) == 4  # シェア + 過去検索 + HN + Reddit（不正はスキップ）
    assert all(len(lbl) <= 20 for lbl in labels)

    # 既存互換（sister_links=None）
    msg_compat = line_notifier.create_news_carousel(articles)
    assert len(json.loads(msg_compat.to_json())["contents"]["contents"][-1]["footer"]["contents"]) == 2

    # 45KB 超過縮退時（max_cards=3, include_sister_buttons=False）は姉妹ボタンが省略される
    huge_articles = [
        {
            "title_ja": f"記事{i}",
            "summary_ja": "あ" * 120,
            "one_liner": "い" * 80,
            "action_item": "う" * 90,
            "category": "研究・技術",
            "url": f"https://example.com/{i}",
        }
        for i in range(1, 11)
    ]
    monkeypatch.setattr(line_notifier, "_LINE_FLEX_JSON_MAX_BYTES", 5000)
    # 5000 は 3バブルでも超えうるため、3カード版だけ通る閾値を実測で設定
    msg_small = line_notifier._build_news_carousel(
        huge_articles, max_cards=3, summary_limit=40, action_limit=40,
        sister_links=sister_links, include_sister_buttons=False,
    )
    small_bytes = len(msg_small.to_json().encode("utf-8"))
    monkeypatch.setattr(line_notifier, "_LINE_FLEX_JSON_MAX_BYTES", small_bytes + 10)
    degraded = line_notifier._build_sized_carousel(
        huge_articles, theme="T", morning_comment="C", report_date="2026-12-01",
        sister_links=sister_links,
    )
    assert degraded is not None
    degraded_bubbles = json.loads(degraded.to_json())["contents"]["contents"]
    assert len(degraded_bubbles[-1]["footer"]["contents"]) == 2

    # send_news_to_line() が 1 メッセージ送信で sister_links を連携できる
    sent = []
    monkeypatch.setattr(line_notifier, "_push_messages", lambda msgs: sent.append(msgs) or True)
    assert line_notifier.send_news_to_line(articles, sister_links=sister_links) is True
    assert len(sent) == 1 and len(sent[0]) == 1
