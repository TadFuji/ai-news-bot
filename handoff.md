# handoff.md — AIニュースの引き継ぎ

最終確認は2026-12-19。時刻係 `news-clock` が07:07以降に5分ごとに確認し、通常は07:10頃にGitHub Actionsを起動する。時刻は日本時間。朝刊の運用は [automation/README.md](automation/README.md)、構成は [README.md](README.md)、変更履歴は [HISTORY.md](HISTORY.md) を参照。担当者は [AGENTS.md](AGENTS.md) に従い引き継ぎを更新する。10月10日の収集障害については [復旧記録](automation/RECOVERY_HANDOFF.md) を先に読む。

## 2026-12-19 10:16 JST　LINEで朝刊を共有するときのキャッシュ対策

- [共有URLの仕様](docs/ARCHITECTURE.md#line-link-previews)に沿い、[固定画像](docs/ogp_card.jpg)の内容から [share_preview.py](share_preview.py) が版を算出。[ビルド](build_pages.py)と[公開HTML](docs/index.html)の両画像タグ、[LINE](line_notifier.py)とWebの共有URLに同じ版を付けた。今回の[最新版共有リンク](https://tadfuji.github.io/ai-news-bot/?v=9965c1282fcb)は日付を固定しない。画像を差し替える際はHTMLの版も同時に更新する。
- 朝刊と記事の共有文の先頭に表示した号のURLを置く。記事のコピーもその号の該当順位に移動する。元記事への直接リンクは維持。個別カードが3枚に減ったときは続きが4位から開くよう修正した。既存のトークは書き換わらない。
- Python 3.11で287件とサブテスト7件、Ruffに合格。独立レビューで重大な指摘なし。スマホ幅のChromeで最新号、過去号、欠番時の代替表示、全記事のリンクとコピー、画像の内容を検証した。公開後はPagesのHTMLと画像を照合する。LINE実機での表示、次回の定期配信は未確認。動作確認のために配信を起動しない。
- 戻すときはこの変更のコミットのみを `git revert` する。画像の「LINE・Web」への修正は残る。

## 2026-12-19 10:05 JST　リンクプレビューの配信先を「LINE・Web」に更新

- [固定カード](docs/ogp_card.jpg)下段の「LINE・X・Web」を「LINE・Web」に変更。1200×630のJPEGと既存URLを維持した。参照元は `docs/index.html` と `build_pages.py` の `og:image`・`twitter:image`。日替わり図解、公開記事、配信処理は変更していない。
- 変更前後の画素差は下段中央に限定。Python 3.11でテスト280件とサブテスト7件、Ruffに合格。Pages公開後は[固定画像のURL](https://tadfuji.github.io/ai-news-bot/ogp_card.jpg)とリポジトリの画像を照合する。共有アプリのキャッシュには以前の画像が残る場合がある。
- 戻す場合はこの変更のコミットだけを `git revert` する。配信の再実行は不要。

## 2026-12-19 09:56 JST　リポジトリの説明と運用手順の更新

- [日本語](README.md)・[英語](README_EN.md)のREADME、[設計書](docs/ARCHITECTURE.md)、[運用手順](automation/README.md)を `906f737` 時点の実装に合わせた。標準63フィード、Gemini 4 Hydrogen、読者向け採点、原文抜粋との照合、LINEとWebへの配信を記載。Xは別のMac処理で原稿・表紙を用意し、手動で投稿する。退役済みの管理画面の起動案内はローカルプレビューに置き換えた。
- 根拠は `config.py`、`ai_client.py`、`curate_morning_brief.py`、`line_notifier.py`、`automation/save_brief.py`、日次・週次のワークフローと[12月19日の実行](https://github.com/TadFuji/ai-news-bot/actions/runs/50399026575)。起動時刻、Geminiの試行上限、LINEタイムアウト時の扱い、保存だけの再試行を区別した。
- 隔離したPython 3.11環境でpytest 280件とサブテスト7件、Ruffに合格。文書内の相対リンク100件、公開ページとRSS、ローカルプレビュー2種類、Chromeでの設計図の描画を確認。独立検証で重大な指摘なし。Aboutでは原文抜粋との照合対象を一部の記述と明示する。実行コード・記事データ・配信記録・ワークフローの変更、配信や再送はない。保存処理は引き続き次の通常配信で確認する。
- 取り消す場合はこの文書変更だけを `git revert` する。GitHubのAbout欄はGitの管理外のため別途確認する。配信済みの号と配信開始記録は維持する。

## 2026-12-19 08:19 JST　LINE送信後のWeb版の復旧と保存処理の見直し

- [朝刊の実行記録](https://github.com/TadFuji/ai-news-bot/actions/runs/50399026575) では07:17にLINE送信が成功し、最後のGitHubへのpushが約300秒でタイムアウト。main には配信開始記録だけが残った。配信の再実行は行わず、開始記録と起動要求はそのまま保持。
- Web版を別コミットに分け、LINEの10件の順位・見出し、上位5件の記事リンク、読者別案内と実践を復元。表示が省略された要約と下位5件のリンクは配信内容と各出典から補った。元の図解、利用量、収集ログは回収できず、図解は非表示。有料の再生成はしていない。
- `.github/workflows/daily_rss_gemini.yml` と `automation/save_brief.py` で保存時の通信だけを最大3回試行。保存に失敗したときに公開データを7日間残す手順は [運用文書](automation/README.md) を参照。
- `tests/test_save_brief.py` で通信切断、応答だけの消失、競合、退避範囲を検証。全280件とサブテスト7件、Ruffが通過。復元した日付別JSONと最新版は一致し、索引の過去333件は変更なし。次回の通常配信で保存結果を確認する。実際の本番障害時の退避は未検証。
- 切り戻す場合は保存処理の変更コミットだけを `git revert` する。公開済みの号と配信開始記録は保ち、内容の訂正は個別に反映する。

## 2026-12-16 11:07 JST　読者別の案内と選定の見直し

- ニュースを仕事の判断に使えるよう、`config.py` と `reader_feeds.py`、`collect_rss_gemini.py` で国内の実務や第三者評価を扱う5フィードを追加。AI関連だけを候補にする。`ai_client.py` と `reader_ranking.py` で6項目の採点を既存の生成に含める。35件の候補上限は維持。
- `curate_morning_brief.py`、`editorial_review.py` は元の媒体名と一次リンクを照合し、根拠を超えた効果の断定を抑え、採用順を確定する。`reader_guide.py` が判断の目安・留保・失敗事例からの教訓と読者別の案内を付ける。`daily_extras.py` は実践と確認方法、`reader_perspective.py` は過去30日中の関連記事に基づく読みどころを作る。
- `build_pages.py` と `docs/editorial.js`、`docs/editorial.css`、`line_notifier.py` で追加欄に対応。案内がない号では従来の上位3件。Xの自動投稿は廃止のまま。投票先を公開しない。公開済みのJSON・配信記録・訂正は差し替えない。
- 隔離した作業用コピーでpytest 270件とサブテスト7件、Ruff、JavaScript構文検査に合格。Chromeの320・390・1280pxで下位記事への移動と過去号の表示を確認。12月3〜16日号の140件を当時の順位のまま再現し、全14号で実践1件、案内3〜4件。12月14日の1件は断定表現で要確認となり、再現時だけ元の位置に残した。過去号には新しい採点や原文抜粋がないため、順位と原文照合は模擬データで検証した。外部への配信や有料生成は実行していない。
- 朝刊は標準58件とAI記事に限定する5件を一度に取得し、外部一覧の指定があればそちらを優先する。追加5件から計285記事を取得。arXivは旧URLからHTMLが返る場合があり、AI・MLを取得確認済みの公式HTTPS版に更新。MacのPythonでTechnoEdgeの証明書検証に失敗したが、macOSのcurlと直近7回の本番では取得できている。Microsoft 365 Copilot Blogは空。次の本番の取得記録も確認する。
- 利用条件を照合できない新サービスは試用の推奨を控える。独立レビューで重大・中程度の指摘なし。Mac側は `77c09dd`（40テストと既存号のdry-run合格）。過去の原稿や表紙を上書きしない。
- 反映後の定時実行で6項目の採点、記事の差し替え、Webの案内とLINEの配信結果、手動投稿用の原稿を確認する。再送はしない。復旧には今回の変更だけを取り消す。変更前は `d15bc15`、Mac原稿側は `e3eb216`。公開済みデータは維持する。

## 2026-12-16 09:59 JST　AIニュースTOP10のX投稿とWebのX共有を廃止

- 朝刊は `distribute_daily.py` で保存直後の同じ号をLINEに送信し、`curate_morning_brief.py` からWebを更新する。送信前記録と二重配信防止を維持。LINE失敗時にもWeb更新を試み、異常終了する。X失敗時のLINE通知を廃止。
- `generate_weekly_column.py` の日曜スレッド、`_archive/app.py` の投稿・返信・告知投稿、`docs/index.html` のX共有を削除。日次・週次のGitHub ActionsからX投稿用の鍵・配信モードの参照を外し、依存一覧からTweepyを除外。登録済みの鍵と過去記事は変更していない。詳細は [README](README.md) と [運用手順](automation/README.md) を参照。
- `build_pages.py` と `generators/infographic_maker.py` で朝刊配信時に当該号の図解を生成。単独ビルド時は画像APIを呼ばない。図解URLは日付別にし、生成失敗時は非表示。12月16日の訂正で設定された図解非表示を維持。投票先も引き続き非公開。
- pytest 234件とサブテスト7件、Ruff、JavaScript構文検査に合格。Chromeで320・390・1280pxの当日号または過去号を確認。図解表示は模擬データでも確認。独立レビューの重大指摘なし。送信と有料生成は模擬し、配信の手動起動・再送は行っていない。
- 次回の定時実行ではLINE結果・Web更新・図解を、日曜はコラム保存とLINE結果を確認する。Xの送信確認は不要。
- 復旧には変更前の `dd2c24a` と作業コピー内 `.backups/before-remove-x-dd2c24a/` を参照。必要な部分だけ戻し、配信記録と公開済み記事は維持する。変更全体の取り消しはX投稿も再開し得るため、再開の承認なしに行わない。

## 2026-12-16 09:30 JST　AIニュースTOP10の改善

- 12月10〜16日の朝刊を点検し、既報数値の再掲、更新と初公開、利用量と生産性、日本向け提供と日本語対応の混同を減らすため、選定後の原文照合と続報判定を追加。詳細は [README の照合と読者向けの追加欄](README.md#照合と読者向けの追加欄2026-12-16) を参照。
- `ai_client.py`、`curate_morning_brief.py`、`news_history.py`、`editorial_review.py`、`service_terms.py` が候補を処理。既存の生成呼び出しを使う。原文抜粋や追加の出力項目によるトークン差は未測定。照合後に0件なら保存・配信前に停止する。
- `build_pages.py`、`docs/index.html`、`docs/editorial.*`、`distribute_daily.py`、`line_notifier.py` で上位3件と1位の理由を表示。`daily_extras.py` の実習と比較表、`sister_signals.py`・`discussion.py` のコメント案内をWebに追加。12月16日の訂正（7fe7684）を維持し、最新JSONから共有用説明を再生成。次号のビルドで静的なテーマとコメントも更新する。既存の配信記録・公開JSON・時刻・ワークフローは変更なし。
- `generate_weekly_column.py` と `weekly_followup.py` に日曜の追跡欄を追加。`feedback_local.py` と `reader_feedback.py` は試験専用。依頼どおり集計先は非公開。公開環境に投票先・集計DB・新しい鍵を設定しない。
- 検証用コピーで pytest 244件とサブテスト7件、CI相当のRuff、JavaScript構文検査に合格。Chromeで320・390・1280px、見出し移動・保存・実習コピー、ローカル投票、公開用の投票非表示を確認。外部送信は模擬。独立レビューの重大指摘を修正し、回帰テストを追加。
- 次回は日次実行で掲載数・原文照合後の差し替え・LINE結果と使用量を確認し、日曜は追跡欄を確認する。実配信や再送による試験はしていない。
- 復旧時は作業コピーの `.backups/production-7fe7684/` を参照し、`feat: improve daily AI Top 10 editorial checks and reader tools` の変更を git revert する。日次更新と重なるHTMLは最新号の内容を維持して再生成し、配信済みデータを巻き戻さない。

## Batch 3（案7 X再設計・案8 導線仕上げ・案9 日曜AI通信簿・案10 姉妹連携）実装（2026-12-01）

- **変更点**:
  - **案7・案8（X 再設計＋PIL ブランド帯＋3チャネル循環導線）**: `distribute_daily.py`, `generators/infographic_maker.py`, `build_pages.py`, `docs/index.html`, `line_notifier.py`
    - `generators/infographic_maker.py`: `POST_SIZE (1600x900)` の下端に濃色 PIL ブランド帯（`#0F172A`・ASCII のみ `AI NEWS TOP 10`＋`{date} | tadfuji.github.io/ai-news-bot/`、Ubuntu/macOS フォント自動フォールバック）を `_add_panel_lighting()` の前に合成。
    - `distribute_daily.py`: `post_to_x_single` を保存したくなる冒頭フック＋`takeaway_type` 連動構成へ刷新し、リプライ欄に当日パーマリンク（`?json=YYYY-MM-DD.json`）と LINE 導線（`https://lin.ee/gTGnitS`）を案内。`post_to_x_thread` は 1ツイ目からリンクを完全除去し、270字途中切断ゼロの自動分割＋最終リプライのみに当日 URL・LINE 導線を配置。
  - **案9（日曜「今週のAI通信簿」＋LINE カード化＋日曜 X 非ブロッキング展開）**: `generate_weekly_column.py`, `.github/workflows/weekly_column.yml`, `requirements-weekly.txt`
    - 週刊コラムプロンプトを「今週のAI通信簿」形式（今週の総括・ベスト/ワースト動向・来週の注目点）へ刷新。
    - LINE 配信を 1通完結の Flex カード化（45KB 超は縮退、タイムアウト時は非再送、非タイムアウトエラー/構築失敗時は既存テキストへ自動フォールバック）。
    - `.github/workflows/weekly_column.yml` へ X 4シークレット、`.github/workflows/weekly_column.yml` 用 `requirements-weekly.txt` へ `tweepy` を追加し、日曜 3〜4連 X スレッド自動展開を追加（X 鍵未設定・失敗時は警告のみで全体配信を止めない非ブロッキング設計）。
  - **案10（姉妹媒体連携・完全疎結合）**: 新規 `sister_signals.py`, `curate_morning_brief.py`, `build_pages.py`, `docs/index.html`, `line_notifier.py`
    - 追加シークレット不要な公開情報源（`https://note.com/fujikawa/rss`・公開 note v3 API・`TadFuji/reddit-note-drop` 補助参照、2MB 受信上限・各5秒/全体10秒タイムアウト、失敗時は空返却）から Hacker News / Reddit 日本語解説の注目話題を取得。
    - URL 完全一致またはトークン3語以上＋具体語1語以上一致で `community_signal` バッジを付与し、朝刊トップに姉妹 note 送客枠 `sister_links` を掲載（`esc()` / `safeUrl()` / `_safe_http_url()` で安全出力）。
- **バックアップ**: `.backups/2026-12-01_phase_c_pre_edit/`（全10案はフェーズA `5b4ed38` → 案4+B `4bc79a2` → Batch 3 の 3コミット構成）
- **検証結果**: `pytest` 220 passed + 7 subtests、`ruff check . --select E9,F63,F7,F82` exit 0、`git diff --check` exit 0、Python 3.11.15 `ast.parse` 0エラー、Claude Sonnet 5.5 独立検証OK（技術的高・中指摘なし）。
- **未完了・次の手順**:
  - **`git push` 前に藤川さんの明示承認が必要な2点**:
    1. **案4**: `ai_client.py` / `curate_morning_brief.py` における読者像変更（`CLAUDE.md` 方針）。
    2. **案9**: `.github/workflows/weekly_column.yml` への X 4シークレット追加＋`requirements-weekly.txt` への `tweepy` 追加による日曜 X 新規投稿の開始（`CLAUDE.md` 方針）。
  - **push 後の確認事項**: 日次 `usage/` 費用（フェーズA+B合算で月約700〜900円見込み）、LINE Flex 実着信、姉妹バッジ的中率、日曜「今週のAI通信簿」の LINE Flex・X スレッド実投稿を確認する。
- **元に戻す方法**: `git revert <今回のcommit SHA>`（全10案を戻す場合は `4bc79a2`・`5b4ed38` も順に revert）。

## 案4＋フェーズB（案5 Web刷新・案6 LINEカード化）実装（2026-12-01）

- **変更点**:
  - **案4（読者配分＋今日試せる一手＋専門用語補足）**: `ai_client.py`, `curate_morning_brief.py`
    - 読者像を「AI に興味がある幅広い読者（実務活用・開発・個人利用）」へ拡張（Jev 撤回教訓の厳格 AI 限定フィルタは維持）。
    - 10本のソフト配分ガイドライン（最新モデル・技術 / 実用・OSS / ビジネス・市場 / リスク・規制 / 日中AI）、`takeaway_type`（`try_prompt` / `benchmark_or_cost` / `watch_point`）別の具体的な `action_item`、平易な1行用語補足 `jargon_note` を導入。
  - **案5（新聞1面型の階層編集＋Web 30秒スキャン刷新）**: `curate_morning_brief.py`, `build_pages.py`, `docs/index.html`, `docs/archive.html`, `docs/column.html`
    - 編集階層 `tier`（`lead` / `standard` / `quick`）と `lead` 専用の深掘り背景 `deep_context` を追加。
    - Web ポータル（`docs/index.html`）にコンパクト（30秒スキャン10行一覧）／フル切替、`has_infographic` 制御による図解パネル表示（`ogp_latest.jpg`）、`#rank-N` アンカー・「あとで読む」ブックマーク（`localStorage`）・1タップ共有（X / LINE / URLコピー）、`?json=` 404 時の準備中バナーを追加。
    - `build_pages.py` で `archive.json` に `theme`・軽量見出し配列を追加し、`docs/archive.html` にリアルタイム全文検索を実装。`docs/column.html` は `esc()` 後の限定安全 Markdown 整形へ刷新。3ページ共通ナビへ統一し更新停止の `global.html` をナビから除外。
  - **案6（LINE 1通完結 Flex Carousel 朝刊＋同僚シェア）**: `line_notifier.py`, `distribute_daily.py`
    - LINE 配信を 1通完結の 8バブル `FlexCarousel`（表紙＋Top1〜5カード＋6〜10位一覧＋Web全文＆同僚シェア）へ刷新。
    - 45KB 超の段階縮退、タイムアウト時の非再送（二重配信防止）、非タイムアウト API エラー・構築失敗時の既存テキスト自動フォールバックを実装。
- **バックアップ**: `.backups/2026-12-01_phase_b_pre_edit/`
- **検証結果**: `pytest` 191 passed + 7 subtests、`ruff check . --select E9,F63,F7,F82` exit 0、Python 3.11.15 `ast.parse` 0エラー、Claude Sonnet 5.5 独立検証OK（技術的高・中指摘なし）。
- **未完了・次の手順**:
  - **`git push` 前に `ai_client.py` / `curate_morning_brief.py` の読者像変更（`CLAUDE.md` 方針）について藤川さんの明示承認を得る**。
  - push 後の初回本番実行で `usage/`（フェーズA+B合算で月約700〜900円見込み）および LINE Flex 実着信・Web 実表示を確認する。
- **元に戻す方法**: `git revert <今回のcommit SHA>`（フェーズAごと戻す場合は `5b4ed38` も revert）。

## フェーズA土台刷新（2026-12-01）

- **変更点**:
  - **案1（Tier ソーシング＋2段階厳選の復活）**: `config.py`, `collect_rss_gemini.py`, `ai_client.py`
    - 58媒体を 3層 Tier（T1: 公式ラボ・一次研究 15件 / T2: 深掘り技術・生産性公式・中国AI 22件 / T3: 一般テック・国内一般 21件）に分類し、`TIER_MIN_QUOTAS = {1: 12, 2: 18, 3: 15}`・`MAX_PER_SOURCE_IN_POOL = 5` で 55件（`STAGE1_MAX_ARTICLES = 55`）を抽出。
    - Stage 1 出力上限を `STAGE1_OUTPUT_MAX_ARTICLES = 35` とし、Stage 1（35件）→ Stage 2（10件）の2段階ファネルを復活。Stage 2 の `rebalance_by_source` は `max_per_source=2`（不足時は件数優先で `overflow` を戻して補完）。
  - **案2（過去7日記憶＋日跨ぎ類似照合＋続報リンク）**: `dedup.py`, `curate_morning_brief.py`
    - `get_recent_brief_articles(days=7)` で過去7日分の `docs/YYYY-MM-DD.json` を読み込み、`annotate_past_overlaps()` で日跨ぎの類似記事へ `_past_match` を付与（即削除せず新進展のみ続報採用）。
    - `follow_up_of` は `_is_follow_up_grounded()` で実在する過去日付・過去タイトル／`_past_match` の根拠がある場合のみ採用を許可。
  - **案3（確度ラベル＋一次情報リンク＋表データ抽出）**: `article_extractor.py`, `curate_morning_brief.py`, `build_pages.py`, `docs/index.html`
    - `article_extractor.py` で `include_tables=True` を有効化し、本文・HTML から arXiv / GitHub / 公式ブログ等の一次情報URL（`primary_urls`）を抽出。`enrich_with_full_text(..., top_n=30)` へ拡大。
    - `evidence_level` は 4値（`"公式発表"` / `"実測・論文"` / `"報道"` / `"未検証の主張"`）に限定し、未評価・フォールバック時は空欄（`""`）。`primary_url` は候補集合＋`primary_urls` ホワイトリスト照合を強制。
    - `build_pages.py`（プリレンダ）・`docs/index.html`（クライアント描画）で新フィールドを安全に表示（`esc()` / `safeUrl()` / `html.escape` / `_safe_http_url` 維持、旧 JSON 互換・文言は `📄 公式・関連リンク` に統一）。
- **バックアップ**:
  - 同期前ローカル変更・秘密・DB等: `.backups/2026-12-01_phase_a_sync/` および `stash@{0}: On main: pre-phase-a-pull-2026-12-01`
  - pull 後編集前ソース: `.backups/2026-12-01_phase_a_pre_edit/`
- **検証結果**: `pytest tests/ -q`、`ruff check . --select E9,F63,F7,F82`、`git diff --check`、Python 3.11 `ast.parse` を通過（テスト件数・詳細は直下ログおよび最新コミット参照）。
- **未完了・次の手順**: push 後の初回本番実行で `usage/` の出力トークン・費用（月約570円 → 700〜850円見込み、超過時は `STAGE1_OUTPUT_MAX_ARTICLES` を 25 へ調整）と収集所要時間（20分予算内）を確認する。
- **元に戻す方法**: `git revert <commit>`（または `.backups/2026-12-01_phase_a_pre_edit/` から復元）。

## Flex 再試行強化・画像 thinking minimal・CI 無駄実行削減（2026-11-27）

- **変更点**:
  - `ai_client.py`, `curate_morning_brief.py`, `generate_weekly_column.py`: 一時的な `503` 1回で即 Standard（2倍単価）へ落ちないよう、Flex を最大 2 回試行してから Standard フォールバック（計4試行、週刊コラムも Flex 2回 + Standard 2回）へ強化。
  - `generators/infographic_maker.py`: `thinking_config=types.ThinkingConfig(thinking_level="minimal")` を追加（10件の見出し品質維持のため `2K` は維持）。
  - `.github/workflows/lint.yml`, `.github/workflows/tests.yml`: 毎朝の `automation/requests/*.json` や `docs/` / `usage/` / `health/` のみの push で `Linting` と `Tests` が重複発火しないよう `paths-ignore` を追加（`pull_request` は全対象のまま）。
  - `tests/test_flex_inference.py`: 2回 Flex 試行＋Standard フォールバックおよび `infographic_maker` `thinking_level="minimal"` のテストを更新・追加。
- **元に戻す方法**: 該当コミットを `git revert <commit>` して `origin/main` へ push。

## 思考レベル LOW への最適化と usage_meter.py 同期（2026-11-24）

- **変更点**:
  - `config.py`: `GEMINI_THINKING_LEVEL` 既定値を `"MEDIUM"` → `"LOW"` へ変更（`gemini-4-hydrogen` と `gemini-nano-banana-2.1` 2K インフォグラフィック設定は維持）。
  - `usage_meter.py`: `Hacker-News` / `reddit-daily` と同一版（解像度別画像単価 `IMAGE_SIZE_PRICES` 対応）に同期。
  - `tests/test_flex_inference.py`, `CLAUDE.md`, `README.md`: `LOW` 設定に合わせてテスト期待値・仕様記述を更新。
- **元に戻す方法**: 該当コミットを `git revert <commit>` して `origin/main` へ push（環境変数 `GEMINI_THINKING_LEVEL=MEDIUM` でも即時戻せる）。

## Flex 推論（50%割引・Standard 自動退避付き）と思考レベル MEDIUM の導入（2026-11-16）

- **変更点**:
  - `config.py`: `GEMINI_THINKING_LEVEL`（既定 `"MEDIUM"`）、`GEMINI_SERVICE_TIER`（既定 `"flex"`）、`GEMINI_FLEX_TIMEOUT_MS`（既定 `180000`）を追加。
  - `ai_client.py`, `curate_morning_brief.py`, `generate_weekly_column.py`: 共通ヘルパー（`should_use_flex_attempt`, `build_gemini_text_config`, `is_fatal_key_error`）により、初回試行は Flex 推論＋`thinking_level="MEDIUM"` で呼び出し、遅延・503 等で失敗した場合は即座に通常モード（Standard）へフォールバックする（API キーエラー時は従来通り即中止）。週刊コラムも Flex 失敗時の Standard リトライを1回追加。
  - `usage_meter.py`: `service_tier="flex"` 呼び出しを 50% 割引（`FLEX_DISCOUNT=0.5`）で計算するよう更新（`PRICES_CHECKED = "2026-11-16"`）。
  - `tests/test_flex_inference.py`, `CLAUDE.md`: オフラインテスト 5 件を追加し、仕様を反映。
- **検証結果**: `pytest tests/ -q`、`python -m unittest discover -s tests`、`ruff check . --select E9,F63,F7,F82`、`git diff --check` がすべて exit 0。
- **元に戻す方法**: 該当コミットを `git revert <commit>` して `origin/main` へ push（環境変数 `GEMINI_SERVICE_TIER=standard` でも無効化可）。

## 読めない RSS フィードの修正・整理（2026-11-15）

- **確認日時**: 2026-11-15 09:00 JST
- **変更点**:
  - `config.py` の `RSS_FEEDS` を 66 件から 58 件へ更新（読めないフィード 14 件の修正・整理）。
    - URL 更新（4件）:
      - `Anthropic News`: 公式 RSS 不在のためコミュニティ保守ミラー（`https://raw.githubusercontent.com/Olshansk/rss-feeds/main/feeds/feed_anthropic_news.xml`）を使用
      - `Stability AI Blog`: URL を `https://stability.ai/news-updates?format=rss` へ更新
      - `Decrypt AI`: URL を `https://decrypt.co/feed?category=ai` へ更新
      - `Import AI`: Substack が GitHub Actions IP を 403 拒否するため著者の公式 WordPress サイト（`https://jack-clark.net/feed/`）へ切替
    - 公式代替へ切替（2件）:
      - `Microsoft AI Blog` → `name`: `Microsoft Blog`, `url`: `https://blogs.microsoft.com/feed/`（旧 AI ブログが 410 終了、移転先 Source AI トピックフィードは 10/21 で更新停止のため公式メインブログへ切替）
      - `Meta AI Blog` → `name`: `Meta Engineering`, `url`: `https://engineering.fb.com/feed/`（`ai.meta.com` に公式 RSS 無しのため Meta 公式技術ブログへ切替）
    - 削除（8件）: 公式 RSS 廃止・非公開化・ボット遮断・非AI記事占有のため除外（`VentureBeat AI`, `Forbes AI`, `Ledge.ai`, `AI Shift Blog`, `Reuters Technology`, `The Next Web AI`〔AI カテゴリ別 RSS 廃止に加え、全体フィード切替は非 AI 記事による上位 30 件枠占有が確認されたため〕, `ERNIE Blog (Baidu)`, `Midjourney Updates`）
  - ドキュメント内のフィード件数（66 → 58）を更新: `CLAUDE.md`, `README.md`, `README_EN.md`, `docs/ARCHITECTURE.md`
  - テスト追加: `tests/test_feed_health.py` に `config.RSS_FEEDS` の整合性テスト（非空・URL形式・重複なし・件数整合）を追加
- **根拠ファイル**: `health/feeds-2026-11-11.json` 〜 `health/feeds-2026-11-15.json`、`config.py`
- **検証結果**:
  - 実機 RSS 取得検証: 変更・切替した 6 フィードすべて `status == "ok"` かつ `len(articles) > 0` を確認（Anthropic News: 288件, Microsoft Blog: 10件, Meta Engineering: 9件, Stability AI Blog: 20件, Decrypt AI: 40件, Import AI: 10件）。全 58 フィード中 56 件が `ok`、2 件が一時的なエントリなし（`empty`）でエラー/遮断なしを確認
  - 自動テスト: `pytest tests/`（129 passed）、`unittest discover -s tests`（7 passed）、`ruff check`、`git diff --check` がすべて exit 0
- **未完了・次の手順**: 2026-11-16 朝の GitHub Actions で `health/feeds-2026-11-16.json` の全 58 件、特に GitHub Actions 上の `Import AI` / `Anthropic News` を含む読み取り結果を確認すること
- **元に戻す方法**: 該当コミットを `git revert` して `origin/main` へ push

## 既定モデルを gemini-4-hydrogen へ変更（2026-11-13）

- **変更点**: 藤川さんの指示により、`config.py` の `GEMINI_MODEL` を `"gemini-3.8-flash"` から `"gemini-4-hydrogen"` へ変更。あわせて `ai_client.py`（実行ログ表示）、`collect_rss_gemini.py`（Markdown フッター）、`usage_meter.py`（`PRICES` に `"gemini-4-hydrogen": (1.50, 7.50)` を追加、`PRICES_CHECKED = "2026-11-13"`）、`CLAUDE.md`、`README.md`、`README_EN.md`、`docs/ARCHITECTURE.md`、`.github/ISSUE_TEMPLATE/bug_report.md` を更新。
- **検証結果**: `pytest tests/`（128 passed）、`unittest discover -s tests`（7 passed）、`ruff check`、`git diff --check` がすべて exit 0。
- **未完了・次の手順**: 明朝（2026-11-14）07:07 JST の GitHub Actions 本番実行で `gemini-4-hydrogen` によるキュレーション・配信結果と `usage/` 記録を確認する。
- **元に戻す方法**: 該当コミットを `git revert` して `origin/main` へ push する。

## フィードの読み取り結果の記録（2026-11-10）

- `rss_client.py` が各フィードを `ok`（読めた）・`empty`（読めたが 0 件）・`failed`（HTTP エラー・通信エラー・フィードでないページ）に分け、`health/feeds-YYYY-MM-DD.json`（JST、同じ日の後の実行で置き換え）に保存する。各フィードに連続失敗日数 `failed_streak` を付ける（前日のファイルから数え、記録の無い日があれば 1 から）。保存は GitHub Actions 上だけ（手元で動かしても `health/` を作らない）。ワークフロー最後の自動コミットで main に入る。集める記事は変えていない。理由：feedparser は 404 などで例外を出さず空の結果を返すため、壊れたフィードが「0 件」と区別できなかった。
- 11/10 に手元から 66 本を読んだ結果：failed 12（Anthropic News・Meta AI Blog・Microsoft AI Blog ほか 404/410/429/非フィード）、empty 3（ArXiv AI・ArXiv ML・Microsoft 365 Copilot Blog）。GitHub の実行環境からの結果は未確認（次の朝の `health/` で分かる）。
- 8:10 のクラウドの点検（`../news-clock/cloud-check-prompt.md`）がこのファイルを読み、`failed_streak` がちょうど 3 のフィード、月曜は 3 以上のもの全部、3 分の 1 以上が失敗した日、記録が 3 日続けて無い日だけ藤川さんにメールで知らせる。Fable 5.2 の独立検証（高 0・中 3・低多数）を反映済み。未対応：3 分の 1 以上の条件は続く限り毎日知らせる（Actions 側の実績を数日見て調整）。フィードの URL の修正・差し替えは点検では行わない（藤川さんの判断）。
- テスト：`tests/test_feed_health.py`。元に戻す方法：該当コミットを `git revert`。

## 再開時の注意と未確認

- 10/7のrequestと同じ `head_sha` のpush runが成功したことは確認済み（確認主体と根拠は運用README）。この文書更新ではLINE/Xの実着信を再確認していない。run成功・公開JSON・配信開始記録を各チャネルの成功証明として使わない。
- 当日docsがある日は非強制実行をskip。docsなしで `automation/delivery-state/YYYY-MM-DD.json` がある日はrun/attemptとSNSログを確認して判断を待つ。時間窓は07:00〜21:59 JST。`force_redeliver` は時間窓と記録のガードを迂回して全チャネルを再送し得るため自動で使わない。記録を削除して再送しない。
- SNS直前に開始記録をmainへpushする実装を維持する。`DELIVERY_GUARD=1`、checkoutの `ref: main`、concurrency、最後の `if: always()` 保存を外さない。ローカルの配信スクリプト直接実行は本番SNSへ送信し得る。
- 当時のCloud Run移行は準備段階（別プロジェクトの `cloud-run-migration/handoff.md` を参照）。当時は本番移管・VPS解約ともに未実施。VPS起動cron2行の無効化は10/1の切替記録で、VPSの現在の状態は今回再確認していない。

## 今回の引き継ぎ整備（2026-10-07）

Claude/Geminiの入口と既存READMEをこのhandoff・運用READMEへつなぎ、CLAUDEの古いVPS起動/欠配案内と「永続層はdocsのみ」を更新した。プログラム・workflow・秘密・公開記事・配信状態は変更していない。リンクと差分を読み戻して確認。2026-10-12にこの文書更新をcommitし、10/10の上流変更（RECOVERY_HANDOFF.md・collection_runner.py ほか）とmergeしてorigin/mainへpushした（CLAUDE.mdの衝突は両方の記述を残して解消）。

確認日時は2026-10-07 09:42 JST。追加リンクの存在とプログラム/workflowのハッシュ不変を確認済み。変更前文書は `.backups/20261007-handoff-docs-0939/` に保存してあり、文書だけを戻す場合も後続編集との比較後に対象ファイルを個別に復元する。

次の担当者は自分の変更に合わせてこの節を更新する。Cloud RunやVPSの続きは上記の移行準備資料を読み、現在の本番処理を移管済みと扱わない。
