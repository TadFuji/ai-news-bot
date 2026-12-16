import os
from datetime import timedelta, timezone

# JST タイムゾーン（プロジェクト全体で共有）
JST = timezone(timedelta(hours=9))

# Gemini モデル名（全ファイルで共有 — モデル切替時はここを変更）
GEMINI_MODEL = "gemini-4-hydrogen"
GEMINI_THINKING_LEVEL = os.environ.get("GEMINI_THINKING_LEVEL", "LOW").strip()
GEMINI_SERVICE_TIER = os.environ.get("GEMINI_SERVICE_TIER", "flex").strip().lower()
GEMINI_FLEX_TIMEOUT_MS = int(os.environ.get("GEMINI_FLEX_TIMEOUT_MS", "180000"))

# 1次分析・2次キュレーションに渡す上位記事数（ソース増加に対応・config 集約）
STAGE1_MAX_ARTICLES = 55
STAGE1_OUTPUT_MAX_ARTICLES = 35
TIER_MIN_QUOTAS = {1: 12, 2: 18, 3: 15}
MAX_PER_SOURCE_IN_POOL = 5

# ===========================
# 設定
# ===========================

# 日々の業務・行政の事例と、第三者の評価を拾うためのフィード。
# 一般記事も配信するため、収集時は明示的なAI関連語がある記事を対象にする。
READER_CONTEXT_FEEDS = [
    {"name": "ITmedia エンタープライズ", "url": "https://rss.itmedia.co.jp/rss/2.0/enterprise.xml", "region": "日本", "tier": 2},
    {"name": "MONOist", "url": "https://rss.itmedia.co.jp/rss/2.0/monoist.xml", "region": "日本", "tier": 2},
    {"name": "デジタル庁", "url": "https://www.digital.go.jp/rss/news.xml", "region": "日本", "tier": 1},
    {"name": "東京都 報道発表", "url": "https://www.metro.tokyo.lg.jp/index.html/-/asset_publisher/knkg/rss", "region": "日本", "tier": 1},
    {"name": "METR", "url": "https://metr.org/feed.xml", "region": "米国", "tier": 1},
]
READER_CONTEXT_TIERS = {feed["name"]: feed["tier"] for feed in READER_CONTEXT_FEEDS}
READER_CONTEXT_SOURCES = frozenset(READER_CONTEXT_TIERS)

# RSSフィードのリスト（AI関連のテックメディア）
RSS_FEEDS = [
    # --- 米国 主要メディア ---
    {
        "name": "TechCrunch AI",
        "url": "https://techcrunch.com/category/artificial-intelligence/feed/",
        "region": "米国"
    },
    {
        "name": "The Verge AI",
        "url": "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
        "region": "米国"
    },
    {
        "name": "Wired AI",
        "url": "https://www.wired.com/feed/tag/ai/latest/rss",
        "region": "米国"
    },
    {
        "name": "MIT Technology Review",
        "url": "https://www.technologyreview.com/feed/",
        "region": "米国"
    },
    {
        "name": "Ars Technica AI",
        "url": "https://feeds.arstechnica.com/arstechnica/technology-lab",
        "region": "米国"
    },
    {
        "name": "ZDNet AI",
        "url": "https://www.zdnet.com/topic/artificial-intelligence/rss.xml",
        "region": "米国"
    },
    {
        "name": "The Information",
        "url": "https://www.theinformation.com/feed",
        "region": "米国"
    },
    # --- AI企業公式ブログ ---
    {
        "name": "OpenAI Blog",
        "url": "https://openai.com/blog/rss.xml",
        "region": "米国"
    },
    # 公式 RSS 不在のためコミュニティ保守ミラーを使用
    {
        "name": "Anthropic News",
        "url": "https://raw.githubusercontent.com/Olshansk/rss-feeds/main/feeds/feed_anthropic_news.xml",
        "region": "米国"
    },
    {
        "name": "Google AI Blog",
        "url": "https://blog.google/technology/ai/rss/",
        "region": "米国"
    },
    {
        "name": "DeepMind Blog",
        "url": "https://deepmind.google/blog/rss.xml",
        "region": "英国"
    },
    # 旧 AI ブログが 410 終了、移転先トピックフィードは更新停止のため公式メインブログへ切替
    {
        "name": "Microsoft Blog",
        "url": "https://blogs.microsoft.com/feed/",
        "region": "米国"
    },
    {
        "name": "NVIDIA Blog",
        "url": "https://feeds.feedburner.com/nvidiablog",
        "region": "米国"
    },
    # ai.meta.com に公式 RSS が無いため Meta 公式技術ブログへ切替
    {
        "name": "Meta Engineering",
        "url": "https://engineering.fb.com/feed/",
        "region": "米国"
    },
    {
        "name": "Hugging Face Blog",
        "url": "https://huggingface.co/blog/feed.xml",
        "region": "米国"
    },
    {
        "name": "AWS Machine Learning",
        "url": "https://aws.amazon.com/blogs/machine-learning/feed/",
        "region": "米国"
    },
    {
        "name": "Stability AI Blog",
        "url": "https://stability.ai/news-updates?format=rss",
        "region": "米国"
    },
    # --- 専門メディア・研究 ---
    {
        "name": "ArXiv AI",
        "url": "https://rss.arxiv.org/rss/cs.AI",
        "region": "米国"
    },
    {
        "name": "ArXiv ML",
        "url": "https://rss.arxiv.org/rss/cs.LG",
        "region": "米国"
    },
    {
        "name": "Hacker News AI",
        "url": "https://hnrss.org/newest?q=AI+OR+LLM+OR+GPT&points=50",
        "region": "米国"
    },
    {
        "name": "Product Hunt AI",
        "url": "https://www.producthunt.com/feed?category=artificial-intelligence",
        "region": "米国"
    },
    {
        "name": "Decrypt AI",
        "url": "https://decrypt.co/feed?category=ai",
        "region": "米国"
    },
    {
        "name": "KDnuggets",
        "url": "https://www.kdnuggets.com/feed",
        "region": "米国"
    },
    {
        "name": "MarkTechPost",
        "url": "https://www.marktechpost.com/feed/",
        "region": "米国"
    },
    # --- 日本 ---
    {
        "name": "NHK 科学・技術",
        "url": "https://www.nhk.or.jp/rss/news/cat6.xml",
        "region": "日本"
    },
    {
        "name": "ITmedia AI+",
        "url": "https://rss.itmedia.co.jp/rss/2.0/aiplus.xml",
        "region": "日本"
    },
    {
        "name": "Zenn LLM",
        "url": "https://zenn.dev/topics/llm/feed",
        "region": "日本"
    },
    {
        "name": "Gizmodo Japan",
        "url": "https://www.gizmodo.jp/index.xml",
        "region": "日本"
    },
    {
        "name": "PC Watch",
        "url": "https://pc.watch.impress.co.jp/data/rss/1.0/pcw/feed.rdf",
        "region": "日本"
    },
    # --- ヨーロッパ・その他 ---
    {
        "name": "BBC Technology",
        "url": "https://feeds.bbci.co.uk/news/technology/rss.xml",
        "region": "英国"
    },
    # ============================================================
    # 2026-06 追加: 厳選30ソース（稼働確認済み）
    # ============================================================
    # --- 米国 AIニュースレター・高信号ソース（対話型AI動向） ---
    {"name": "The Rundown AI", "url": "https://rss.beehiiv.com/feeds/2R3C6Bt5wj.xml", "region": "米国"},
    {"name": "TLDR AI", "url": "https://tldr.tech/api/rss/ai", "region": "米国"},
    {"name": "The Neuron", "url": "https://rss.beehiiv.com/feeds/N4eCstxvgX.xml", "region": "米国"},
    # Substack が GitHub Actions IP を 403 拒否するため著者の公式 WordPress サイトへ切替
    {"name": "Import AI", "url": "https://jack-clark.net/feed/", "region": "米国"},
    {"name": "One Useful Thing", "url": "https://www.oneusefulthing.org/feed", "region": "米国"},
    {"name": "Latent Space", "url": "https://www.latent.space/feed", "region": "米国"},
    {"name": "Simon Willison's Weblog", "url": "https://simonwillison.net/atom/everything/", "region": "米国"},
    {"name": "The Decoder", "url": "https://the-decoder.com/feed/", "region": "米国"},
    {"name": "Platformer", "url": "https://www.platformer.news/rss", "region": "米国"},
    {"name": "Semafor Technology", "url": "https://semafor.com/rss.xml", "region": "米国"},
    {"name": "Interconnects AI", "url": "https://www.interconnects.ai/feed", "region": "米国"},
    # --- AIラボ公式（既存に無いもの） ---
    {"name": "Mistral AI News", "url": "https://mistral.ai/rss.xml", "region": "欧州"},
    {"name": "Together AI Blog", "url": "https://www.together.ai/blog/rss.xml", "region": "米国"},
    # --- 中国 AIメディア・ラボ公式 ---
    {"name": "KrASIA (36Kr English)", "url": "https://console.kr-asia.com/feed", "region": "中国"},
    {"name": "TechNode", "url": "https://technode.com/feed/", "region": "中国"},
    {"name": "Pandaily", "url": "https://pandaily.com/feed/", "region": "中国"},
    {"name": "SCMP Technology", "url": "https://www.scmp.com/rss/36/feed/", "region": "中国"},
    {"name": "Synced Review", "url": "https://syncedreview.com/feed/", "region": "中国"},
    {"name": "量子位 QbitAI", "url": "https://www.qbitai.com/feed", "region": "中国"},
    {"name": "Qwen Blog (Alibaba)", "url": "https://qwenlm.github.io/blog/index.xml", "region": "中国"},
    # --- Google Workspace / 生産性AI ---
    {"name": "Google Workspace Updates", "url": "http://feeds.feedburner.com/GoogleAppsUpdates", "region": "米国"},
    {"name": "Google Workspace Blog", "url": "https://blog.google/products/workspace/rss/", "region": "米国"},
    {"name": "Microsoft 365 Copilot Blog", "url": "https://techcommunity.microsoft.com/t5/s/gxcuf89792/rss/board?board.id=Microsoft365CopilotBlog", "region": "米国"},
    {"name": "Microsoft 365 Blog", "url": "https://www.microsoft.com/en-us/microsoft-365/blog/feed/", "region": "米国"},
    {"name": "Figma Blog", "url": "https://www.figma.com/blog/feed/atom.xml", "region": "米国"},
    # --- 日本 ビジネス/AIメディア ---
    {"name": "ITmedia ビジネスオンライン", "url": "https://rss.itmedia.co.jp/rss/2.0/business.xml", "region": "日本"},
    {"name": "TechnoEdge", "url": "https://www.techno-edge.net/rss20/index.rdf", "region": "日本"},
    {"name": "Nikkei Asia", "url": "https://asia.nikkei.com/rss/feed/nar", "region": "日本"},
]

# ソース別 Tier 分類（1: AIラボ公式・一次研究 / 2: 高信号深掘り・実践・中国AI / 3: 一般テック・まとめ）
FEED_TIERS: dict[str, int] = {
    # --- Tier 1: AIラボ公式・一次研究 (15) ---
    "OpenAI Blog": 1,
    "Anthropic News": 1,
    "Google AI Blog": 1,
    "DeepMind Blog": 1,
    "Microsoft Blog": 1,
    "NVIDIA Blog": 1,
    "Meta Engineering": 1,
    "Hugging Face Blog": 1,
    "AWS Machine Learning": 1,
    "Stability AI Blog": 1,
    "Mistral AI News": 1,
    "Together AI Blog": 1,
    "Qwen Blog (Alibaba)": 1,
    "ArXiv AI": 1,
    "ArXiv ML": 1,
    # --- Tier 2: 高信号深掘り・実践・生産性公式・中国AI (22) ---
    "MIT Technology Review": 2,
    "Hacker News AI": 2,
    "Product Hunt AI": 2,
    "Import AI": 2,
    "One Useful Thing": 2,
    "Latent Space": 2,
    "Simon Willison's Weblog": 2,
    "Platformer": 2,
    "Semafor Technology": 2,
    "Interconnects AI": 2,
    "Zenn LLM": 2,
    "Google Workspace Updates": 2,
    "Google Workspace Blog": 2,
    "Microsoft 365 Copilot Blog": 2,
    "Microsoft 365 Blog": 2,
    "Figma Blog": 2,
    "KrASIA (36Kr English)": 2,
    "TechNode": 2,
    "Pandaily": 2,
    "SCMP Technology": 2,
    "Synced Review": 2,
    "量子位 QbitAI": 2,
    # --- Tier 3: 一般テック・まとめ・国内一般 (21) ---
    "TechCrunch AI": 3,
    "The Verge AI": 3,
    "Wired AI": 3,
    "Ars Technica AI": 3,
    "ZDNet AI": 3,
    "The Information": 3,
    "Decrypt AI": 3,
    "KDnuggets": 3,
    "MarkTechPost": 3,
    "The Decoder": 3,
    "The Rundown AI": 3,
    "TLDR AI": 3,
    "The Neuron": 3,
    "BBC Technology": 3,
    "NHK 科学・技術": 3,
    "ITmedia AI+": 3,
    "Gizmodo Japan": 3,
    "PC Watch": 3,
    "ITmedia ビジネスオンライン": 3,
    "TechnoEdge": 3,
    "Nikkei Asia": 3,
}


def get_feed_tier(source_name: str) -> int:
    """ソース名から Tier (1〜3) を返す。未登録ソースは 3 を返す。"""
    return READER_CONTEXT_TIERS.get(source_name, FEED_TIERS.get(source_name, 3))

# AI関連キーワード（フィルタリング用）- 拡充版
AI_KEYWORDS = [
    # --- 一般用語 ---
    "AI", "artificial intelligence", "machine learning", "deep learning",
    "neural network", "transformer", "generative AI", "生成AI",
    "人工知能", "機械学習", "大規模言語モデル", "ディープラーニング",
    # --- 主要モデル・サービス ---
    "LLM", "GPT", "GPT-4", "GPT-5", "ChatGPT", "Gemini", "Claude",
    "Copilot", "Midjourney", "Stable Diffusion", "DALL-E", "Sora",
    "Llama", "Mistral", "Grok", "Perplexity", "Suno", "Udio", "Runway", "Pika",
    # --- 主要企業・プラットフォーム ---
    "OpenAI", "Anthropic", "DeepMind", "xAI", "Cohere", "Hugging Face",
    "NVIDIA", "Microsoft", "Google", "Meta", "Apple AI", "Apple Intelligence",
    "Nano Banana", "Antigravity", "Google AI Studio",
    # --- 技術用語 ---
    "AGI", "superintelligence", "AI regulation", "AI ethics", "AI safety",
    "multimodal", "vision model", "language model", "foundation model",
    "fine-tuning", "RAG", "retrieval", "embedding", "prompt engineering",
    "AI agent", "autonomous agent", "reasoning", "chain of thought",
    # --- 英語追加（厳選版） ---
    "breakthrough", "inference", "funding", "deployment", "adoption",
    "regulation update", "open source",
    # --- 日本語追加 ---
    "チャットボット", "自動生成", "AI規制", "AI法",
    "推論", "学習手法", "マルチモーダル", "資金調達", "API",
    "規制", "ガイドライン", "著作権", "雇用",
    # --- 中国AI（固有名詞・中国語。これが無いと中国ソースがスコア0で弾かれる） ---
    "DeepSeek", "Qwen", "通义千问", "文心", "ERNIE", "豆包", "Doubao",
    "Kimi", "Moonshot", "MiniMax", "智谱", "GLM", "ByteDance", "字节跳动",
    "百度", "阿里", "腾讯", "BaiChuan", "Hunyuan", "混元", "Manus",
    "大语言模型", "生成式AI", "人工智能", "AI大模型",
]

# ルートディレクトリ
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))

# 出力ファイルパス
NEWS_BOT_OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")


# ===========================
# RSS フィード外部ファイル読み込み（L8: 動的管理）
# ===========================
# feeds.json が存在する場合、RSS_FEEDS をオーバーライドする
# feeds.json がなければ上記のハードコード済みリストを使用

def _load_external_feeds():
    """feeds.json が存在すればロードし RSS_FEEDS を差し替える"""
    feeds_path = os.path.join(PROJECT_ROOT, "feeds.json")
    if os.path.exists(feeds_path):
        try:
            import json
            with open(feeds_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            feeds = data if isinstance(data, list) else data.get("feeds", [])
            if feeds:
                return feeds
        except Exception:
            pass  # 読み込み失敗時はデフォルトを使用
    return None


_external = _load_external_feeds()
if _external is not None:
    RSS_FEEDS = _external


def morning_feeds() -> list[dict]:
    """朝刊の標準媒体とAI関連に限定する媒体を合わせる。外部指定は従来どおり全体を置き換える。"""
    if _external is not None:
        return list(RSS_FEEDS)
    return [*RSS_FEEDS, *READER_CONTEXT_FEEDS]
