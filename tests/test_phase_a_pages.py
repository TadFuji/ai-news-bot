"""Phase A Web 表示（evidence_level / follow_up_of / primary_url）と XSS・後方互換テスト。"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import build_pages

REPO_ROOT = Path(__file__).resolve().parents[1]
REAL_INDEX_HTML = REPO_ROOT / "docs" / "index.html"


def _extract_inline_script(html_text: str) -> str:
    match = re.search(r"<script>\s*(.*?)\s*</script>", html_text, re.DOTALL)
    assert match, "docs/index.html にインライン <script> が見つからない"
    return match.group(1)


def _run_index_js(payload: dict, search: str = "") -> tuple[str, str]:
    """docs/index.html のインライン JS を Node 上の軽量 DOM モックで実行する。"""
    node = shutil.which("node")
    assert node, "node が見つからないためクライアント JS テストを実行できない"

    script = _extract_inline_script(REAL_INDEX_HTML.read_text(encoding="utf-8"))
    runner = r"""
const fs = require("fs");
const vm = require("vm");

const script = fs.readFileSync(0, "utf8");
const payload = JSON.parse(process.env.TEST_PAYLOAD);
const search = process.env.TEST_SEARCH || "";

const elements = {
    "update-time": { textContent: "" },
    "today-theme": { className: "", innerHTML: "" },
    "news-container": { innerHTML: "" },
};

let fetchedUrl = null;
const context = {
    URLSearchParams,
    window: { location: { search } },
    document: {
        getElementById(id) {
            return elements[id] || null;
        },
        querySelectorAll() {
            return [];
        },
    },
    fetch: async (url) => {
        fetchedUrl = url;
        return { json: async () => payload };
    },
};

(async () => {
    vm.runInNewContext(script, context);
    await new Promise((r) => setTimeout(r, 20));
    process.stdout.write(JSON.stringify({
        fetchedUrl,
        html: elements["news-container"].innerHTML,
        updated: elements["update-time"].textContent,
    }));
})();
"""
    proc = subprocess.run(
        [node, "-e", runner],
        input=script,
        text=True,
        capture_output=True,
        env={"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin", "TEST_PAYLOAD": json.dumps(payload), "TEST_SEARCH": search},
        check=True,
    )
    out = json.loads(proc.stdout)
    return out["fetchedUrl"], out["html"]


def test_build_pages_exports_new_fields_and_sanitizes_primary_url(tmp_path, monkeypatch):
    """morning_brief JSON から新3フィールドを出力し、不正な primary_url は空文字に落とす。"""
    output_dir = tmp_path / "output"
    docs_dir = tmp_path / "docs"
    (docs_dir / "columns").mkdir(parents=True)
    output_dir.mkdir()
    shutil.copy(REAL_INDEX_HTML, docs_dir / "index.html")

    brief = {
        "theme": "テストテーマ",
        "morning_comment": "テストコメント",
        "articles": [
            {
                "title_ja": "公式記事",
                "category": "研究・技術",
                "summary_ja": "要約A",
                "one_liner": "一言A",
                "why_important": "理由A",
                "action_item": "行動A",
                "source": "OpenAI Blog",
                "url": "https://openai.com/news/a",
                "evidence_level": "公式発表",
                "follow_up_of": "2026-11-30 発表の続報：提供地域が拡大",
                "primary_url": "https://openai.com/index/primary",
            },
            {
                "title_ja": "危険URL記事",
                "category": "報道" if False else "ビジネス活用",
                "summary_ja": "要約B",
                "source": "TechCrunch",
                "url": "https://techcrunch.com/b",
                "evidence_level": "報道",
                "follow_up_of": "",
                "primary_url": "javascript:alert(1)",
            },
            {
                "title_ja": "旧形式互換記事",
                "category": "日本市場",
                "summary_ja": "要約C",
                "source": "ITmedia",
                "url": "https://www.itmedia.co.jp/c",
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
    latest = json.loads((docs_dir / "latest.json").read_text(encoding="utf-8"))
    assert exported == latest

    a0, a1, a2 = exported["articles"]
    assert a0["evidence_level"] == "公式発表"
    assert a0["follow_up_of"] == "2026-11-30 発表の続報：提供地域が拡大"
    assert a0["primary_url"] == "https://openai.com/index/primary"

    # 不正スキームは JSON 内で "#" 等にせず "" に落とす
    assert a1["primary_url"] == ""
    assert "javascript:" not in json.dumps(exported, ensure_ascii=False)

    # 旧形式（キー欠損）でも空文字フォールバックで壊れない
    assert a2["evidence_level"] == ""
    assert a2["follow_up_of"] == ""
    assert a2["primary_url"] == ""

    rendered = (docs_dir / "index.html").read_text(encoding="utf-8")
    assert 'data-evidence="公式発表"' in rendered
    assert "🔁 続報：2026-11-30 発表の続報：提供地域が拡大" in rendered
    assert 'href="https://openai.com/index/primary"' in rendered
    assert 'class="news-primary-link"' in rendered
    assert "📄 公式・関連リンク" in rendered


def test_prerender_escapes_xss_and_blocks_bad_primary_url(tmp_path):
    """プリレンダ HTML で XSS ペイロードがすべてエスケープ/遮断される。"""
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    shutil.copy(REAL_INDEX_HTML, docs_dir / "index.html")

    payload = {
        "theme": "T",
        "morning_comment": "C",
        "articles": [
            {
                "title": "XSSテスト1",
                "category": "研究・技術",
                "summary": "S",
                "source": "Src",
                "url": "https://example.com/article",
                "evidence_level": '<script>alert(1)</script>" onmouseover="alert(2)',
                "follow_up_of": "<img src=x onerror=alert(3)>",
                "primary_url": "javascript:alert(4)",
            },
            {
                "title": "XSSテスト2",
                "category": "ビジネス活用",
                "summary": "S2",
                "source": "Src2",
                "url": "javascript:alert(5)",
                "evidence_level": "実測・論文",
                "follow_up_of": "",
                "primary_url": 'https://example.com/paper?a=1&b=2" onclick="alert(6)',
            },
        ],
    }
    (docs_dir / "latest.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    build_pages.inject_ogp_and_prerender(docs_dir)
    page = (docs_dir / "index.html").read_text(encoding="utf-8")
    prerender_block = page.split("<!-- PRERENDER_START -->")[1].split("<!-- PRERENDER_END -->")[0]

    assert "<script>alert" not in prerender_block
    assert "<img " not in prerender_block
    assert "javascript:alert" not in prerender_block
    assert '" onclick="' not in prerender_block
    assert '" onmouseover="' not in prerender_block
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in prerender_block
    assert "&lt;img src=x onerror=alert(3)&gt;" in prerender_block
    # 1件目は primary_url が javascript: なので一次情報リンク自体を出さない
    assert prerender_block.count('class="news-primary-link"') == 1
    assert "&quot; onclick=&quot;" in prerender_block
    # OGP の固定カード画像は維持される
    assert f'og:image" content="{build_pages.WEB_BASE}{build_pages.OGP_CARD_FILENAME}"' in page
    assert f'twitter:image" content="{build_pages.WEB_BASE}{build_pages.OGP_CARD_FILENAME}"' in page


def test_prerender_renders_all_evidence_levels_and_omits_empty(tmp_path):
    """4種の evidence_level を正しく描画し、空値・欠損時は空要素を出さない。"""
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir()
    shutil.copy(REAL_INDEX_HTML, docs_dir / "index.html")

    levels = ["公式発表", "実測・論文", "報道", "未検証の主張"]
    articles = [
        {
            "title": f"記事{i}",
            "category": "研究・技術",
            "summary": "要約",
            "source": "Src",
            "url": f"https://example.com/{i}",
            "evidence_level": lv,
        }
        for i, lv in enumerate(levels, 1)
    ]
    articles.append(
        {
            "title": "旧記事",
            "category": "日本市場",
            "summary": "旧要約",
            "source": "Old",
            "url": "https://example.com/old",
            "evidence_level": "   ",
            "follow_up_of": None,
            "primary_url": "#",
        }
    )
    (docs_dir / "latest.json").write_text(
        json.dumps({"theme": "T", "morning_comment": "C", "articles": articles}, ensure_ascii=False),
        encoding="utf-8",
    )

    build_pages.inject_ogp_and_prerender(docs_dir)
    page = (docs_dir / "index.html").read_text(encoding="utf-8")
    prerender_block = page.split("<!-- PRERENDER_START -->")[1].split("<!-- PRERENDER_END -->")[0]

    for lv in levels:
        assert f'<span class="news-evidence" data-evidence="{lv}">{lv}</span>' in prerender_block

    assert prerender_block.count('class="news-evidence"') == 4
    assert 'class="news-followup"' not in prerender_block
    assert 'class="news-primary-link"' not in prerender_block
    assert "None" not in prerender_block


def test_index_html_css_and_whitelist_contracts():
    """docs/index.html の CSS ルール、?json= ホワイトリスト、OGP 固定カードを維持している。"""
    html_text = REAL_INDEX_HTML.read_text(encoding="utf-8")

    # ?json= ホワイトリスト維持
    assert r"/^(\d{4}-\d{2}-\d{2}|latest)\.json$/" in html_text
    # OGP 固定カード維持
    assert f"{build_pages.WEB_BASE}{build_pages.OGP_CARD_FILENAME}" in html_text

    # CSS セレクタ存在確認
    for selector in [
        ".news-evidence",
        '.news-evidence[data-evidence="公式発表"]',
        '.news-evidence[data-evidence="実測・論文"]',
        '.news-evidence[data-evidence="報道"]',
        '.news-evidence[data-evidence="未検証の主張"]',
        ".news-followup",
        ".news-primary-link",
    ]:
        assert selector in html_text, f"{selector} が docs/index.html の CSS に無い"


def test_index_html_client_js_renders_new_fields_xss_and_legacy_compat():
    """docs/index.html の JS (loadNews) が新フィールド描画・XSS防御・旧JSON互換・?json=制限を満たす。"""
    payload = {
        "updated": "2026年12月01日",
        "theme": "T",
        "morning_comment": "C",
        "articles": [
            {
                "title": "新形式記事",
                "category": "研究・技術",
                "summary": "要約1",
                "one_liner": "一言1",
                "why_important": "理由1",
                "action_item": "行動1",
                "source": "ArXiv",
                "url": "https://arxiv.org/abs/1",
                "evidence_level": "実測・論文",
                "follow_up_of": "11/28版から精度+5%",
                "primary_url": "https://arxiv.org/pdf/1",
            },
            {
                "title": "旧形式記事",
                "category": "日本市場",
                "summary": "要約2",
                "source": "ITmedia",
                "url": "https://www.itmedia.co.jp/2",
            },
            {
                "title": "XSS攻撃記事",
                "category": "リスク・規制",
                "summary": "要約3",
                "source": "Evil",
                "url": "https://example.com/3",
                "evidence_level": '<script>alert(1)</script>" onmouseover="x()',
                "follow_up_of": "<img src=x onerror=alert(2)>",
                "primary_url": "javascript:alert(3)",
            },
            {
                "title": "属性脱出URL記事",
                "category": "ビジネス活用",
                "summary": "要約4",
                "source": "Site",
                "url": "https://example.com/4",
                "evidence_level": "未検証の主張",
                "follow_up_of": "",
                "primary_url": 'https://example.com/p?x=1" onclick="alert(4)',
            },
        ],
    }

    fetched, html_out = _run_index_js(payload, search="?json=https://evil.com/fake.json")
    # 許可されない ?json= は latest.json にフォールバックする
    assert fetched == "latest.json"

    # 新形式記事の描画
    assert '<span class="news-evidence" data-evidence="実測・論文">実測・論文</span>' in html_out
    assert '<div class="news-followup">🔁 続報：11/28版から精度+5%</div>' in html_out
    assert '<span class="news-primary-link"><a href="https://arxiv.org/pdf/1" target="_blank" rel="noopener">📄 公式・関連リンク</a></span>' in html_out

    # 旧形式記事（欠損フィールドで undefined や空バッジを出さない）
    assert "undefined" not in html_out
    assert html_out.count('class="news-evidence"') == 3
    assert html_out.count('class="news-followup"') == 2
    # primary_url が有効な https:// の 2 件だけリンクを出す（javascript: は非表示）
    assert html_out.count('class="news-primary-link"') == 2

    # XSS 防御
    assert "<script>alert" not in html_out
    assert "<img " not in html_out
    assert "javascript:alert" not in html_out
    assert '" onmouseover="' not in html_out
    assert '" onclick="' not in html_out
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_out
    assert "&lt;img src=x onerror=alert(2)&gt;" in html_out
    assert "&quot; onclick=&quot;" in html_out

    # 正当な日付 ?json=YYYY-MM-DD.json は許可される
    fetched_date, _ = _run_index_js(payload, search="?json=2026-11-30.json")
    assert fetched_date == "2026-11-30.json"
