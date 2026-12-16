"""Relevance checks for feeds that also publish general business and public news."""
import re
from html import unescape
from unicodedata import normalize


_HTML_TAG = re.compile(r"<[^>]*>")
_AI_TOPIC = re.compile(
    r"(?<![a-z0-9])(?:artificial intelligence|machine learning|deep learning"
    r"|(?:large language|foundation) models?|AI|LLMs?|ChatGPT|GPT|OpenAI"
    r"|Anthropic|Claude|Gemini|Copilot|DeepSeek|Qwen)(?![a-z0-9])"
    r"|人工知能|機械学習|大規模言語モデル|深層学習",
    re.IGNORECASE,
)
_READER_CONTEXT = re.compile(
    r"中小企業|小規模事業|個人事業|自治体|業務改善|導入事例|活用事例"
    r"|独立検証|第三者評価|実測|実証結果|検証結果|手戻り|見積もり"
    r"|導入費用|運用コスト|費用対効果|失敗|見送り|撤退|撤回"
    r"|\d+(?:\.\d+)?\s*(?:%|時間|分)\s*(?:短縮|削減)"
    r"|\b(?:small business(?:es)?|municipal(?:ity|ities)?|case stud(?:y|ies)"
    r"|independent (?:assessment|evaluation|verification)|field experiment"
    r"|measur(?:ed|ing) (?:impact|cost|productivity)|rework|deployment cost"
    r"|total cost of ownership|roll(?:ed)? back|postmortem)\b",
    re.IGNORECASE,
)


def reader_feed_signals(title: str, summary: str) -> tuple[int, bool, float]:
    """Return relevance, title match and a bounded priority bonus."""
    title = normalize("NFKC", unescape(_HTML_TAG.sub(" ", title)))
    summary = normalize("NFKC", unescape(_HTML_TAG.sub(" ", summary)))
    text = f"{title} {summary}"
    matches = _AI_TOPIC.findall(text)
    if not matches:
        return 0, False, 0.0
    bonus = 1.0 if _READER_CONTEXT.search(text) else 0.0
    return len(matches), bool(_AI_TOPIC.search(title)), bonus
