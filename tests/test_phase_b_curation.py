"""Phase B Worker 1 tests: Audience diversification, actionable takeaways, jargon notes, and editorial tiers."""

import datetime
import inspect
import json
import os
from types import SimpleNamespace
from unittest.mock import patch

import ai_client
import curate_morning_brief as cm
from config import JST


def _fake_usage():
    return SimpleNamespace(
        prompt_token_count=200,
        cached_content_token_count=0,
        candidates_token_count=100,
        thoughts_token_count=0,
        tool_use_prompt_token_count=0,
        total_token_count=300,
    )


class _FakeModels:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class _FakeClient:
    def __init__(self, outcomes):
        self.models = _FakeModels(outcomes)


def _sample_candidates(count=10):
    sources = ["OpenAI Blog", "Anthropic News", "Google AI Blog", "Hugging Face Blog", "Synced Review"]
    return [
        {
            "title": f"AI Update {i}",
            "title_ja": f"AIアップデート{i}",
            "summary": f"Summary {i}",
            "summary_ja": f"要約{i}",
            "one_liner": f"一言{i}",
            "why_important": f"重要{i}",
            "action_item": f"行動{i}",
            "category": "研究・技術",
            "importance_score": 10 - (i % 5),
            "source": sources[i % len(sources)],
            "url": f"https://example.com/news/{i}",
        }
        for i in range(count)
    ]


# ============================================================
# 定数・プロンプト・スキーマ契約
# ============================================================


def test_editorial_and_takeaway_constants():
    assert cm.EDITORIAL_TIERS == ("lead", "standard", "quick")
    assert cm.TAKEAWAY_TYPES == ("try_prompt", "benchmark_or_cost", "watch_point")


def test_prompts_refresh_audience_and_keep_40s_integrity():
    s1_src = inspect.getsource(ai_client.process_with_gemini)
    s2_src = inspect.getsource(cm.curate_with_gemini)

    for src in (s1_src, s2_src):
        for line in src.splitlines():
            if "40代" in line and "絶対に記載しないでください" not in line:
                raise AssertionError(f"禁止文脈外に40代が残存: {line}")

    # Stage 1 が旧「中間管理職・Excel/PPT・子供の教育/高齢親」固定を外していること
    assert "Excel/PPT" not in s1_src
    assert "子供の教育" not in s1_src
    assert "高齢親" not in s1_src
    assert "幅広い読者" in s1_src

    # Stage 2 が階層編集・配分・今日試せる一手・用語メモを指示していること
    for token in ("lead", "standard", "quick", "deep_context", "try_prompt", "benchmark_or_cost", "watch_point", "jargon_note"):
        assert token in s2_src


def test_stage1_and_stage2_schemas_preserve_9_required_keys():
    candidates = _sample_candidates(2)
    s1_payload = json.dumps([
        {
            "index": 1,
            "title_ja": "タイトル1",
            "summary_ja": "要約1",
            "one_liner": "一言1",
            "why_important": "影響1",
            "action_item": "試す1",
            "category": "研究・技術",
            "importance_score": 9,
            "reason": "理由1",
        }
    ])
    fake_s1 = _FakeClient([SimpleNamespace(text=s1_payload, usage_metadata=_fake_usage())])
    with patch.dict(os.environ, {"GOOGLE_API_KEY": "dummy-key"}), \
         patch.object(ai_client.genai, "Client", return_value=fake_s1):
        res_s1 = ai_client.process_with_gemini(candidates)

    assert len(res_s1) == 1
    s1_schema = fake_s1.models.calls[0]["config"].response_schema.items
    assert list(s1_schema.required) == [
        "index", "title_ja", "summary_ja", "one_liner",
        "why_important", "action_item", "category",
        "importance_score", "reason",
    ]

    s2_payload = json.dumps({
        "theme": "今日のテーマ",
        "morning_comment": "今朝の一言",
        "articles": [
            {
                "title_ja": "タイトル1",
                "summary_ja": "要約1",
                "one_liner": "一言1",
                "why_important": "影響1",
                "action_item": "試す1",
                "category": "研究・技術",
                "importance_score": 9,
                "source": "OpenAI Blog",
                "url": "https://example.com/news/0",
            }
        ],
    })
    fake_s2 = _FakeClient([SimpleNamespace(text=s2_payload, usage_metadata=_fake_usage())])
    with patch.dict(os.environ, {"GOOGLE_API_KEY": "dummy-key"}), \
         patch.object(cm.genai, "Client", return_value=fake_s2):
        res_s2 = cm.curate_with_gemini(candidates)

    s2_item_schema = fake_s2.models.calls[0]["config"].response_schema.properties["articles"].items
    assert list(s2_item_schema.required) == [
        "title_ja", "summary_ja", "one_liner", "why_important",
        "action_item", "category", "importance_score", "source", "url",
    ]
    for opt_key in ("tier", "deep_context", "takeaway_type", "jargon_note"):
        assert opt_key in s2_item_schema.properties

    # 任意4キー欠損の旧形式JSONでも "" に正規化されて動くこと
    assert res_s2 is not None
    art0 = res_s2["articles"][0]
    assert art0["tier"] == ""
    assert art0["deep_context"] == ""
    assert art0["takeaway_type"] == ""
    assert art0["jargon_note"] == ""


# ============================================================
# sanitize_curated_articles — 案4・案5 フィールド正規化
# ============================================================


def test_sanitize_curated_articles_normalizes_phase_b_fields():
    candidates = [
        {"url": "https://e.com/1", "primary_urls": ["https://arxiv.org/abs/2612.00001"]},
        {"url": "https://e.com/2"},
        {"url": "https://e.com/3"},
        {"url": "https://e.com/4"},
    ]
    articles = [
        {
            "url": "https://e.com/1",
            "tier": "  lead  ",
            "deep_context": "  背景・制約の説明2文。  ",
            "takeaway_type": " try_prompt ",
            "jargon_note": "  MoE: 複数の専門モデルを切り替えて計算を減らす仕組み  ",
            "evidence_level": "実測・論文",
            "primary_url": "https://arxiv.org/abs/2612.00001",
            "_relevance": 4,
        },
        {
            "url": "https://e.com/2",
            "tier": "standard",
            "deep_context": "standard には出さない",
            "takeaway_type": "benchmark_or_cost",
            "jargon_note": "  ",
        },
        {
            "url": "https://e.com/3",
            "tier": "quick",
            "deep_context": "quick にも出さない",
            "takeaway_type": "watch_point",
            "jargon_note": 12345,  # 非文字列
        },
        {
            "url": "https://e.com/4",
            "tier": "headline",  # 不正値
            "deep_context": "不正 tier なので除去",
            "takeaway_type": "unknown_type",  # 不正値
            "jargon_note": None,
        },
    ]

    cleaned = cm.sanitize_curated_articles(articles, candidates, past_articles=None)

    assert cleaned[0]["tier"] == "lead"
    assert cleaned[0]["deep_context"] == "背景・制約の説明2文。"
    assert cleaned[0]["takeaway_type"] == "try_prompt"
    assert cleaned[0]["jargon_note"] == "MoE: 複数の専門モデルを切り替えて計算を減らす仕組み"
    assert cleaned[0]["evidence_level"] == "実測・論文"
    assert cleaned[0]["primary_url"] == "https://arxiv.org/abs/2612.00001"
    assert "_relevance" not in cleaned[0]

    assert cleaned[1]["tier"] == "standard"
    assert cleaned[1]["deep_context"] == ""
    assert cleaned[1]["takeaway_type"] == "benchmark_or_cost"
    assert cleaned[1]["jargon_note"] == ""

    assert cleaned[2]["tier"] == "quick"
    assert cleaned[2]["deep_context"] == ""
    assert cleaned[2]["takeaway_type"] == "watch_point"
    assert cleaned[2]["jargon_note"] == ""

    assert cleaned[3]["tier"] == ""
    assert cleaned[3]["deep_context"] == ""
    assert cleaned[3]["takeaway_type"] == ""
    assert cleaned[3]["jargon_note"] == ""


def test_curate_with_gemini_fallback_clears_phase_b_fields():
    candidates = _sample_candidates(3)
    # 候補側に仮に古い値が混入していてもフォールバック時は未評価 "" になること
    candidates[0]["tier"] = "lead"
    candidates[0]["deep_context"] = "stale context"
    candidates[0]["takeaway_type"] = "try_prompt"
    candidates[0]["jargon_note"] = "stale note"

    fake_client = _FakeClient([RuntimeError("400 INVALID_ARGUMENT: API key not valid")])
    with patch.dict(os.environ, {"GOOGLE_API_KEY": "bad-key"}), \
         patch.object(cm.genai, "Client", return_value=fake_client):
        res = cm.curate_with_gemini(candidates)

    assert res is not None and res.get("_fallback") is True
    for art in res["articles"]:
        assert art["tier"] == ""
        assert art["deep_context"] == ""
        assert art["takeaway_type"] == ""
        assert art["jargon_note"] == ""


def test_save_morning_brief_persists_phase_b_fields(tmp_path):
    brief = {
        "theme": "推論効率の革新",
        "morning_comment": "コスト低下で実験が加速",
        "articles": [
            {
                "title_ja": "新モデル発表",
                "summary_ja": "要約本文",
                "one_liner": "推論コスト半減",
                "why_important": "API負担が下がる",
                "action_item": "プロンプト「要約して」で精度比較",
                "category": "研究・技術",
                "importance_score": 10,
                "source": "OpenAI Blog",
                "url": "https://example.com/lead",
                "tier": "lead",
                "deep_context": "背景と構造の深掘り解説。",
                "takeaway_type": "try_prompt",
                "jargon_note": "量子化: モデルの計算精度を下げて軽くする手法",
                "evidence_level": "公式発表",
            }
        ],
    }
    fixed_now = datetime.datetime(2026, 12, 1, 7, 10, tzinfo=JST)
    with patch.object(cm, "NEWS_BOT_OUTPUT_DIR", str(tmp_path)), \
         patch("curate_morning_brief.datetime") as mock_dt:
        mock_dt.datetime.now.return_value = fixed_now
        json_path = cm.save_morning_brief(brief)

    saved = json.loads(open(json_path, encoding="utf-8").read())
    a = saved["articles"][0]
    assert a["tier"] == "lead"
    assert a["deep_context"] == "背景と構造の深掘り解説。"
    assert a["takeaway_type"] == "try_prompt"
    assert a["jargon_note"] == "量子化: モデルの計算精度を下げて軽くする手法"

    md_text = (tmp_path / "morning_brief_20261201.md").read_text(encoding="utf-8")
    assert "**階層**: lead" in md_text
    assert "背景と構造の深掘り解説。" in md_text
    assert "量子化: モデルの計算精度を下げて軽くする手法" in md_text
