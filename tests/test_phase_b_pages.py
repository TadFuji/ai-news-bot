"""Phase B Web 刷新（階層表示・30秒スキャン・図解パネル・検索アーカイブ・安全Markdown・404フォールバック）テスト。"""

import html
import json
import urllib.parse
import re
import shutil
import subprocess
from pathlib import Path

import build_pages

REPO_ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = REPO_ROOT / "docs"
REAL_INDEX_HTML = DOCS_DIR / "index.html"
REAL_ARCHIVE_HTML = DOCS_DIR / "archive.html"
REAL_COLUMN_HTML = DOCS_DIR / "column.html"


def _extract_inline_script(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    match = re.search(r"<script>\s*(.*?)\s*</script>", text, re.DOTALL)
    assert match, f"{path.name} にインライン <script> が見つからない"
    return match.group(1)


def _run_node(runner_js: str, stdin_text: str, env: dict[str, str]) -> dict:
    node = shutil.which("node")
    assert node, "node が見つからないためクライアント JS テストを実行できない"
    proc = subprocess.run(
        [node, "-e", runner_js],
        input=stdin_text,
        text=True,
        capture_output=True,
        env={"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin", **env},
        check=True,
    )
    return json.loads(proc.stdout)


def test_build_pages_exports_phase_b_fields_and_archive_index(tmp_path, monkeypatch):
    """新4フィールド出力・archive.json(theme+headlines)・sitemap除外・プリレンダ/XSS・ogp_latest非混入を検証。"""
    output_dir = tmp_path / "output"
    docs_dir = tmp_path / "docs"
    (docs_dir / "columns").mkdir(parents=True)
    output_dir.mkdir()
    shutil.copy(REAL_INDEX_HTML, docs_dir / "index.html")

    brief = {
        "theme": "本日の編集テーマ",
        "morning_comment": "編集長コメント",
        "articles": [
            {
                "title_ja": "看板記事タイトル",
                "category": "研究・技術",
                "summary_ja": "要約1",
                "one_liner": "一言ヘッドライン1",
                "why_important": "重要理由1",
                "action_item": "このプロンプトを試す",
                "source": "OpenAI Blog",
                "url": "https://openai.com/news/1",
                "evidence_level": "公式発表",
                "tier": "lead",
                "deep_context": "背景・構造の説明 <script>alert(1)</script>",
                "takeaway_type": "try_prompt",
                "jargon_note": "MoE とは <img src=x onerror=alert(2)> の解説",
            },
            {
                "title_ja": "速報記事タイトル",
                "category": "ビジネス活用",
                "summary_ja": "要約2",
                "one_liner": "一言ヘッドライン2",
                "action_item": "他社比30%削減",
                "source": "TechCrunch",
                "url": "https://techcrunch.com/2",
                "tier": "quick",
                "deep_context": "quick には出さない",
                "takeaway_type": "benchmark_or_cost",
                "jargon_note": "",
            },
            {
                "title_ja": "標準記事タイトル",
                "category": "リスク・規制",
                "summary_ja": "要約3",
                "action_item": "来月の会議を注視",
                "source": "ITmedia",
                "url": "https://www.itmedia.co.jp/3",
                "tier": "standard",
                "takeaway_type": "watch_point",
            },
            {
                "title_ja": "旧形式/型不正記事",
                "category": "日本市場",
                "summary_ja": "要約4",
                "action_item": "社内確認する",
                "source": "NHK",
                "url": "https://www.nhk.or.jp/4",
                "tier": 123,
                "deep_context": None,
                "takeaway_type": ["bad"],
                "jargon_note": None,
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
    assert exported["has_infographic"] is False
    a0, a1, a2, a3 = exported["articles"]
    assert a0["tier"] == "lead"
    assert a0["takeaway_type"] == "try_prompt"
    assert "背景・構造の説明" in a0["deep_context"]
    assert "MoE とは" in a0["jargon_note"]
    assert a3["tier"] == ""
    assert a3["deep_context"] == ""
    assert a3["takeaway_type"] == ""
    assert a3["jargon_note"] == ""

    # archive.json: コンパクト JSON かつ theme / headlines を含む
    archive_raw = (docs_dir / "archive.json").read_text(encoding="utf-8")
    assert "\n  " not in archive_raw
    archive_obj = json.loads(archive_raw)
    assert len(archive_obj["archives"]) == 1
    entry = archive_obj["archives"][0]
    assert entry["theme"] == "本日の編集テーマ"
    assert entry["headlines"][0] == "一言ヘッドライン1"
    assert entry["headlines"][2] == "標準記事タイトル"

    # sitemap.xml: global.html を含まない
    sitemap = (docs_dir / "sitemap.xml").read_text(encoding="utf-8")
    assert "global.html" not in sitemap
    assert "archive.html" in sitemap
    assert "column.html" in sitemap

    # index.html プリレンダ & OGP 契約
    rendered = (docs_dir / "index.html").read_text(encoding="utf-8")
    assert build_pages.OGP_FILENAME not in rendered
    assert f'og:image" content="{build_pages.WEB_BASE}{build_pages.OGP_CARD_FILENAME}"' in rendered
    prerender = rendered.split("<!-- PRERENDER_START -->")[1].split("<!-- PRERENDER_END -->")[0]

    assert 'id="rank-1"' in prerender
    assert 'data-tier="lead"' in prerender
    assert '<span class="news-tier" data-tier="lead">注目・深掘り</span>' in prerender
    assert '<span class="news-tier" data-tier="quick">速報</span>' in prerender
    assert "quick には出さない" not in prerender
    assert "🧪 試してみる：" in prerender
    assert "📊 数字・比較：" in prerender
    assert "👀 今後の注目点：" in prerender
    assert "👉 今日の行動：" in prerender
    assert "<script>alert" not in prerender
    assert "<img " not in prerender
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in prerender
    assert "&lt;img src=x onerror=alert(2)&gt;" in prerender


def test_build_pages_tracks_has_infographic_across_runs(tmp_path, monkeypatch):
    """当日号に限り図解を生成し、画像生成失敗時は古い画像を表示しない。"""
    from PIL import Image

    from generators.infographic_maker import CARD_FILENAME

    output_dir = tmp_path / "output"
    docs_dir = tmp_path / "docs"
    (docs_dir / "columns").mkdir(parents=True)
    output_dir.mkdir()
    shutil.copy(REAL_INDEX_HTML, docs_dir / "index.html")
    # 前日の古い ogp_latest.jpg が残っている状態を模擬
    (docs_dir / build_pages.OGP_FILENAME).write_bytes(b"stale-yesterday")

    brief = {
        "theme": "テーマ",
        "morning_comment": "コメント",
        "articles": [
            {
                "title_ja": "記事1",
                "category": "研究・技術",
                "summary_ja": "要約1",
                "source": "OpenAI",
                "url": "https://openai.com/1",
            }
        ],
    }
    (output_dir / "morning_brief_20261201.json").write_text(
        json.dumps(brief, ensure_ascii=False), encoding="utf-8"
    )

    monkeypatch.setattr(build_pages, "output_dir_path", str(output_dir))
    monkeypatch.setattr(build_pages, "__file__", str(tmp_path / "build_pages.py"))

    report = output_dir / "morning_brief_20261201.json"
    card = output_dir / CARD_FILENAME
    Image.new("RGB", (1600, 900), "navy").save(card)
    calls = []

    def fake_create(articles, *, theme, date_str, output_path):
        calls.append((articles[0]["title"], theme, date_str, output_path))
        return output_path if len(calls) == 1 else None

    monkeypatch.setattr("generators.infographic_maker.create_infographic", fake_create)
    latest = docs_dir / "latest.json"

    # 単独ビルドと別の日付の指定では、生成 API を呼ばず古い画像も採用しない。
    build_pages.build_pages()
    build_pages.build_pages(illustrate_report=output_dir / "morning_brief_20261130.json")
    assert calls == []
    assert json.loads(latest.read_text())["has_infographic"] is False
    assert (docs_dir / build_pages.OGP_FILENAME).read_bytes() == b"stale-yesterday"

    build_pages.build_pages(illustrate_report=report)
    build_pages.build_pages()
    assert calls == [("記事1", "テーマ", "2026-12-01", str(card))]
    assert json.loads((docs_dir / "2026-12-01.json").read_text())["has_infographic"] is True
    assert json.loads(latest.read_text())["has_infographic"] is True
    assert (docs_dir / build_pages.OGP_FILENAME).read_bytes() != b"stale-yesterday"

    build_pages.build_pages(illustrate_report=report)
    assert len(calls) == 2
    assert json.loads(latest.read_text())["has_infographic"] is False
    assert json.loads((docs_dir / "2026-12-01.json").read_text())["has_infographic"] is False


def test_web_pages_design_and_unified_nav_contracts():
    """3ページの共通ナビ統一、ピル形/丸タグ禁止、ダークスレート維持、ogp_latest非混入を確認。"""
    for path in (REAL_INDEX_HTML, REAL_ARCHIVE_HTML, REAL_COLUMN_HTML):
        text = path.read_text(encoding="utf-8")
        assert "--bg: #0f172a" in text
        assert "global.html" not in text
        assert "ogp_latest.jpg" not in text
        assert '<a href="index.html"' in text and "最新TOP10</a>" in text
        assert '<a href="column.html"' in text and "週次コラム</a>" in text
        assert '<a href="archive.html"' in text and "過去検索・アーカイブ</a>" in text
        assert '<a href="feed.xml">RSS</a>' in text

        style_block = text.split("<style>")[1].split("</style>")[0]
        assert not re.search(r"border-radius:\s*(2rem|999|50%)", style_block), (
            f"{path.name} にピル形または円形の border-radius が残っている"
        )
        assert "font-style: italic" not in style_block


def test_index_html_node_vm_phase_b_features_and_404_fallback():
    """index.html の JS を Node VM で実行し、新UI・30秒スキャン・保存・図解・XSS・404フォールバックを検証。"""
    script = _extract_inline_script(REAL_INDEX_HTML)
    runner = r"""
const fs = require("fs");
const vm = require("vm");
const script = fs.readFileSync(0, "utf8");
const scenario = JSON.parse(process.env.SCENARIO);

const makeClassList = (initial = []) => {
    const set = new Set(initial);
    return {
        add: (...cls) => cls.forEach(c => set.add(c)),
        remove: (...cls) => cls.forEach(c => set.delete(c)),
        contains: (c) => set.has(c),
        toggle: (c) => { if (set.has(c)) { set.delete(c); return false; } set.add(c); return true; },
        toArray: () => Array.from(set),
    };
};

const makeBtn = (attrs) => {
    const listeners = {};
    return {
        attributes: { ...attrs },
        classList: makeClassList(attrs.initialClasses || []),
        getAttribute: (k) => attrs[k] || null,
        addEventListener: (ev, fn) => { (listeners[ev] = listeners[ev] || []).push(fn); },
        click: () => (listeners.click || []).forEach(fn => fn()),
    };
};

const modeBtns = [
    makeBtn({ "data-mode": "compact" }),
    makeBtn({ "data-mode": "full", initialClasses: ["active"] }),
    makeBtn({ "data-mode": "bookmarks" }),
];
const filterBtns = [makeBtn({ "data-filter": "all", initialClasses: ["active"] })];

const storage = {};
let reloaded = false;
let reloadBtnClick = null;

const elements = {
    "line-share-issue": { hidden: true },
    "update-time": { textContent: "" },
    "fallback-banner": { innerHTML: "" },
    "infographic-panel": { innerHTML: "", style: { display: "none" } },
    "today-theme": { className: "", innerHTML: "" },
    "news-container": {
        innerHTML: "",
        classList: makeClassList(),
        dataset: {},
        listeners: {},
        addEventListener(ev, fn) { (this.listeners[ev] = this.listeners[ev] || []).push(fn); },
        appendChild(node) { this.appended = node; },
    },
    "reload-latest-btn": {
        addEventListener(ev, fn) { if (ev === "click") reloadBtnClick = fn; },
    },
};

const fetchedUrls = [];
const context = {
    URLSearchParams,
    localStorage: {
        getItem: (k) => Object.prototype.hasOwnProperty.call(storage, k) ? storage[k] : null,
        setItem: (k, v) => { storage[k] = String(v); },
    },
    window: {
        location: {
            search: scenario.search || "",
            origin: "https://tadfuji.github.io",
            pathname: "/ai-news-bot/",
            reload: () => { reloaded = true; },
        },
    },
    document: {
        getElementById: (id) => elements[id] || null,
        createElement: (tag) => ({ tag, id: "", className: "", textContent: "" }),
        querySelector: (sel) => sel === 'meta[property="og:image"]' ? {content: scenario.card} : null,
        querySelectorAll: (sel) => {
            if (sel === ".mode-btn") return modeBtns;
            if (sel === ".filter-btn") return filterBtns;
            return [];
        },
    },
    fetch: async (url) => {
        fetchedUrls.push(url);
        const resp = scenario.responses[url];
        if (!resp) return { ok: false, status: 404, json: async () => ({}) };
        return { ok: resp.status === 200, status: resp.status, json: async () => resp.body };
    },
};

(async () => {
    vm.runInNewContext(script, context);
    await new Promise(r => setTimeout(r, 25));

    // モード切替テスト（30秒スキャン → 保存済み → フル解説）
    modeBtns[0].click();
    const compactClasses = elements["news-container"].classList.toArray();
    modeBtns[2].click();
    const bmClasses = elements["news-container"].classList.toArray();
    const emptyMsg = elements["news-container"].appended ? elements["news-container"].appended.textContent : "";

    // ブックマークボタンクリックを模倣
    const fakeCard = { classList: makeClassList() };
    const fakeBmBtn = {
        getAttribute: (k) => k === "data-bm-key" ? "https://openai.com/lead" : "Lead",
        classList: makeClassList(),
        textContent: "",
        closest: (sel) => sel === ".news-card" ? fakeCard : null,
    };
    const clickHandlers = elements["news-container"].listeners.click || [];
    for (const fn of clickHandlers) {
        await fn({ target: { closest: (sel) => sel === ".bookmark-btn" ? fakeBmBtn : null } });
    }
    if (reloadBtnClick) reloadBtnClick();

    process.stdout.write(JSON.stringify({
        fetchedUrls,
        issueShare: elements["line-share-issue"].hidden ? null : elements["line-share-issue"].href,
        fallbackBanner: elements["fallback-banner"].innerHTML,
        reloaded,
        infoDisplay: elements["infographic-panel"].style.display,
        infoHtml: elements["infographic-panel"].innerHTML,
        newsHtml: elements["news-container"].innerHTML,
        compactClasses,
        bmClasses,
        emptyMsg,
        bookmarkStorage: storage["ai_news_bookmarks_v1"] || "",
    }));
})();
"""

    latest_body = {
        "updated": "2026年12月01日",
        "theme": "テーマ",
        "morning_comment": "コメント",
        "has_infographic": True,
        "articles": [
            {
                "title": "Lead記事",
                "category": "研究・技術",
                "summary": "要約L",
                "one_liner": "一言L",
                "action_item": "プロンプト実行",
                "source": "OpenAI",
                "url": "https://openai.com/lead",
                "tier": "lead",
                "deep_context": "深掘り <script>alert(1)</script>",
                "takeaway_type": "try_prompt",
                "jargon_note": "用語 <img src=x onerror=alert(2)>",
            },
            {
                "title": "Quick記事",
                "category": "ビジネス活用",
                "summary": "要約Q",
                "action_item": "コスト半減",
                "source": "TechCrunch",
                "url": "https://techcrunch.com/q",
                "tier": "quick",
                "deep_context": "表示されないべき文字列",
                "takeaway_type": "benchmark_or_cost",
            },
            {
                "title": "Watch記事",
                "category": "リスク・規制",
                "summary": "要約W",
                "action_item": "動向監視",
                "source": "NHK",
                "url": "https://www.nhk.or.jp/w",
                "tier": "standard",
                "takeaway_type": "watch_point",
            },
            {
                "title": "旧記事",
                "category": "日本市場",
                "summary": "旧要約",
                "source": "ITmedia",
                "url": "https://www.itmedia.co.jp/old",
            },
        ],
    }

    card = re.search(r'property="og:image" content="([^"]+)"', REAL_INDEX_HTML.read_text()).group(1)
    version = urllib.parse.parse_qs(urllib.parse.urlsplit(card).query)["v"][0]

    def render(search, body, filename="latest.json"):
        scenario = {"card": card, "search": search, "responses": {filename: {"status": 200, "body": body}}}
        return _run_node(runner, script, {"SCENARIO": json.dumps(scenario)})

    def check_share(result, date):
        base = f"https://tadfuji.github.io/ai-news-bot/?json={date}.json&v={version}"
        links = re.findall(r'href="(https://line\.me/R/share\?text=[^"]+)"', result["newsHtml"])
        copies = re.findall(r'data-copy-url="([^"]+)"', result["newsHtml"])
        assert len(links) == len(copies) == len(latest_body["articles"])
        for rank, href in enumerate([result["issueShare"], *links]):
            assert href.startswith("https://line.me/R/share?text=")
            text = urllib.parse.parse_qs(urllib.parse.urlsplit(href).query)["text"][0]
            expected = f"{base}#rank-{rank}" if rank else base
            assert text.splitlines()[0] == expected
            if rank:
                assert html.unescape(copies[rank - 1]) == expected

    # シナリオ1: 古い版や任意のパラメーターを再共有しない
    res1 = render("?v=aaaaaaaaaaaa&ref=other", latest_body)
    check_share(res1, "2026-12-01")
    assert res1["fetchedUrls"] == ["latest.json"]
    assert res1["infoDisplay"] == ""
    assert 'src="ogp_latest.jpg?day=20261201"' in res1["infoHtml"]
    assert "compact-mode" in res1["compactClasses"]
    assert "bookmarks-only" in res1["bmClasses"]
    assert "保存済みの記事はまだありません" in res1["emptyMsg"]
    assert "https://openai.com/lead" in res1["bookmarkStorage"]

    html1 = res1["newsHtml"]
    assert "intent/tweet" not in html1 and "𝕏 シェア" not in html1
    assert 'href="https://openai.com/lead"' in html1 and "copy-btn" in html1
    assert 'id="rank-1"' in html1 and 'id="rank-4"' in html1
    assert '<span class="news-tier" data-tier="lead">注目・深掘り</span>' in html1
    assert '<span class="news-tier" data-tier="quick">速報</span>' in html1
    assert "表示されないべき文字列" not in html1
    assert "🧪 試してみる：" in html1
    assert "📊 数字・比較：" in html1
    assert "👀 今後の注目点：" in html1
    assert "https://lin.ee/gTGnitS" in html1
    assert "undefined" not in html1
    assert "<script>alert" not in html1
    assert "<img " not in html1
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html1
    assert "&lt;img src=x onerror=alert(2)&gt;" in html1

    # シナリオ2: ?json=2026-12-01.json が 404 → latest.json フォールバック + 通知バナー
    res2 = render("?json=2026-12-01.json", {**latest_body, "updated": "2026年11月9日 07:10"})
    check_share(res2, "2026-11-09")
    assert res2["fetchedUrls"] == ["2026-12-01.json", "latest.json"]
    assert "本日の最新号を準備中です" in res2["fallbackBanner"]
    assert 'id="reload-latest-btn"' in res2["fallbackBanner"]
    assert res2["reloaded"] is True
    assert res2["infoDisplay"] == "none"
    assert 'id="rank-1"' in res2["newsHtml"]

    # 過去号の指定が有効なら、取得できたファイル名を維持
    archived = render("?json=2026-10-05.json&v=old", latest_body, "2026-10-05.json")
    check_share(archived, "2026-10-05")

    # シナリオ3: has_infographic=False（画像生成失敗日）および欠損（旧JSON）では図解パネル非表示
    for no_info_body in (
        {**latest_body, "has_infographic": False},
        {k: v for k, v in latest_body.items() if k != "has_infographic"},
    ):
        res3 = _run_node(
            runner,
            script,
            {"SCENARIO": json.dumps({"search": "", "responses": {"latest.json": {"status": 200, "body": no_info_body}}})},
        )
        assert res3["infoDisplay"] == "none"
        assert res3["infoHtml"] == ""


def test_archive_html_node_vm_search_and_xss():
    """archive.html のリアルタイム検索（theme/headlines/date）・件数表示・クリア・XSSエスケープを検証。"""
    script = _extract_inline_script(REAL_ARCHIVE_HTML)
    runner = r"""
const fs = require("fs");
const vm = require("vm");
const script = fs.readFileSync(0, "utf8");
const archiveData = JSON.parse(process.env.ARCHIVE_DATA);

const searchListeners = {};
const clearListeners = {};
const searchInput = {
    value: "",
    addEventListener: (ev, fn) => { (searchListeners[ev] = searchListeners[ev] || []).push(fn); },
};
const clearBtn = {
    style: { display: "none" },
    addEventListener: (ev, fn) => { (clearListeners[ev] = clearListeners[ev] || []).push(fn); },
};
const hitCount = { textContent: "" };
const container = { innerHTML: "" };

const context = {
    document: {
        getElementById: (id) => ({
            "archive-search": searchInput,
            "archive-search-clear": clearBtn,
            "archive-hit-count": hitCount,
            "archive-container": container,
        }[id] || null),
    },
    fetch: async () => ({ json: async () => archiveData }),
};

(async () => {
    vm.runInNewContext(script, context);
    await new Promise(r => setTimeout(r, 20));
    const initialHit = hitCount.textContent;
    const initialHtml = container.innerHTML;

    searchInput.value = "Claude";
    (searchListeners.input || []).forEach(fn => fn());
    const filteredHit = hitCount.textContent;
    const filteredHtml = container.innerHTML;
    const clearDisplayWhenSearching = clearBtn.style.display;

    (clearListeners.click || []).forEach(fn => fn());
    const clearedHit = hitCount.textContent;
    const clearDisplayAfterClear = clearBtn.style.display;

    process.stdout.write(JSON.stringify({
        initialHit, initialHtml,
        filteredHit, filteredHtml, clearDisplayWhenSearching,
        clearedHit, clearDisplayAfterClear,
    }));
})();
"""
    archive_data = {
        "archives": [
            {
                "date": "2026年12月01日",
                "path": "2026-12-01.json",
                "count": 10,
                "theme": "Claude 4 とエージェント時代",
                "headlines": ["Claude が新モデル発表", "別の見出し"],
            },
            {
                "date": "2026年11月30日",
                "path": "2026-11-30.json",
                "count": 10,
                "theme": "セキュリティ特集 <script>alert(1)</script>",
                "headlines": ["XSSテスト <img src=x onerror=alert(2)>"],
            },
        ]
    }

    res = _run_node(runner, script, {"ARCHIVE_DATA": json.dumps(archive_data, ensure_ascii=False)})
    assert "全 2 日分" in res["initialHit"]
    assert "<script>alert" not in res["initialHtml"]
    assert "<img " not in res["initialHtml"]
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in res["initialHtml"]

    assert "1 件ヒット（全 2 日中）" in res["filteredHit"]
    assert "2026-12-01.json" in res["filteredHtml"]
    assert "2026-11-30.json" not in res["filteredHtml"]
    assert "Claude が新モデル発表" in res["filteredHtml"]
    assert res["clearDisplayWhenSearching"] == ""

    assert "全 2 日分" in res["clearedHit"]
    assert res["clearDisplayAfterClear"] == "none"


def test_column_html_node_vm_safe_markdown_and_xss():
    """column.html の限定 Markdown 変換と生HTML・リンク記法 XSS 無害化を検証。"""
    script = _extract_inline_script(REAL_COLUMN_HTML)
    runner = r"""
const fs = require("fs");
const vm = require("vm");
const script = fs.readFileSync(0, "utf8");
const columnData = JSON.parse(process.env.COLUMN_DATA);

const elements = {
    "column-container": { innerHTML: "" },
    "archive-list": { innerHTML: "" },
};

const context = {
    URLSearchParams,
    window: { location: { search: "" } },
    document: { getElementById: (id) => elements[id] || null },
    fetch: async (url) => {
        if (url === "columns.json") {
            return { json: async () => ({ columns: [{ date: "2026年12月01日", title: "週次", path: "column_20261201.json" }] }) };
        }
        return { json: async () => columnData };
    },
};

(async () => {
    vm.runInNewContext(script, context);
    await new Promise(r => setTimeout(r, 20));
    process.stdout.write(JSON.stringify({
        columnHtml: elements["column-container"].innerHTML,
        listHtml: elements["archive-list"].innerHTML,
    }));
})();
"""
    md_body = "\n".join(
        [
            "# 大見出し",
            "## 中見出し",
            "### 小見出し",
            "---",
            "これは**太字テスト**と生HTML <script>alert(1)</script> です。",
            "",
            "- 箇条書き1 **強調**",
            "* 箇条書き2 <img src=x onerror=alert(2)>",
            "",
            "[危険リンク](javascript:alert(3)) と **<img src=x onerror=alert(4)>**",
        ]
    )
    res = _run_node(
        runner,
        script,
        {"COLUMN_DATA": json.dumps({"date": "2026年12月01日", "title": "今週の総括", "body": md_body}, ensure_ascii=False)},
    )
    html = res["columnHtml"]
    assert "<h1>大見出し</h1>" in html
    assert "<h2>中見出し</h2>" in html
    assert "<h3>小見出し</h3>" in html
    assert "<hr>" in html
    assert "<strong>太字テスト</strong>" in html
    assert "<ul><li>箇条書き1 <strong>強調</strong></li><li>箇条書き2 &lt;img src=x onerror=alert(2)&gt;</li></ul>" in html
    assert "<script>alert" not in html
    assert "<img " not in html
    assert "href=\"javascript:" not in html
    assert "[危険リンク](javascript:alert(3))" in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "<strong>&lt;img src=x onerror=alert(4)&gt;</strong>" in html
