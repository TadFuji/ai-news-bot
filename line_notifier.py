#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LINE Messaging API を使った通知モジュール

AI ニュース TOP10 を LINE に自動送信する機能を提供します。
v3.6: シェアボタン（Flex Message）の追加
"""

import contextvars
import os
import re
import socket
import urllib.parse
from datetime import date

from linebot.v3.messaging import (
    Configuration,
    ApiClient,
    MessagingApi,
    PushMessageRequest,
    TextMessage,
    FlexMessage,
    FlexCarousel,
    FlexBubble,
    FlexBox,
    FlexText,
    FlexButton,
    FlexSeparator,
    URIAction
)

from share_preview import WEB_BASE as WEB_URL, with_card_version

LINE_ADD_FRIEND_URL = "https://lin.ee/gTGnitS"
_LINE_FLEX_JSON_MAX_BYTES = 45_000
_LINE_URI_MAX_LEN = 950
_LINE_ALT_TEXT_MAX_LEN = 380
_REPORT_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TAKEAWAY_LABELS = {
    "try_prompt": "🧪 今日試せる一手",
    "benchmark_or_cost": "📊 比較・コスト視点",
    "watch_point": "👀 注目ポイント",
}


def _safe_http_url(url: str) -> str:
    """http:// / https:// のみ許可し、欠損・不正・長大 URL は WEB_URL へフォールバックする。"""
    if isinstance(url, str):
        stripped = url.strip()
        if stripped.lower().startswith(("http://", "https://")) and len(stripped) <= 1000:
            return stripped
    return WEB_URL


def _clip_text(text: str, limit: int) -> str:
    clean = (text or "").strip()
    if limit <= 0 or not clean:
        return ""
    if len(clean) <= limit:
        return clean
    return clean[: max(1, limit - 1)] + "…"


def _build_line_share_uri(text: str, report_url: str) -> str:
    """朝刊を先頭に置き、両方の URL を残して本文だけを短くする。"""
    prefix = "https://line.me/R/share?text="
    lead = _clip_text(text, 180)
    while True:
        message = f"{report_url}\n{lead}\n\n毎朝LINEで受け取る👇\n{LINE_ADD_FRIEND_URL}"
        uri = prefix + urllib.parse.quote(message, safe="")
        if len(uri) <= _LINE_URI_MAX_LEN:
            return uri
        if not lead:
            raise ValueError("LINE 共有リンクが長すぎます")
        lead = _clip_text(lead, len(lead) * 3 // 4)


def _report_day(report_date: str) -> str:
    day = report_date.strip() if isinstance(report_date, str) else ""
    if not _REPORT_DATE_RE.fullmatch(day):
        return ""
    try:
        return date.fromisoformat(day).isoformat()
    except ValueError:
        return ""


def _report_url(day: str) -> str:
    base = f"{WEB_URL}?json={day}.json" if day else WEB_URL
    return with_card_version(base)


def create_share_message(top_article: dict | None = None, report_date: str = "") -> FlexMessage:
    """朝刊またはその先頭記事を友だちにシェアするための Flex Message を作成する。"""
    report_url = _report_url(_report_day(report_date))
    if top_article:
        lead = top_article.get("one_liner") or top_article.get("title_ja") or top_article.get("title", "")
        share_url = _build_line_share_uri(f"🤖【AIニュース】{lead}", f"{report_url}#rank-1")
    else:
        share_url = _build_line_share_uri("🤖 毎朝、世界のAIニュースがLINEに届く！", report_url)

    # Flex Message (Bubble) の構築
    bubble = FlexBubble(
        size="kilo",
        body=FlexBox(
            layout="vertical",
            padding_all="md",
            contents=[
                FlexText(
                    text="この記事を友達にシェア",
                    weight="bold",
                    size="sm",
                    color="#1DB446",  # LINE Green
                    align="center"
                ),
                FlexText(
                    text="毎朝のAIニュースを、チームや友人に教えよう！",
                    size="xs",
                    color="#aaaaaa",
                    wrap=True,
                    align="center",
                    margin="md"
                )
            ]
        ),
        footer=FlexBox(
            layout="vertical",
            contents=[
                FlexButton(
                    style="primary",
                    color="#1DB446",
                    action=URIAction(
                        label="📢 シェアする",
                        uri=share_url
                    )
                )
            ]
        )
    )
    
    return FlexMessage(
        alt_text="📢 このニュースをシェアする",
        contents=bubble
    )


def _reader_guides(articles):
    result = []
    for rank, article in enumerate(articles[:10], 1):
        guide = article.get("guide")
        if not isinstance(guide, dict):
            continue
        audience, point = guide.get("audience"), guide.get("point")
        if isinstance(audience, str) and audience.strip() and isinstance(point, str) and point.strip():
            result.append(f"{rank}位｜{_clip_text(audience.strip(), 24)}：{_clip_text(point.strip(), 60)}")
        if len(result) == 4:
            break
    return result


def _reader_notes(article, rank):
    lines = []
    decision = article.get("decision")
    if isinstance(decision, dict) and all(isinstance(decision.get(k), str) and decision[k].strip() for k in ("label", "reason")):
        lines.append(f"{rank}位 判断　{_clip_text(decision['label'].strip(), 20)}｜{_clip_text(decision['reason'].strip(), 75)}")
    unknown = article.get("unknown")
    if isinstance(unknown, str) and unknown.strip():
        lines.append(f"{rank}位 未確認　{_clip_text(unknown.strip(), 60)}")
    return lines


def _reader_extra(articles):
    lines = []
    for field, caption, name in (("mini_lesson", "今日のイチオシ実践", "label"), ("perspective", "編集部の視点", "angle")):
        for rank, article in enumerate(articles[:10], 1):
            value = article.get(field)
            if isinstance(value, dict) and isinstance(value.get(name), str) and value[name].strip():
                lines.append(f"{caption}（{rank}位）　{_clip_text(value[name].strip(), 40)}")
                break
    return lines


def _build_news_carousel(
    articles: list[dict],
    theme: str = "",
    morning_comment: str = "",
    report_date: str = "",
    max_cards: int = 5,
    summary_limit: int = 110,
    action_limit: int = 90,
    sister_links: list[dict] | None = None,
    include_sister_buttons: bool = True,
) -> FlexMessage:
    """表紙＋Top N 記事カード＋6〜10位一覧＋案内シェアの FlexCarousel を構築する。"""
    clean_date = _report_day(report_date)
    report_url = _report_url(clean_date)
    cover_title = f"🤖 AI ニュース TOP10 ({clean_date})" if clean_date else "🤖 AI ニュース TOP10"

    # バブル1: 表紙
    cover_contents = [
        FlexText(text=cover_title, weight="bold", size="sm", color="#1DB446", wrap=True),
    ]
    clean_theme = (theme or "").strip()
    if clean_theme:
        cover_contents.append(
            FlexText(text=_clip_text(clean_theme, 80), weight="bold", size="md", color="#111111", wrap=True, margin="sm")
        )
    clean_comment = (morning_comment or "").strip()
    if clean_comment:
        cover_contents.append(
            FlexText(text=_clip_text(clean_comment, 120), size="xs", color="#555555", wrap=True, margin="sm")
        )
    cover_contents.append(FlexSeparator(margin="md"))
    top3_lines = []
    for idx, art in enumerate(articles[:3], 1):
        headline = (art.get("one_liner") or art.get("title_ja") or art.get("title") or "").strip()
        if headline:
            top3_lines.append(
                FlexText(text=f"{idx}. {_clip_text(headline, 60)}", size="xs", color="#222222", wrap=True, margin="sm")
            )
    guides = _reader_guides(articles)
    if guides:
        cover_contents.append(FlexText(text="あなたに合ったニュース", weight="bold", size="sm", color="#155448", margin="md"))
        cover_contents.extend(FlexText(text=line, size="xs", color="#222222", wrap=True, margin="sm") for line in guides)
    elif top3_lines:
        label = "今朝の3大ニュース" if len(top3_lines) == 3 else "今朝の注目ニュース"
        cover_contents.append(FlexText(text=label, weight="bold", size="sm", color="#155448", margin="md"))
        cover_contents.extend(top3_lines)
    else:
        cover_contents.append(
            FlexText(text="今朝の注目AIニュースをお届けします。", size="xs", color="#222222", wrap=True, margin="sm")
        )

    for line in _reader_extra(articles):
        cover_contents.append(FlexText(text=line, size="xs", color="#555555", wrap=True, margin="sm"))

    bubbles = [
        FlexBubble(
            size="kilo",
            body=FlexBox(layout="vertical", padding_all="md", contents=cover_contents),
            footer=FlexBox(
                layout="vertical",
                contents=[
                    FlexButton(
                        style="primary",
                        color="#1DB446",
                        height="sm",
                        action=URIAction(label=f"Webで全{min(10, len(articles))}件を読む", uri=report_url),
                    )
                ],
            ),
        )
    ]

    # バブル2〜6: Top 1〜max_cards 記事カード
    for rank, a in enumerate(articles[:max_cards], 1):
        title = (a.get("title_ja") or "").strip() or (a.get("title") or "").strip() or "タイトルなし"
        summary = (a.get("summary_ja") or "").strip() or (a.get("summary") or "").strip()
        one_liner = (a.get("one_liner") or "").strip()
        action_item = (a.get("action_item") or "").strip()
        category = (a.get("category") or "").strip() or "AIニュース"
        evidence = (a.get("evidence_level") or "").strip()
        takeaway_type = (a.get("takeaway_type") or "").strip()
        article_url = _safe_http_url(a.get("url", ""))

        sig = a.get("community_signal")
        sig_label = (
            sig.get("label", "").strip()
            if isinstance(sig, dict) and isinstance(sig.get("label"), str)
            else ""
        )
        badge_text = f"{rank}位 · {category}"
        if evidence:
            badge_text = f"{badge_text} [{evidence}]"
        if sig_label:
            badge_text = f"{badge_text} [{_clip_text(sig_label, 20)}]"

        body_contents = [
            FlexText(text=badge_text, size="xs", color="#06c755", weight="bold", wrap=True),
        ]
        if one_liner:
            body_contents.append(
                FlexText(text=f"💡 {_clip_text(one_liner, 80)}", weight="bold", size="md", color="#111111", wrap=True, margin="sm")
            )
        body_contents.append(
            FlexText(
                text=_clip_text(title, 120),
                size="sm",
                weight="regular" if one_liner else "bold",
                color="#333333",
                wrap=True,
                margin="sm",
            )
        )
        if summary:
            body_contents.append(
                FlexText(text=_clip_text(summary, summary_limit), size="xs", color="#666666", wrap=True, margin="sm")
            )
        for line in _reader_notes(a, rank):
            body_contents.append(FlexText(text=line, size="xs", color="#155448", wrap=True, margin="sm"))
        if rank == 1 and a.get("editor_reason"):
            body_contents.append(FlexText(text="編集長の視点　" + _clip_text(a["editor_reason"], 80),
                                         size="xs", color="#155448", wrap=True, margin="sm"))
        if a.get("access"):
            terms = " · ".join(f"{k} {v}" for k, v in a["access"].items() if v != "未確認")
            if terms:
                body_contents.append(FlexText(text=_clip_text(terms, 100), size="xs", color="#155448", wrap=True, margin="sm"))
        if action_item:
            takeaway_label = _TAKEAWAY_LABELS.get(takeaway_type, "👉 今日の一手")
            body_contents.append(
                FlexText(
                    text=f"{takeaway_label}: {_clip_text(action_item, action_limit)}",
                    size="xs",
                    color="#06c755",
                    wrap=True,
                    margin="md",
                )
            )

        share_lead = _clip_text(one_liner or title, 60)
        share_uri = _build_line_share_uri(f"🤖【AIニュース】{share_lead}", f"{report_url}#rank-{rank}")

        bubbles.append(
            FlexBubble(
                size="kilo",
                body=FlexBox(layout="vertical", padding_all="md", contents=body_contents),
                footer=FlexBox(
                    layout="vertical",
                    spacing="sm",
                    contents=[
                        FlexButton(
                            style="primary",
                            color="#1DB446",
                            height="sm",
                            action=URIAction(label="元記事を読む", uri=article_url),
                        ),
                        FlexButton(
                            style="secondary",
                            height="sm",
                            action=URIAction(label="同僚にシェア", uri=share_uri),
                        ),
                    ],
                ),
            )
        )

    # 個別カードに収まらなかった順位から一覧と Web リンクを始める。
    rest_articles = articles[max_cards:10]
    if rest_articles:
        start_rank = max_cards + 1
        end_rank = min(len(articles), 10)
        list_contents = [
            FlexText(text=f"📋 {start_rank}〜{end_rank}位のニュース", weight="bold", size="sm", color="#1DB446", wrap=True),
            FlexSeparator(margin="sm"),
        ]
        for rank, a in enumerate(rest_articles, start_rank):
            raw_title = (a.get("title_ja") or a.get("title") or "タイトルなし").strip()
            short_title = _clip_text(raw_title, 30)
            headline = (a.get("one_liner") or short_title).strip() or "タイトルなし"
            list_contents.append(
                FlexText(text=f"{rank}. {_clip_text(headline, 50)}", size="xs", color="#222222", wrap=True, margin="sm")
            )
            for line in _reader_notes(a, rank):
                list_contents.append(FlexText(text=line, size="xs", color="#155448", wrap=True, margin="sm"))
        more_label = f"Webで6〜{end_rank}位を読む" if max_cards == 5 and end_rank > 6 else "Webで続きを読む"
        bubbles.append(
            FlexBubble(
                size="kilo",
                body=FlexBox(layout="vertical", padding_all="md", contents=list_contents),
                footer=FlexBox(
                    layout="vertical",
                    contents=[
                        FlexButton(
                            style="primary",
                            color="#1DB446",
                            height="sm",
                            action=URIAction(label=more_label, uri=f"{report_url}#rank-{start_rank}"),
                        )
                    ],
                ),
            )
        )

    # バブル8: 案内・シェア
    top1_lead = ""
    if articles:
        top1_lead = (articles[0].get("one_liner") or articles[0].get("title_ja") or articles[0].get("title") or "").strip()
    digest_parts = ["🤖 今朝のAIニュース TOP10"]
    if clean_theme:
        digest_parts.append(f"テーマ: {_clip_text(clean_theme, 40)}")
    if top1_lead:
        digest_parts.append(f"注目: {_clip_text(top1_lead, 50)}")
    digest_share_uri = _build_line_share_uri("\n".join(digest_parts), report_url)
    archive_url = f"{WEB_URL}archive.html"
    share_footer_buttons = [
        FlexButton(
            style="primary",
            color="#1DB446",
            height="sm",
            action=URIAction(label="この朝刊をシェア", uri=digest_share_uri),
        ),
        FlexButton(
            style="secondary",
            height="sm",
            action=URIAction(label="過去ニュース検索", uri=archive_url),
        ),
    ]
    if include_sister_buttons and isinstance(sister_links, list):
        added_sister = 0
        for s in sister_links:
            if added_sister >= 2:
                break
            if not isinstance(s, dict):
                continue
            raw_s_url = s.get("url")
            if not isinstance(raw_s_url, str):
                continue
            clean_s_url = raw_s_url.strip()
            if not clean_s_url.lower().startswith(("http://", "https://")) or len(clean_s_url) > 1000:
                continue
            raw_label = s.get("name") or s.get("title") or "姉妹版を見る"
            btn_label = _clip_text(str(raw_label).strip() or "姉妹版を見る", 20)
            share_footer_buttons.append(
                FlexButton(
                    style="secondary",
                    height="sm",
                    action=URIAction(label=btn_label, uri=clean_s_url),
                )
            )
            added_sister += 1

    bubbles.append(
        FlexBubble(
            size="kilo",
            body=FlexBox(
                layout="vertical",
                padding_all="md",
                contents=[
                    FlexText(
                        text="この朝刊をチームや友人に教える",
                        weight="bold",
                        size="sm",
                        color="#1DB446",
                        align="center",
                        wrap=True,
                    ),
                    FlexText(
                        text="毎朝のAIニュースTOP10をLINEにお届け。過去のニュースも検索できます。",
                        size="xs",
                        color="#666666",
                        wrap=True,
                        align="center",
                        margin="md",
                    ),
                ],
            ),
            footer=FlexBox(
                layout="vertical",
                spacing="sm",
                contents=share_footer_buttons,
            ),
        )
    )

    alt_lead = clean_theme or top1_lead or "注目AIニュースをお届けします"
    alt_text = _clip_text(f"🤖 本日のAIニュース TOP{min(len(articles), 10)}: {alt_lead}", _LINE_ALT_TEXT_MAX_LEN)
    return FlexMessage(
        alt_text=alt_text,
        contents=FlexCarousel(contents=bubbles),
    )


def create_news_carousel(
    articles: list[dict],
    theme: str = "",
    morning_comment: str = "",
    report_date: str = "",
    max_cards: int = 5,
    sister_links: list[dict] | None = None,
) -> FlexMessage:
    """ニュース上位を横スクロールの Flex Carousel カードにする。

    表紙＋Top1〜5カード＋6〜10位一覧＋案内シェアの最大8バブル構成。
    LINE のバブルは既定が白背景のため、文字色は濃色で可読性を確保する。
    """
    return _build_news_carousel(
        articles,
        theme=theme,
        morning_comment=morning_comment,
        report_date=report_date,
        max_cards=max_cards,
        sister_links=sister_links,
    )


def format_news_for_line(articles: list[dict], max_articles: int = 3, report_date: str = "") -> str:
    """
    ニュース記事を LINE 用テキストに整形する
    
    Args:
        articles: 処理済み記事リスト
        max_articles: LINE に送信する記事数（デフォルト: 3件）
        report_date: Web へのリンクに使う配信日 YYYY-MM-DD（任意）
    
    Returns:
        LINE 送信用のテキスト
    """
    if not articles:
        return "📰 本日のAIニュースはありませんでした。"
    
    # ヘッダー
    report_url = _report_url(_report_day(report_date))
    lines = [
        "🤖 AI ニュース TOP 3",
        "─────────",
        ""
    ]
    
    guides = _reader_guides(articles)
    if guides:
        lines[0] = "🤖 AI ニュース TOP10"
        lines.extend(["あなたに合ったニュース", *guides, ""])
        lines.extend(_reader_extra(articles))
        for rank, a in enumerate(articles[:10], 1):
            lines.extend(_reader_notes(a, rank))
        lines.extend(["", "👇 全記事はこちら", report_url])
        return "\n".join(lines)

    # 各記事（LINE では文字数制限を考慮し上位3件のみ）
    for i, article in enumerate(articles[:max_articles], 1):
        title = article.get("title_ja", article.get("title", "タイトルなし"))
        summary = article.get("summary_ja", article.get("summary", ""))
        one_liner = article.get("one_liner", "")
        why_important = article.get("why_important", "")
        url = article.get("url", "")
        
        if one_liner:
            lines.append(f"【{i}】💡 {one_liner}")
            lines.append(f"{title}")
        else:
            lines.append(f"【{i}】{title}")
        lines.append(f"{summary}")
        if why_important:
            lines.append(f"📌 {why_important}")
        lines.append(f"🔗 {url}")
        lines.append("")
    
    # フッター
    if len(articles) > max_articles:
        lines.append(f"💡 残り {len(articles) - max_articles} 件の重要ニュースはウェブで！")
        lines.append("👇 全記事はこちら")
        lines.append(report_url)
    
    lines.extend(_reader_extra(articles))
    for rank, a in enumerate(articles[:10], 1):
        lines.extend(_reader_notes(a, rank))
    return "\n".join(lines)


_LAST_PUSH_AMBIGUOUS_TIMEOUT: contextvars.ContextVar[bool] = contextvars.ContextVar(
    "_last_push_ambiguous_timeout", default=False
)


def _is_timeout_exception(exc: Exception) -> bool:
    """クライアント側タイムアウト（サーバー到達・配信済みが曖昧な例外）かを判定する。"""
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return True
    cls_name = type(exc).__name__.lower()
    msg = str(exc).lower()
    return "timeout" in cls_name or "timed out" in msg or "timeout" in msg


def _push_messages_detailed(messages) -> tuple[bool, bool]:
    """LINE へメッセージ群を送信し、(成功可否, タイムアウト曖昧失敗か) を返す。"""
    channel_access_token = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN")
    user_id = os.environ.get("LINE_USER_ID")

    if not channel_access_token or not user_id:
        print("⚠️ LINE 認証情報が設定されていません (LINE_CHANNEL_ACCESS_TOKEN, LINE_USER_ID)")
        print("   → LINE 送信をスキップします")
        return False, False

    try:
        configuration = Configuration(access_token=channel_access_token)
        with ApiClient(configuration) as api_client:
            messaging_api = MessagingApi(api_client)
            push_request = PushMessageRequest(to=user_id, messages=messages)
            # SDK 既定はタイムアウト無し。応答保留で朝の自動処理ごと止まるのを防ぐ
            messaging_api.push_message(push_request, _request_timeout=30)
        print("✅ LINE 送信成功！")
        return True, False
    except Exception as e:
        ambiguous = _is_timeout_exception(e)
        print(f"❌ LINE 送信エラー: {e}")
        return False, ambiguous


def _push_messages(messages) -> bool:
    """LINE へメッセージ群を送信する単一の送出口。

    将来の一般公開（push → broadcast / multicast）はこの関数の変更だけで
    済むよう、宛先の決定をここに集約する（broadcast-ready）。
    """
    ok, ambiguous = _push_messages_detailed(messages)
    _LAST_PUSH_AMBIGUOUS_TIMEOUT.set(ambiguous)
    return ok


# LINE Messaging API のテキストメッセージ上限（超過すると送信自体が 400 で失敗する）
_LINE_TEXT_LIMIT = 5000


def send_to_line(message_text: str) -> bool:
    """テキスト通知（ニュース本文・障害アラート等）を1通送信する。

    上限超過は API エラーで配信全損になるため、超える場合は末尾を切り詰める。
    """
    if len(message_text) > _LINE_TEXT_LIMIT:
        print(f"  ⚠️ LINE 本文が {len(message_text)} 字（上限 {_LINE_TEXT_LIMIT}）— 末尾を切り詰め")
        message_text = message_text[:_LINE_TEXT_LIMIT - 1] + "…"
    return _push_messages([TextMessage(text=message_text)])


def _has_line_credentials() -> bool:
    return bool(os.environ.get("LINE_CHANNEL_ACCESS_TOKEN") and os.environ.get("LINE_USER_ID"))


def _build_sized_carousel(
    articles: list[dict],
    theme: str,
    morning_comment: str,
    report_date: str,
    sister_links: list[dict] | None = None,
) -> FlexMessage | None:
    """45KB 上限内に収まる FlexCarousel を段階縮退しながら生成する。"""
    tiers = (
        (5, 110, 90, True),
        (5, 50, 50, True),
        (3, 40, 40, False),
    )
    for max_cards, summary_limit, action_limit, include_sister in tiers:
        msg = _build_news_carousel(
            articles,
            theme=theme,
            morning_comment=morning_comment,
            report_date=report_date,
            max_cards=max_cards,
            summary_limit=summary_limit,
            action_limit=action_limit,
            sister_links=sister_links,
            include_sister_buttons=include_sister,
        )
        payload_bytes = len(msg.to_json().encode("utf-8"))
        if payload_bytes <= _LINE_FLEX_JSON_MAX_BYTES:
            return msg
        print(
            f"  ⚠️ Flex JSON サイズ超過 ({payload_bytes} bytes > {_LINE_FLEX_JSON_MAX_BYTES}) "
            f"— max_cards={max_cards}, summary={summary_limit} から縮退"
        )
    return None


def send_news_to_line(
    articles: list[dict],
    theme: str = "",
    morning_comment: str = "",
    report_date: str = "",
    sister_links: list[dict] | None = None,
) -> bool:
    """
    AI ニュースを LINE に送信するメイン関数（1通完結の FlexCarousel 優先＋テキストフォールバック）

    Args:
        articles: 処理済み記事リスト
        theme: 本日のテーマ（任意）
        morning_comment: 編集長コメント（任意）
        report_date: 配信日 YYYY-MM-DD（任意）
        sister_links: 姉妹媒体リンク（任意）

    Returns:
        送信成功なら True
    """
    print()
    print("📱 LINE への送信を開始...")

    if not articles:
        return send_to_line("📰 本日のAIニュースはありませんでした。")

    flex_msg = None
    try:
        flex_msg = _build_sized_carousel(
            articles, theme, morning_comment, report_date, sister_links=sister_links
        )
    except Exception as e:
        print(f"  ⚠️ Flex Carousel 構築エラー（テキストへフォールバック）: {e}")

    if flex_msg is not None:
        _LAST_PUSH_AMBIGUOUS_TIMEOUT.set(False)
        if _push_messages([flex_msg]):
            return True
        if _LAST_PUSH_AMBIGUOUS_TIMEOUT.get():
            print("  ⚠️ LINE 送信がタイムアウトしたため、二重送信防止としてテキストフォールバックを中止します")
            return False
        if not _has_line_credentials():
            return False
        print("  ⚠️ Flex Carousel 送信失敗 — テキスト形式へフォールバックします")

    message_text = format_news_for_line(articles, report_date=report_date)
    return send_to_line(message_text)
