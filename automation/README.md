# AIニュース朝刊の起動・監視・復旧

外部の時刻係 `news-clock` が毎日07:07（日本時間）以降、5分ごとに確認します。通常は07:10頃に起動依頼を登録し、GitHub Actions が収集・編集・LINE送信・Web版の保存を順に行います。07:37は予備の起動予定です。配信完了の時刻は処理時間によって変わります。

**LINEの送信結果とWeb版の公開状況を個別に確認してください。** 保存だけに失敗した場合、朝刊を再実行すると二重送信のおそれがあります。[朝刊の実行一覧](https://github.com/TadFuji/ai-news-bot/actions/workflows/daily_rss_gemini.yml)と[公開サイト](https://tadfuji.github.io/ai-news-bot/)を照合し、下記の復旧手順に進みます。

他のLLM・保守担当への引継ぎ: [RECOVERY_HANDOFF.md](RECOVERY_HANDOFF.md)（適用済みSHA、調査証拠、テスト、安全契約、制約、ロールバック）。

## 2026-12-19　LINE送信後にWeb版の保存が失敗したとき

`daily_rss_gemini.yml` は配信処理の終了後、`automation/save_brief.py` で当日号の公開ファイルを作業ディレクトリの外に退避してから、変更を1回コミットする。保存時の通信は最大3回、再試行前に5秒、15秒待つ。毎回まず main を取得し、反映済みなら終了。独立した更新だけを rebase で取り込み、競合時は停止する。最後の応答が不明な場合はもう一度読み取りだけを行う。収集・生成・LINE送信は繰り返さない。

1. Actions の対象日と実行番号、LINEの送信結果、main の `automation/delivery-state/YYYY-MM-DD.json` と `docs/YYYY-MM-DD.json`、公開URLを照合する。開始記録だけでは送信成功を断定できない。main に当日号があれば Pages の反映状況を確認する。
2. 保存が失敗し、当日号を退避できていれば、Actions の Artifacts から `morning-brief-日付-実行番号-試行番号` を7日以内に取得する。公開用ファイルのみで、配信記録・利用量・収集ログは含まない。ジョブの強制終了やアップロード障害時は残らないことがある。
3. 最新の main を基に、当日JSONの年月日・件数・順位をLINEと照合する。画像は当日号と対応するものだけを使う。過去号と新しい変更を保ち、必要な公開ファイルだけを `docs/` に反映する。後続号がある場合は latest や索引を古い版で上書きしない。公開後、LINEの日付別URLと順位リンクで確認する。
4. 退避がない場合は送信済みの内容から復元できる範囲を確認し、不明点は担当者に報告する。再送、ジョブ全体の再実行、配信開始記録の削除、強制pushは行わない。

## 2026-10-10: 収集異常からの回復

主run内の収集は独立Pythonで最大2試行、各600秒。native abort・非ゼロ終了・timeoutは収集だけをやり直し、朝刊全体/LINEはやり直さない。各試行の前後にJST日付と当日のdocs/開始記録を確認する。候補が残っていれば既存の選定へ進み、候補0件はexit 1。候補JSONはatomic replace。timeoutは子孫を含むprocess groupを停止する。追加生成費用が発生する可能性があり、収集予算（計約20分）によりGemini内部のtimeout/retryより先に停止する場合がある。

`-u -X faulthandler` により次の失敗時は最後の処理とPythonスタックを確認できる。core dumpは秘密を含み得るため保存しない。収集子の使用量は自身がflushし、強制終了までの未flush分は欠ける可能性がある。GitHubの予備scheduleには依然として遅延/欠落があり、時刻保証ではない。根因の判明度・復旧方法は `HISTORY.md` の2026-10-10項を参照。

## 起動と監視の分担

対象は `TadFuji/ai-news-bot` の `main` と [daily_rss_gemini.yml](../.github/workflows/daily_rss_gemini.yml) です。独立した収集ワークフローは手動専用です。

`news-clock` は当日の起動依頼と公開JSONがともにないことを確認して依頼を登録します。07:45以降も当日号がなく、実行中の処理もないと確認できた場合は異常を通知します。AIニュースの配信を自動でやり直すことはありません。

当日号や配信開始記録に基づく実行可否は [daily_gate.py](daily_gate.py) が判定し、送信前に [delivery_guard.py](delivery_guard.py) が開始記録を保存します。応答不明なら、同じ依頼ファイル・コミット・実行記録を確認します。開始記録がある日は、そこに記載された実行番号・試行番号のLINEログを先に調べます。

## 2026-10-07の旧起動方式の記録

ユーザー相談の親スレッドが接続済みGitHubの読取で、以下の一致とsuccessを確認した。この文書編集担当が本番を再実行したものではない。

- request commit: [98dee82272106e4d4eb0543b77cf95cbef48ab0f](https://github.com/TadFuji/ai-news-bot/commit/98dee82272106e4d4eb0543b77cf95cbef48ab0f)
- 実行: [37538737603](https://github.com/TadFuji/ai-news-bot/actions/runs/37538737603)、event=`push`、`head_sha` が上記commitと一致、conclusion=`success`。
- commit title: `Daily request 2026-10-07 by dot`。GitHub actorは `TadFuji`。OpenAI dotへの帰属はユーザー確認済みの運用情報によるもので、actor名だけからは推定しない。

当時確認したのは起動依頼と実行結果です。LINEの実着信は確認していません。Cloud Runへの移行準備に関する当時の資料は別プロジェクトで管理しています。

作業者は [AGENTS.md](../AGENTS.md) に従い毎回 [handoff.md](../handoff.md) を更新する。起動の正本はこの文書、入口判定は [daily_gate.py](daily_gate.py)、送信前記録は [delivery_guard.py](delivery_guard.py)、呼出し順は [curate_morning_brief.py](../curate_morning_brief.py)、配線は [daily_rss_gemini.yml](../.github/workflows/daily_rss_gemini.yml)。

## 起動契約

Contents API の create_file で **新規ファイル1件だけ** mainへ追加する。更新・削除・コード変更と混ぜたpushは拒否。commit messageに `[skip ci]` / `[skip actions]` を含めない。

- 日次path: `automation/requests/YYYY-MM-DD.json`
- 日次content: `{"version":1,"date":"YYYY-MM-DD","mode":"daily"}`
- 日次commit title: `Daily request YYYY-MM-DD by news-clock`（運用上の表記。実装の受理判定はpath・JSON・push差分による）。
- no-op path: `automation/tests/YYYY-MM-DD-<test_id>.json`
- no-op content: `{"version":1,"date":"YYYY-MM-DD","mode":"noop","test_id":"<test_id>"}`
- 日付は **Asia/Tokyo の当日**。古い日付の遅延起動は拒否。`test_id` は英小文字/数字で始まり、英小文字/数字/ハイフンのみ、1〜40文字。
- JSONは上記キーのみ、最大1024 bytes。重複キー、未知のmode、任意force入力、日付/path不一致を拒否。
- 信号の内容はpush eventのcommit SHAから読み、当日成果物は最新mainで確認。競合したpush/schedule/dispatchは既存concurrencyで直列化。

no-opはcheckoutと入口検証だけ。依存導入・API生成・LINE配信・結果commit/pushを全て省く。no-op用ファイルの新規commit自体は残る。

日次信号は一日1つ。create_fileの応答が不明なら同じpathのfile/commit/runを読む。別名のdaily信号や更新、無条件rerunで再送しない。既存fileがあることは成功の証明ではない。

## 完了確認

1. create_fileが返したcommit SHAと同じ `head_sha`、event=`push`、workflow=`daily_rss_gemini.yml` のrunを探す。見つからない場合は未確認。これだけでは生成/配信成功とはしない。
2. runのstatus/conclusionとjobのstepsを見る。入口だけ成功で後続がskippedならno-op/既に生成済み。run全体の緑だけで新規成果物の完成とは判定しない。
3. `main` の当日分 `docs/YYYY-MM-DD.json`、`Run Stage 2: Curate + Distribute` と `Save morning brief to main` の結果、Pagesの公開内容を確認する。
4. AIの公開JSONはLINE実着信の証明ではない。LINEの送信結果はStage2ログで確認。LINEの送信失敗やGeminiのフォールバック時は、Web更新を試みた後にrunが失敗する。LINE送信を含むrunの全件rerunは自動で行わない。

## 同日ガードと失敗時の判断

Hacker Newsの復旧手順は別プロジェクトの運用READMEで管理する。

AI: 当日docsの存在を従来どおり保護。非強制実行は7時前・22時以降に開始しない。LINE直前に `automation/delivery-state/YYYY-MM-DD.json`（date/state/run_id/run_attemptのみ）を **mainへpushしてから** LINE APIを呼ぶ。git操作の失敗・応答不明なら送信に進まない。開始記録だけ残る日は自動入口を赤で止める。

- docsがある: 自動再配信しない。LINE欠配が疑われるときも、全体を再送せずLINE送信ログを確認。
- docsなし・開始記録あり: 記録のrun_idとrun_attemptを調べる。送信成功/開始後の中断/成否不明は人の判断を待つ。
- docsなし・開始記録なし: Stage2が送信境界へ到達していないことをsteps/logsでも確認してから、非強制のdispatchで当日を回復できる。dispatchも同じガードを通る。
- 開始記録のpush失敗: 送信前停止をログで確認。最終always保存によりローカルの開始記録が後からpushされる場合もあるので、main上の状態を改めて確認する。
- AIの手動 `force_redeliver=true` は従来どおり明示操作として残す。当日docs・開始記録・時間窓のガードを迂回し、既存の開始記録を上書きしてLINEを二重送信し得る。送信境界後のrunを自動force/rerunせず、request・docs・開始記録を削除して回復しない。新しい秘密や権限は不要。

開始記録は再送を安全側へ止めるための記録で、LINE APIとの原子的なトランザクションではない。送信結果が不明な場合は、開始記録を残して自動再送を止める。

## バックアップと復旧

以下は2026-10-01の切替時に記録した復旧案。現在のVPS/他cron/定時タスクの状態を確認せず実行しない。本日の文書整備でSSH・cron変更・復旧は行っていない。

実装前main: `2e7c1a08c7fe124b2c7533b22959708b30053e57`。変更前workflow/編集対象はHNの `test-output/trigger-cutover-backup-20261001/`、AIの `.backups/20261001-push-trigger/` に退避済み（非コミット）。10/1の切替作業では既存のHN `handoff.md` を変更しなかった。

VPS既存crontabは `/root/trigger-cutover-backups/20261001/crontab.before`。SHA256: `82c142a6bdd0d5a51f65d0726431fc6e80184e1c3be809edf0e00554e23e6ac9`。`.env` や認証値をコピーしていない。起動スクリプトは変更しないためハッシュだけ記録: HN `a0ebd9a0c8a708ad7d48b8237bd88ba4cd0e9ca38668303448419b1005ecdf17`、AI `4186cf03f631c91ad9d4d86450b7add36bfdec2a25a3d229c1f1a259a28ec58d`。

切替後の復旧は、クラウド定時2タスクを一時停止し、**他cronに後日の変更がないことを確認した場合だけ** `ssh openclaw 'crontab /root/trigger-cutover-backups/20261001/crontab.before'`。他cronに変更があれば該当2行だけ戻す。復旧行は `0 6 * * * /root/hn-trigger/run.sh` と `7 7 * * * /root/ai-news-trigger/run.sh`。2026-10-01にこの2行だけ無効化した。他の11行はbyte単位で維持。

コード復旧は当該実装commitを `git revert <implementation-commit>` してpush（force/resetはしない）。後日作られたrequest・docs・開始記録・記事を巻き戻さない。VPS停止中に入口をrevertすると定時起動が失われるため、先にVPSの該当行を復旧する。


## 切替実証

- 直前backup: `/root/trigger-cutover-backups/20261001/crontab.before-cutover`（0600）。SHA256 `82c142a6bdd0d5a51f65d0726431fc6e80184e1c3be809edf0e00554e23e6ac9`。
- 切替後crontab SHA256 `3c11e5292aa77902adf7f802c92bcdfb141e00f4c664909a48e08795868dbe33`。
- 変更は次の2行の先頭prefixのみ。

```cron
# cloud-daily-trigger disabled 2026-10-01 | 7 7 * * * /root/ai-news-trigger/run.sh
# cloud-daily-trigger disabled 2026-10-01 | 0 6 * * * /root/hn-trigger/run.sh
```

他者が後日変更したcronを守る復旧は、クラウド2タスクを停止した上で、次の2行だけ元へ戻す（秘密値は表示しない）。

```sh
ssh openclaw 'python3 -' <<'PYRESTORE'
import subprocess
prefix = b'# cloud-daily-trigger disabled 2026-10-01 | '
targets = {b'0 6 * * * /root/hn-trigger/run.sh', b'7 7 * * * /root/ai-news-trigger/run.sh'}
before = subprocess.check_output(['crontab', '-l'])
lines = before.splitlines(keepends=True)
assert all(sum(line.rstrip(b'\r\n') == prefix + target for line in lines) == 1 for target in targets)
assert not any(line.rstrip(b'\r\n') in targets for line in lines)
after = b''.join(line[len(prefix):] if line.rstrip(b'\r\n') in {prefix + target for target in targets} else line for line in lines)
assert subprocess.check_output(['crontab', '-l']) == before
subprocess.run(['crontab', '-'], input=after, check=True)
assert subprocess.check_output(['crontab', '-l']) == after
print('Restored only the two daily trigger lines.')
PYRESTORE
```

子CLI/親connectorのno-opは両repo成功、生成/SNS/結果commitステップ全skipped。AIは既存設定でTests/LintとPages再デプロイがpushに反応するため、CI/デプロイ消費はある。記事/SNSの新規配信はなく、実装前との差分でHN output/usage/healthとAI docs/usageが不変。次の本番日次における実生成/実SNSはこの検証では実行していない。

