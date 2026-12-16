def test_curate_to_pages_and_channel_previews(tmp_path, monkeypatch):
    from pathlib import Path
    from types import SimpleNamespace
    import json
    import shutil

    import build_pages
    import curate_morning_brief as cm
    import line_notifier

    quote = "Gemini for Mac is available now in Japan for free."
    candidate = dict(title_ja="GeminiのPC操作", summary_ja="Geminiが日本で提供開始。",
                     source="Example", url="https://example.com/story", _source_text=quote + " Private input.")
    row = dict(candidate, service="Gemini", access_quote=quote, importance_score=9,
               rank_reason="試す前に、手元の端末で使えるかを判断できます。")
    response = SimpleNamespace(text=json.dumps(dict(articles=[row], theme="端末の違い")), usage_metadata=None)
    client = SimpleNamespace(models=SimpleNamespace(generate_content=lambda **kw: response))
    monkeypatch.setenv("GOOGLE_API_KEY", "dummy")
    monkeypatch.setattr(cm.genai, "Client", lambda **kw: client)
    monkeypatch.setattr(cm.meter, "record", lambda *a, **kw: None)
    issue = cm.curate_with_gemini([candidate])
    assert not issue.get("_fallback")
    article, = issue["articles"]
    carousel = line_notifier.create_news_carousel([article])
    assert article["editor_reason"] in json.dumps(carousel.to_dict(), ensure_ascii=False)
    assert carousel.contents.contents[0].footer.contents[0].action.label == "Webで全1件を読む"

    output, docs = tmp_path / "output", tmp_path / "docs"
    output.mkdir()
    (docs / "columns").mkdir(parents=True)
    shutil.copy(Path(build_pages.__file__).parent / "docs/index.html", docs / "index.html")
    monkeypatch.setattr(build_pages, "output_dir_path", str(output))
    monkeypatch.setattr(build_pages, "__file__", str(tmp_path / "build_pages.py"))
    (output / "morning_brief_20261216.json").write_text(json.dumps(issue))
    build_pages.build_pages()
    public = (docs / "latest.json").read_text()
    for raw in [json.dumps(issue), public]:
        assert all(k not in raw for k in ("_source_text", "access_quote", "Private input", "rank_reason"))
    exported, = json.loads(public)["articles"]
    assert exported["editor_reason"] == row["rank_reason"]
    assert exported["access"]["日本"] == "対象地域に含む"
    assert exported["access"]["言語"] == "未確認"
    assert exported["mini_lesson"]["prompt"]


def test_static_summary_replaces_previous_correction_and_escapes_html(tmp_path):
    import json
    import build_pages
    index = tmp_path / "index.html"
    index.write_text('<section id="today-theme" class="today-theme">前号の訂正</section>')
    latest = tmp_path / "latest.json"
    latest.write_text(json.dumps(dict(theme="次号", morning_comment="<img>", articles=[dict(title="記事")])))
    build_pages.inject_ogp_and_prerender(tmp_path)
    first = index.read_text()
    assert "前号の訂正" not in first and "次号" in first and "&lt;img&gt;" in first
    build_pages.inject_ogp_and_prerender(tmp_path)
    assert index.read_text() == first
    latest.write_text(json.dumps(dict(articles=[dict(title="次の記事")])))
    build_pages.inject_ogp_and_prerender(tmp_path)
    assert index.read_text() == '<section id="today-theme"></section>'
