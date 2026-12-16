> 🇺🇸 [English README](README_EN.md)

運用・改修の前に [handoff.md](handoff.md) と [日次起動・監視・復旧](automation/README.md) を読む。主起動はnews-clock（07:07 JST以降、5分刻みで確認し通常07:10頃起動）、実処理はGitHub Actions。変更担当者は [AGENTS.md](AGENTS.md) に従い毎回引き継ぎを更新する。

<p align="center">
  <h1 align="center">🤖 AI News Bot</h1>
  <p align="center">
    <strong>世界のAIニュースを、朝7時に日本語で届ける完全自動パイプライン</strong>
  </p>
  <p align="center">
    <a href="https://github.com/TadFuji/ai-news-bot/actions/workflows/daily_rss_gemini.yml"><img src="https://github.com/TadFuji/ai-news-bot/actions/workflows/daily_rss_gemini.yml/badge.svg" alt="Daily Pipeline"></a>
    <a href="https://github.com/TadFuji/ai-news-bot/actions/workflows/collect_candidates.yml"><img src="https://github.com/TadFuji/ai-news-bot/actions/workflows/collect_candidates.yml/badge.svg" alt="Candidate Collection"></a>
    <a href="https://opensource.org/licenses/MIT"><img src="https://img.shields.io/badge/License-MIT-green.svg" alt="License: MIT"></a>
    <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/Python-3.10+-3776AB.svg?logo=python&logoColor=white" alt="Python 3.10+"></a>
    <a href="https://deepmind.google/technologies/gemini/"><img src="https://img.shields.io/badge/AI-gemini--4--hydrogen-4285F4.svg?logo=google&logoColor=white" alt="gemini-4-hydrogen"></a>
  </p>
  <p align="center">
    <a href="https://tadfuji.github.io/ai-news-bot/">📰 公開ポータル</a> ·
    <a href="#-クイックスタート">⚡ クイックスタート</a> ·
    <a href="#-アーキテクチャ">🏗️ アーキテクチャ</a> ·
    <a href="README_EN.md">🇺🇸 English</a>
  </p>
</p>

---

## 📖 概要

世界中の膨大なAIニュースから、**日本のビジネスリーダー**にとって真に価値のある情報だけを抽出し、日本語で要約・配信する**完全自動化パイプライン**です。

> 「情報の海で溺れない、賢明な判断を下すための羅針盤」

<p align="center">
  <img src="https://tadfuji.github.io/ai-news-bot/ogp_latest.jpg" alt="毎朝自動生成される朝刊カード" width="640">
  <br><sub>▲ 朝刊で生成したWeb用の図解（実データ）</sub>
</p>

**サーバー維持費ゼロ** — GitHub Actions 上で完結し、GitHub Pages・LINEへ毎朝自動配信します。

### パイプライン概要

| ステージ | 時刻 (JST) | 処理内容 | 出力 |
|---------|-----------|---------|------|
| **収集** | 07:07のStage 2内 | 63件のRSSフィードをクロール、3層Tier＋鮮度・キーワードで55件を抽出（独立Stage 1の03:00自動起動は停止、手動のみ） | 候補記事 |
| **1次分析** | 07:07のStage 2内 | 上位30件の本文・表・一次URLを抽出し、Gemini で最大35件へ翻訳・分類・スコアリング・So What分析 | スコアリング済み候補 |
| **2次キュレーション** | 07:07 | Gemini 編集キュレーション（過去7日記憶・続報リンク・確度ラベル・重複排除・原文照合後に最大10件） | **朝刊 Top 10** |
| **配信** | 07:07 | LINEを送信し、Webを更新 | Web / LINE |
| **週刊コラム** | 日曜 09:47（schedule、遅延あり） | 「今週のAI通信簿」を生成・保存・配信 | コラム + LINE Flex |

### 配信チャネル

- 🌐 **[GitHub Pages ポータル](https://tadfuji.github.io/ai-news-bot/)** — 30秒スキャン（コンパクト／フル切替）・新聞1面型階層レイアウト・全文検索アーカイブ・図解パネル・ブックマーク／URLコピー／LINE共有・姉妹 note 連携・静的プリレンダリング対応
- 📱 **LINE** — 1通完結の 8バブル Flex Carousel 朝刊（表紙＋Top1〜5カード＋6〜10位一覧＋Web全文＆同僚シェア、障害時はテキスト自動フォールバック）

---

## 🎯 編集方針（Editorial Policy）

AIを単なる翻訳機ではなく、**「AIトレンドアナリスト」**として定義し、以下の3つの基準で情報を厳選します：

1. **生存戦略** — 「この技術は私たちの働き方をどう変えるか？」
2. **リスク管理** — 「教育・著作権・セキュリティの観点で何に注意すべきか？」
3. **身近な利便性** — 「LINEやExcelなど、日常ツールがどう進化したか？」

---

## 🏗️ アーキテクチャ

GitHub Actions を中核とした、モダンなサーバーレス・アーキテクチャです。

```mermaid
graph TD
    subgraph "データソース"
        RSS["63 RSS Feeds<br/>(ArXiv, HN, TechCrunch, NHK, 中国メディア, Workspace 等)"]
    end

    subgraph "Stage 1 — 独立起動は手動のみ"
        COLLECT["collect_rss_gemini.py<br/>RSS収集 + 時間フィルタ"]
        SCORE["キーワードスコアリング<br/>(config.py の AI_KEYWORDS)"]
        GEMINI1["ai_client.py<br/>Gemini 1次分析: 翻訳 + 分類"]
    end

    subgraph "Stage 2 — 07:07 JST"
        FRESH["追加RSS収集<br/>(速報キャッチ)"]
        DEDUP["3日間の重複排除<br/>(URL ベース)"]
        GEMINI2["curate_morning_brief.py<br/>Gemini 2次キュレーション"]
    end

    subgraph "出力生成"
        BUILD["build_pages.py<br/>JSON + latest.json 生成"]
        DIST["distribute_daily.py<br/>LINE 配信"]
    end

    subgraph "配信チャネル"
        WEB["GitHub Pages"]
        LINE["LINE Messaging API"]
    end

    RSS --> COLLECT --> SCORE --> GEMINI1
    GEMINI1 -->|"candidates_*.json"| FRESH
    FRESH --> DEDUP --> GEMINI2
    GEMINI2 -->|"morning_brief_*.json"| BUILD
    GEMINI2 -->|"morning_brief_*.json"| DIST
    BUILD --> WEB
    DIST --> LINE

    style RSS fill:#1e293b,color:#e2e8f0
    style GEMINI1 fill:#4f46e5,color:#fff
    style GEMINI2 fill:#4f46e5,color:#fff
    style WEB fill:#059669,color:#fff
    style LINE fill:#06c755,color:#fff
```

### 耐障害設計

| 機能 | 説明 |
|-----|------|
| **リトライ** | Gemini API 呼び出しを最大2回、指数バックオフで再試行 |
| **フォールバック** | API障害時は翻訳済みフィールド (`title_ja`, `summary_ja`) を使用 |
| **ヘルスチェック** | フォールバック発動時に LINE 障害通知 + GitHub Actions を赤ステータスに |
| **重複排除** | 過去3日URL除外＋過去7日既報照合（続報は維持）＋見出し類似度クラスタリング |

---

## 📂 プロジェクト構造

```
ai-news-bot/
├── .github/workflows/          # GitHub Actions（日次・週次・リント）
│   ├── collect_candidates.yml  #   Stage 1 (03:00 JST): RSS収集 + 1次分析
│   ├── daily_rss_gemini.yml    #   Stage 2 (07:07 JST): 朝刊キュレーション + 配信
│   ├── weekly_column.yml       #   日曜コラム生成
│   ├── tests.yml               #   pytest 実行（push/PR）
│   └── lint.yml                #   ruff によるコード品質チェック
│
├── config.py                   # RSSソース (63件), AIキーワード, 設定
├── rss_client.py               # RSS フィードパーサー
├── article_extractor.py        # 記事本文の抽出（trafilatura）
├── dedup.py                    # 意味的重複排除（Jaccard 類似度）
│
├── collect_rss_gemini.py       # Stage 1: 収集 + スコアリング + 1次分析
├── ai_client.py                # Gemini API クライアント（プロンプト設計）
├── curate_morning_brief.py     # Stage 2: 2次キュレーション + オーケストレーション
├── sister_signals.py           # 姉妹媒体（HN/Reddit 日本語解説 note）公開シグナル照合（完全疎結合）
├── collect_ai_news.py          # xAI Grok 経由のX調査収集（実験的・未自動化）
│
├── build_pages.py              # 静的サイト生成（GitHub Pages 用 JSON/HTML）
├── distribute_daily.py         # 朝刊をLINEへ配信
├── line_notifier.py            # LINE Messaging API（Flex Message 対応）
│
├── generate_weekly_column.py   # 週刊コラム（AIエッセイ）生成
├── db_utils.py                 # データベース共通ユーティリティ
├── save_to_db.py               # 国内ニュース → SQLite/MySQL
├── save_global_news.py         # グローバルニュース → SQLite/MySQL
├── monitor_models.py           # 月次AIモデルリリース監視
│
├── app.py                      # Streamlit ダッシュボード（管理用）
├── generators/                 # 図解・PDFレポート・動画生成
├── utils/                      # 補助スクリプト（PDF変換等）
├── tests/                      # pytest テストスイート
├── ai_news.db                  # SQLite データベース（蓄積記事）
├── docs/                       # GitHub Pages（公開ディレクトリ）
├── output/                     # 中間生成物（gitignored）
│
├── .env.example                # 環境変数テンプレート
├── requirements.txt            # Python 依存関係
├── CONTRIBUTING.md             # 貢献ガイドライン
├── HISTORY.md                  # 変更履歴
├── SECURITY.md                 # セキュリティポリシー
└── LICENSE                     # MIT ライセンス
```

---

## ⚡ クイックスタート

### 前提条件

- Python 3.10 以上
- [Google AI Studio API Key](https://aistudio.google.com/apikey)（Gemini 用）

### インストール

```bash
# リポジトリのクローン
git clone https://github.com/TadFuji/ai-news-bot.git
cd ai-news-bot

# 仮想環境の作成
python -m venv .venv
source .venv/bin/activate  # Linux/macOS
# .venv\Scripts\activate   # Windows

# 依存関係のインストール
pip install -r requirements.txt

# 環境変数の設定
cp .env.example .env
# .env を編集して API キーを設定
```

### 環境変数

| 変数名 | 必須 | 説明 |
|--------|------|------|
| `GOOGLE_API_KEY` | ✅ | Google AI Studio の API キー（Gemini 用） |
| `LINE_CHANNEL_ACCESS_TOKEN` | 任意 | LINE Messaging API アクセストークン |
| `LINE_USER_ID` | 任意 | LINE 配信先ユーザー/グループ ID |
| `GEMINI_IMAGE_API_KEY` | 任意 | 当日のWeb用図解を生成する鍵。未設定なら図解を省略 |
| `XAI_API_KEY` | 任意 | xAI (Grok) API キー（X調査収集を使う場合） |

朝刊・日曜版ともXへの投稿は行いません。Webの図解は朝刊の配信時に生成します。サイトだけを再構築するときは画像生成APIを呼びません。

### ローカル実行

```bash
# Stage 1: ニュース収集・分析
python collect_rss_gemini.py

# Stage 2: キュレーション・配信
python curate_morning_brief.py

# 週刊コラム生成
python generate_weekly_column.py

# 管理ダッシュボード起動
streamlit run app.py
```

### GitHub Actions でのデプロイ

1. このリポジトリを Fork
2. **Settings → Secrets → Actions** で `GOOGLE_API_KEY` を設定
3. LINE配信用の認証情報を追加し、図解を使う場合は `GEMINI_IMAGE_API_KEY` も設定
4. この運用ではnews-clockが07:07 JST以降5分刻みで確認し、通常07:10頃にStage 2を起動します。予備scheduleは07:37 JST、独立Stage 1は手動のみ。Forkだけではnews-clockの主起動は設定されません。[起動契約](automation/README.md)を確認してください。

---

## 🧠 AI キュレーションの仕組み

gemini-4-hydrogen（Flex 推論・思考レベル LOW、混雑・遅延時は通常モードへ自動退避）を使った**2段階キュレーション**設計です。

### 1次分析 — アナリストモード (`ai_client.py`)

63件のRSSフィードを3層 Tier（公式ラボ・一次研究／深掘り技術・中国AI／一般テック・国内）＋キーワード・鮮度で55件に絞り、上位30件の本文・表・一次情報URLを抽出。AIに**「シニアAIトレンドアナリスト」**のペルソナを定義し、最大35件へ厳選しつつ各記事に対して：

- タイトル・要約を自然な日本語に翻訳
- カテゴリ分類（対話型AI / 画像・動画AI / 中国AI / ビジネス活用 / リスク・規制 / 日本市場 / 研究・技術 の7分類）
- **So What?** 分析（ビジネスインパクトの解説）
- 読者への影響30点、今試せる実用性20点、新規性15点、出典の信頼性15点、日本との関連10点、長期的な影響10点で評価する。各項目を0〜5で採点し、`reader_ranking.py` が合計100点に換算する。全件に6項目の採点がない場合だけ従来の重要度を使用する。採点済みと未採点が混在するときは採点済みを優先する。
- 標準58媒体に、朝刊専用のデジタル庁、東京都報道発表、ITmedia エンタープライズ、MONOist、METRを加え、計63媒体をまとめて収集・記録する。外部の `feeds.json` を明示した場合はその一覧を優先する。追加5媒体はAIに関する記事に限定する。`reader_feeds.py` が自治体や中小企業の事例、費用や手戻り、失敗、第三者による検証を優先する。分析の上限とAIを呼び出す工程は従来どおり。

### 2次キュレーション — 編集長モード (`curate_morning_brief.py`)

AIが**編集長**として、最大35件の分析済み候補と過去7日間の既報記憶から最終 Top 10 を選定：

- その日のニュースを一本の物語として繋ぐ**テーマ**を生成
- 編集者目線の**朝刊コメント**を執筆
- **新聞1面型の階層編集**（`lead` 1〜2本は `deep_context` で背景深掘り / `standard` / `quick`）と**読者配分ガイドライン**を適用
- 各記事の**一言要約**・`takeaway_type` 別の**具体的な一手**（`action_item`）・**専門用語1行補足**（`jargon_note`）・**確度ラベル**（`公式発表` / `実測・論文` / `報道` / `未検証の主張`）・**続報リンク**（`follow_up_of`）・**公式・関連リンク**（`primary_url`）を作成
- カテゴリ多様性（同一カテゴリ最大3件）およびソース多様性（`max_per_source=2`、不足時は件数優先で補完）を担保

---

### 照合と読者向けの追加欄（2026-12-16）

- **既報と続報**　`news_history.py` が過去7日分の見出し・要約・製品名・数字を比較する。既報の言い換えは除き、元の号と見出しが確認できた続報には、前回の要約と当日版へのリンクを付ける。
- **原文との照合**　`ai_client.py` は候補の見出しと本文冒頭（本文がなければRSS要約）を一時ファイルに保持する。`editorial_review.py` は数値の単位・対象、日付、料金、対応言語などを規則で照合する。抜粋のない旧候補では原文照合を省略する。全文や全主張の真偽を保証するものではない。照合用の原文と条件の抜粋は公開用データに渡さない。
- **掲載数**　見出しや要約に疑義があれば次候補を検査し、補足欄だけの問題なら該当欄を外す。差し替え、候補補充、生成失敗時の代替記事にも同じ検査を適用する。媒体の分散を優先し、検査を通った記事で最大10件をそろえる。不足時は実数を案内し、0件なら配信開始記録の前に異常終了する。
- **朝刊**　WebとLINEの冒頭に、実際の順位と読者別の案内を最大4件表示する。該当する記事がなければ上位3件を紹介する。1位の選定理由には編集部の見解と明記する。Webの見出しは該当記事に移動できる。条件の表示や比較は掲載時点の情報に限る。
- **利用条件と比較**　`service_terms.py` は原文と一致する抜粋を検査し、日本での提供、言語、料金、端末、対象、時期を分ける。曖昧な条件は「未確認」とする。`daily_extras.py` は同じ用途の別製品に共通の確認項目がある場合だけ、当日・直近7日の記事から日付と出典を付けた比較表を1件作る。今日の実践を毎号1件、実習用の指示文と答えを確かめるポイント付きで紹介する。過去7日間と異なる題材を優先する。
- **判断と留保**　`reader_guide.py` が、確認できた条件に応じて「今すぐ試す」「該当する人は試す」「続報を待つ」「知っておけば十分」「注意が必要」のいずれかと理由を添える。判断の材料がない場合は省略する。試験結果や調査からは分からないこと、失敗事例から学べることも必要に応じて添える。実務での効果を断定する見出しや説明は掲載前に検査する。
- **編集部の視点**　`reader_perspective.py` が過去30日から同じ具体的な作業を扱った記事を探す。同じ発表を除き、関連を示せるときだけ日付と過去号へのリンクを付けて1件紹介する。30日分の照合はローカル処理で、AIに渡す既報は7日分のままとする。
- **手動投稿用の原稿**　Macの `outbox-import/ai_news_article.py` が公開JSONからObsidian用のX記事原稿を作る。1位の解説と、読者別の案内、実践、参考になる過去記事を組み合わせる。投稿は執筆者が行い、既存の原稿と表紙は上書きしない。
- **読者の議論**　`sister_signals.py` の姉妹媒体表示とは別に、`discussion.py` が記事URL・投稿・コメントの対応を確認する。Hacker NewsとRedditの公開コメントから話題とリンクを紹介する。Redditは投稿URL自体が一致する場合に限る。確認できない日や取得失敗時は表示しない。コメント本文や投稿者名は保存しない。
- **日曜版**　`weekly_followup.py` は7・30・90日前の号から、本紙が明示した続報を日付と見出しでたどる。号がない期間は省略する。追跡できなかった場合は、本紙での続報の有無だけを伝える。

### 読者の反応を試す（ローカル専用、公開サイトでは無効）

`python feedback_local.py` で `http://127.0.0.1:8795/` にだけプレビューを開く。既定ではメモリ上で、日付・順位・3種類の反応別に件数だけを集計する。投票済みの印はブラウザ内に残る。公開ページには投票ボタンが出ず、投票先もない。個人の識別や厳密な重複排除は行わない。

ローカルで継続して試す場合のみ、リポジトリ外の専用ファイルを `NEWS_FEEDBACK_DB` に指定する（拡張子 `.db`）。`reader_feedback.py` は直近の完了した7日間を使用し、反応が十分ある場合だけ同点の隣接候補の順序に反映する。記事・反応ごとに上限5件を数え、総計30件以上、対象分野に3記事以上かつ15件以上を必要とする。未設定時はデータベースを開かない。GitHub Actionsには設定しない。

---

## 🔧 カスタマイズ

### RSS ソースの追加

`config.py` を編集してフィードを追加：

```python
RSS_FEEDS = [
    {"name": "Example", "url": "https://example.com/rss", "region": "米国"},
    # 標準58件。朝刊では morning_feeds() で5件を追加して計63件
]
```

### AI キーワードの調整

```python
AI_KEYWORDS = [
    "artificial intelligence", "machine learning", "LLM",
    "生成AI", "大規模言語モデル",
    # 網羅的なキーワードリスト
]
```

---

## 🤝 コントリビューション

バグ報告、新規 RSS ソースの推薦、プロンプト改善提案を歓迎します！
詳細は [CONTRIBUTING.md](CONTRIBUTING.md) をご覧ください。

**特に歓迎する貢献：**
- 🌐 新しい RSS フィードソース（日英以外の言語も）
- 🧪 パースやキュレーションロジックのユニットテスト
- 🎨 GitHub Pages の UI 改善
- 📊 分析ダッシュボード機能

---

## 📄 ライセンス

MIT License — 詳細は [LICENSE](LICENSE) を参照してください。

---

<p align="center">
  Built with ❤️ by <a href="https://github.com/TadFuji">Tad Fuji</a> · Powered by <a href="https://deepmind.google/technologies/gemini/">gemini-4-hydrogen</a>
</p>
