"""Reader navigation and cautious recommendations drawn from the final articles only."""
import re

from news_history import title, summary

# A trial is never inferred from popularity, an unverified quote or a low benchmark cost.
_RISK = re.compile(r"情報流出|情報漏(?:えい|洩)|認証情報漏(?:えい|洩)|個人情報.{0,6}流出|誤送信|不正利用|不正アクセス|脆弱性が発覚|利用停止|サービス終了|提供終了|悪用を確認|過大請求")
_TEST = re.compile(r"ベンチマーク|評価試験|リーダーボード|課題のうち|スコアで|試験環境|ベンチ成績")
_REPORT = re.compile(r"回答者|アンケート|企業調査|利用実態|調査結果|出力トークン数")
_CASE = re.compile(r"失敗事例|認証情報漏(?:えい|洩).{0,18}(?:発覚|発生|確認)|手戻りが増|コスト超過|費用が膨|費用が増|課金事故|誤送信|導入を断念|運用を断念|導入を中止|誤回答で|誤判定で|導入に失敗|想定外の(請求|費用)|撤退を決")
_OVERCLAIM = re.compile(
    r"(?:確実に|完全に|必ず)(?:.{0,16})(?:防[げぐ]|遮断|削減|解消|実現|改善|担保|向上|回避|短縮|安全|なくせ)|"
    r"(?:費用|コスト|工数|時間|手間|効率|生産性|精度).{0,14}(?:大幅に|劇的に|飛躍的に).{0,8}(?:できる|できます|下げ|向上する|高められ|削減する)|"
    r"(?:誰でも|どの企業でも).{0,14}(?:実現でき|必ず|保証され)|(?:効果|成果|短縮|向上|削減)に直結する"
)
_BENEFIT = re.compile(r"(?:実務|自社|開発時|業務|導入後|現場).{0,22}(?:削減でき|圧縮でき|短縮でき|向上する|節約でき|高速化でき|抑えられる)")


def _incident(pattern, text):
    """A prevention feature is not evidence of a past incident."""
    for match in pattern.finditer(text):
        if not re.match(r"(?:を|の|が|に)?(?:防|抑止|予防|対策|回避|備え|起きていない|なかった|はなかった|の恐れ|の可能性|しない|していない|していません)", text[match.end():]):
            return True
    return False


def overclaim(text, context):
    """Reject categorical extrapolations, including leap from test to business outcome."""
    return bool(_OVERCLAIM.search(text or "") or
                ((_TEST.search(context) or _REPORT.search(context)) and _BENEFIT.search(text or "")))


def judgement(a, *, product_mentioned=False):
    text = title(a) + " " + summary(a)
    terms = a.get("access") or {}
    when, fee = terms.get("提供時期"), terms.get("料金")
    service = a.get("service")
    if _incident(_RISK, text):
        return "注意が必要", "対象の製品や契約と、発表元が案内する対応を照らし合わせましょう。"
    if a.get("evidence_level") == "未検証の主張":
        return "続報を待つ", "第三者が同じ条件で確認できるまで、導入の判断は保留に。"
    if _incident(_CASE, text):
        return "注意が必要", "同じ工程が自分の仕事にもあるか、導入前に確認しましょう。"
    if _TEST.search(text):
        return "知っておけば十分", "評価課題と実際に任せる仕事の違いを確かめてから比較しましょう。"
    if not service:
        if re.search(r"提供予定|提供時期は未定|準備中|近日公開", text):
            return "続報を待つ", "提供時期と対象のアカウントを確かめてから判断しましょう。"
        if product_mentioned or re.search(r"順次提供|提供(?:を)?開始|提供し始め|一般提供|利用可能にな", text):
            return "続報を待つ", "利用できる条件を原文と照合できていません。契約や試用の前に提供元の案内を確認しましょう。"
        # Non-product articles may still have a useful next step.
        return None
    if when == "提供予定" or re.search(r"提供予定|準備中|近日公開|利用開始前|提供時期は未定", text):
        return "続報を待つ", "提供開始日と対象のアカウントが分かってから判断できます。"
    if terms.get("日本") != "対象地域に含む" or when not in ("提供中", "順次提供") or fee in (None, "", "未確認"):
        return "続報を待つ", "日本での提供状況、時期、料金のうち未確認の条件があります。"
    if terms.get("対象") in (None, "", "未確認", "18歳以上"):
        return "続報を待つ", "利用できるアカウントや契約の種類が資料で確認できていません。"
    limits = [v for v in (terms.get("対象"), terms.get("端末"), terms.get("言語"))
              if v and v != "未確認"]
    if (fee == "無料" and when == "提供中" and terms.get("言語") == "日本語対応"
            and terms.get("対象") in ("個人アカウント", "個人アカウント・18歳以上")
            and terms.get("端末") not in ("未確認", None, "")
            and a.get("evidence_level") == "公式発表"
            and not re.search(r"順次|限定|招待|登録待ち|一部の|抽選|無料体験|先行|試験提供|決済|有料|要申請", text)):
        return "今すぐ試す", "・".join(limits) + "が条件です。まず架空のデータで動作を試せます。"
    conditions = "・".join([when, fee, *limits])
    return "該当する人は試す", conditions + "。利用条件が自分に合うか確認しましょう。"


def add_limits(a, *, product_mentioned=False):
    text = title(a) + " " + summary(a)
    if a.get("evidence_level") == "未検証の主張":
        a["unknown"] = "独立した検証結果を確認できていません。"
    elif _TEST.search(text):
        a["unknown"] = "この試験の結果だけでは、人の確認や手戻りを含む実務の総費用は分かりません。"
    elif _REPORT.search(text):
        a["unknown"] = "調査の対象と測定項目を確認しましょう。数字の差だけでは原因を特定できません。"
    elif _incident(_CASE, text):
        a["unknown"] = "同じ問題が起きる条件や頻度は、ほかの利用環境でも確かめる必要があります。"
    elif a.get("access"):
        missing = [k for k, v in a["access"].items() if v == "未確認"]
        if missing:
            a["unknown"] = "掲載時点の資料で確認できない項目は「" + "・".join(missing) + "」です。"
    advice = judgement(a, product_mentioned=product_mentioned)
    if advice:
        a["decision"] = dict(zip(("label", "reason"), advice))
    if _incident(_CASE, text) and a.get("evidence_level") != "未検証の主張":
        if re.search("認証情報漏", text):
            a["lesson_from_case"] = "業務で扱う情報のうち、外部サービスへの入力を許可する範囲を確認しましょう。"
        elif re.search("課金|コスト|請求|費用", text):
            a["lesson_from_case"] = "試験期間の予算を決め、費用を毎日確認する担当者と、予算に近づいたときに止める手順を決めておきましょう。"
        elif re.search("誤送信|誤回答|誤判定", text):
            a["lesson_from_case"] = "回答や送信を確定する前に、誰が原文と宛先を照合するか決めておきましょう。"
        else:
            a["lesson_from_case"] = "手戻りを含めて作業時間を記録し、導入を続けるか判断する基準を先に決めておきましょう。"


# Choice is made after supplements and ranking. Include useful lower ranks.
_ROUTES = [
    (r"引き継[ぎぐ]|共有作業記録|複数のAI.{0,12}協働", "チームでAIを使う方", "決定事項を次の担当にどう渡すか"),
    (r"動画編集|動画生成|映像制作|画像生成|絵コンテ|画像編集|ショート動画|生成音楽|楽曲", "コンテンツ制作者", "制作工程のどこに取り入れられるか"),
    (r"自治体|行政手続|市役所|区役所|都庁|行政機関", "行政に関わる方", "窓口や内部事務への影響を確認"),
    (r"中小企業|個人事業|店舗運営|小規模事業", "経営者・個人事業主", "小さく始めるための条件を確認"),
    (r"導入効果|企業調査|出力トークン数|費用対効果|生産性|手戻り|導入に失敗", "AI導入の担当者", "利用量と仕事の成果を分けて考える"),
    (r"個人アカウント|個人向け|Mac版|iPhone|スマホ|Android|PC操作|デスクトップ操作", "個人でAIを使う方", "端末と提供対象を確認"),
    (r"コード生成|コーディング|Copilot|開発者|開発チーム|SDK|Claude Code|Python|開発エージェント", "開発者", "開発環境と費用への影響を確認"),
    (r"著作権|規制|法案|ガイドライン|法改正|義務化|内部統制|政府審査", "管理部門の方", "対象範囲と対応時期を確認"),
    (r"議事録|書き起こし|文字起こし|翻訳|文書作成|表計算|メール|見積書", "事務作業を効率化したい方", "人が確認する作業を見極める"),
    (r"評価試験|ベンチマーク|リーダーボード|性能比較", "モデルを比較する方", "評価条件と実務の違いを確認"),
    (r"ローカル(?:LLM|推論|検証)|\d+GB.{0,12}GPU|RTX \d+|オンデバイス", "手元のPCで動かす方", "必要な機材と実測条件を確認"),
    (r"学校|教育機関|生徒|授業で", "教育関係者", "授業や学習での利用範囲を確認"),
    (r"AIエージェント|自律操作|自動化", "業務の自動化を進める方", "人が判断を引き取る場面を考える"),
    (r"API\b|タスク単価|トークン単価|推論コスト|クラウド利用", "システムの運用担当者", "利用条件と費用を確認"),
    (r"情報漏|認証情報|暗号|脆弱性|情報流出|安全性評価", "情報管理の担当者", "対象の範囲と発表元の説明を確認"),
    (r"収益|IPO|資金調達|企業採用|決済|事業提携", "経営者・個人事業主", "取引先や事業への影響を考える"),
    (r"研究チーム|研究者|論文発表|新手法|学習手法|深層学習|事前学習|推論を|基盤モデル|数学の", "研究動向を追う方", "検証された範囲を確認"),
]


def add_guides(rows):
    routes = {}
    for rank, a in enumerate(rows):
        a.pop("guide", None)
        if a.get("evidence_level") == "未検証の主張":
            continue
        text = title(a) + " " + summary(a)
        for pattern, audience, point in _ROUTES:
            if re.search(pattern, text, re.I):
                # The lead and hands-on story take precedence when several stories fit.
                weight = (rank == 0, bool(a.get("mini_lesson")), bool(a.get("lesson_from_case")),
                          a.get("takeaway_type") == "try_prompt", -rank)
                if audience not in routes or weight > routes[audience][0]:
                    routes[audience] = (weight, rank, point)
                break
    for audience, (_, rank, point) in sorted(routes.items(), key=lambda kv: kv[1][0], reverse=True)[:4]:
        a = rows[rank]
        heading = a.get("one_liner") or title(a)
        a["guide"] = {"audience": audience, "point": (heading if len(heading) <= 30 else heading[:29] + "…") + "　" + point}
