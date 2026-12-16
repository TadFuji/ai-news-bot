"""Connect two published examples along a concrete task, never just a company name."""
import re
from datetime import date

from news_history import title, summary
from reader_ranking import reference, references

# The same narrow theme must be evidenced by both pieces. Each angle is a
# decision to investigate, not a finding about all users or an untested product.
TOPICS = [
    (r"引き継[ぎぐい]|共有作業記録|作業履歴の共有|文脈の引き継",
     "別のAIに仕事を渡すとき、何を残すか",
     "引き継ぎの質は、次の担当が同じ案をもう一度検討せずに済むかで確かめられます。決定事項と一緒に、見送った案とその理由も残してみましょう。"),
    (r"議事録|会議.{0,6}文字起こし|会議.{0,6}書き起こし",
     "議事録づくりの時間をどこで測るか",
     "会議終了から担当者が期限を確認するまでを測ると、書き起こし後の確認作業も比較できます。担当者の取り違えも数えておきたいところです。"),
    (r"利用量.{0,12}生産性|生産性.{0,10}調査|出力トークン数|導入効果の測定|作業時間を測定",
     "AIを使った量と仕事の成果をどう測るか",
     "同じ仕事を終えるまでの時間と差し戻し回数を、利用量と並べてみましょう。文章の量が増えたときに、読み直す負担がどう変わったかも追えます。"),
    (r"コードレビュー|プルリクエスト.{0,8}レビュー",
     "AIのコードレビューで見るべき数字",
     "指摘件数と一緒に、採用した修正の数と人が確認した時間も記録すると、レビューの負担を比較できます。"),
    (r"同時通訳|リアルタイム翻訳|音声翻訳",
     "会話を翻訳するときに確かめたいこと",
     "速さを比べるなら、聞き返しも含めて用件が伝わるまでを測りたいところです。架空の予約変更を題材に、時刻と人数が正しく残るかを試せます。"),
    (r"動画編集|字幕の自動|タイムライン.{0,8}編集",
     "動画は初稿のあとにどれだけ直せるか",
     "同じ素材で字幕を一か所だけ直し、ほかの場面まで作り直す必要があるかを確かめると、日々の編集に向く道具を選べます。"),
    (r"PC操作|デスクトップ操作|パソコン操作|Mac.{0,8}を操作|コンピュータ操作",
     "パソコンの操作をどこまで任せるか",
     "操作範囲を広げる前に、下書きと実行の境目を決めておきたいところです。例えば、宛先の準備までを任せ、送信の判断は手元に残せます。"),
    (r"API料金|推論コスト|トークン単価|APIコスト|タスク単価",
     "AIの料金は仕事一件あたりで比べる",
     "同じ仕事を終えるまでの呼び出し回数とやり直しを合計すれば、単価表だけでは見えない費用を比較できます。"),
    (r"端末内で.{0,8}処理|ローカルLLM|オンデバイスAI|ローカル推論",
     "手元の端末でAIを動かすときの判断軸",
     "普段の文書の長さで、最初の応答までの時間と処理中のメモリ使用量を比べてみましょう。ほかの作業を続けられるかも実用性の一部です。"),
    (r"画像生成.{0,8}編集|画像編集|生成画像の修正",
     "画像制作でこだわりたい修正のしやすさ",
     "最初の一枚に加えて、文字や色だけを変えたときに、残したい構図まで変わらないかも比較のポイントです。"),
]


def add_perspective(rows, archive, today):
    """One editorial angle per issue. Use the real prior date and title, locally."""
    for a in rows:
        a.pop("perspective", None)
    previous = []
    for p in archive or ():
        try:
            age = (today - date.fromisoformat(p.get("date", ""))).days
        except (TypeError, ValueError):
            continue
        if (1 <= age <= 30 and p.get("evidence_level") != "未検証の主張"
                and title(p) and reference(p.get("url"))):
            previous.append((age, p))
    choices = []
    recent = {p.get("angle") for age, p in previous if age <= 7}
    for rank, a in enumerate(rows):
        if a.get("evidence_level") == "未検証の主張" or not reference(a.get("url")):
            continue
        for n, (pattern, angle, body) in enumerate(TOPICS):
            if angle in recent or not re.search(pattern, title(a) + " " + summary(a), re.I):
                continue
            for age, p in previous:
                if (title(p) == title(a) or references(a) & references(p)
                        or not re.search(pattern, title(p) + " " + summary(p), re.I)):
                    continue
                key = (bool(a.get("mini_lesson")), bool(re.search(pattern, title(p), re.I)),
                       age >= 3, -rank, -n, -age)
                choices.append((key, a, {"date": p["date"], "title": title(p), "angle": angle, "body": body}))
    if choices:
        _, a, selected = max(choices, key=lambda item: item[0])
        a["perspective"] = selected
