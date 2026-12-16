import os
import json
import glob
import re

from dotenv import load_dotenv
from config import NEWS_BOT_OUTPUT_DIR
from line_notifier import send_news_to_line

# Load Env
load_dotenv()


def get_latest_report():
    # Find latest report JSON in output/ (morning_brief preferred, ai_news as fallback)
    files = glob.glob(os.path.join(NEWS_BOT_OUTPUT_DIR, "morning_brief_*.json"))
    if not files:
        files = glob.glob(os.path.join(NEWS_BOT_OUTPUT_DIR, "ai_news_*.json"))
    if not files:
        return None
    # Sort by mtime
    latest_file = max(files, key=os.path.getmtime)
    return latest_file


def _extract_report_date(report_path):
    """レポートファイル名（morning_brief_YYYYMMDD.json 等）から YYYY-MM-DD を抽出する。"""
    match = re.search(r"(\d{4})(\d{2})(\d{2})", os.path.basename(report_path or ""))
    if not match:
        return ""
    y, m, d = match.groups()
    return f"{y}-{m}-{d}"


def main(report_path=None):
    """指定された朝刊を LINE に送る。単独実行時のみ最新のレポートを探す。"""
    result = {"line": False}
    report_path = report_path or get_latest_report()
    if not report_path:
        print("❌ No report found to distribute.")
        return result

    print(f"📄 Loading report: {report_path}")
    with open(report_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    articles = data.get("articles", [])
    if not articles:
        print("⚠️ No articles in report.")
        return result

    report_date = _extract_report_date(report_path)
    raw_sister = data.get("sister_links")
    sister_links = raw_sister if isinstance(raw_sister, list) and raw_sister else None
    try:
        line_kwargs = {
            "theme": data.get("theme", ""),
            "morning_comment": data.get("morning_comment", ""),
            "report_date": report_date,
        }
        if sister_links:
            line_kwargs["sister_links"] = sister_links
        result["line"] = bool(send_news_to_line(articles, **line_kwargs))
    except Exception as e:
        print(f"❌ Error sending to LINE: {e}")

    return result


if __name__ == "__main__":
    if not main()["line"]:
        raise SystemExit(1)
