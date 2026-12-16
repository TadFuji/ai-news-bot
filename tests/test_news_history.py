from news_history import check_history, related, history_line

OLD = {"title": "OpenAI、新フラッグシップ「GPT-6.3 Astra」を発表", "date": "2026-12-12",
       "summary": "タスク単価をFableの10分の1に抑えた。API速度は25%向上し、動画と音声の直接認識にも対応する。"}
NEW = {"title_ja": "GPT-6.3 Astraの詳細判明、単価10分の1、速度も25％向上",
       "summary_ja": "タスク当たりのコストは競合の10分の1でAPI速度も25％向上した。",
       "follow_up_of": f"2026-12-12「{OLD['title']}」からの進展: 単価10分の1、25%向上が判明。"}


def test_repeated_metrics_and_distinct_developments():
    assert check_history(NEW, [OLD]) is None
    a = dict(NEW, title_ja="GPT-6.3 Astraの24時間モードが登場",
             follow_up_of=f"2026-12-12「{OLD['title']}」からの進展: 最大24時間推論。")
    assert check_history(a, [OLD])["previous_summary"] == OLD["summary"]
    assert check_history(dict(NEW, title_ja="GPT-6.4 Astraで単価10分の1、速度も25%向上"), [OLD])
    assert check_history(dict(NEW, title_ja=NEW["title_ja"]+"、日本語対応"), [OLD])
    assert check_history(dict(NEW, title_ja="GPT-6.3 Astraの新機能"), [OLD])["follow_up_of"] == ""


def test_reprint_and_prompt_size():
    assert check_history(OLD, [OLD]) is None
    assert not related({"title": "OpenAI、企業向けの新規契約を締結"}, OLD)
    assert OLD["summary"] in history_line(OLD, [NEW])
    assert OLD["summary"] not in history_line(OLD, [{"title": "OpenAIの組織変更"}])
