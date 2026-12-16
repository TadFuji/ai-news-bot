import json

from line_notifier import _build_news_carousel, format_news_for_line


def test_guides_point_to_actual_rank_and_show_editorial_fields():
    articles = [{"title": f"News {i}"} for i in range(1, 9)]
    articles[7].update(guide={"audience": "担当者", "point": "確認する"}, decision={"label": "様子見", "reason": "詳細待ち"}, unknown="価格", mini_lesson={"label": "練習"}, perspective={"angle": "長期の視点"})
    for output in (format_news_for_line(articles), json.dumps(_build_news_carousel(articles).to_dict(), ensure_ascii=False)):
        assert "8位｜担当者" in output
        assert "今朝の3大ニュース" not in output
        assert "8位 判断" in output
        assert "8位 未確認" in output
        assert "イチオシ実践（8位）" in output
        assert "長期の視点" in output


def test_invalid_guide_preserves_fallback():
    articles = [{"title": "A", "guide": {"audience": "誰か"}}]
    assert "今朝の注目ニュース" in json.dumps(_build_news_carousel(articles).to_dict(), ensure_ascii=False)
    assert "【1】A" in format_news_for_line(articles)
