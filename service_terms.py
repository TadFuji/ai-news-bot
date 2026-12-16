"""Extract conservative labels from a verbatim, single-feature availability clause."""
import re
import unicodedata


def norm(value):
    if not isinstance(value, str):
        return ""
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def mixed_timing(context):
    """Avoid projecting one market's availability onto a future rollout in another."""
    now = r"\b(?:available now|now available|already available|launched|rolling out|live in)\b|提供中|提供開始済み|先行提供|公開済み|配信中"
    later = r"\b(?:coming soon|coming to|later|next (?:year|month|week)|will (?:be|launch|roll)|planned)\b|今後|予定|来月|来年|後日"
    return bool(re.search(now, context) and re.search(later, context))


def extract_terms(a, excerpt):
    raw = a.pop("access_quote", "")
    name = a.pop("service", "")
    text = norm(raw)
    src = norm(excerpt)
    if not (norm(name) and 2 <= len(norm(name)) <= 45 and norm(name) in src
            and norm(name) in norm(a.get("title_ja") or a.get("title"))
            and not re.search(r"[<>{}/\n]", name)):
        return
    a["service"] = name.strip()
    terms = a["access"] = dict.fromkeys(["日本", "言語", "料金", "端末", "対象", "提供時期"], "未確認")
    if (not (8 <= len(text) <= 240 and text in src)
            or re.search(r"[。!?;]|\.\s+", text.rstrip(".。!?"))
            or len(set(re.findall(r"\b(?:basic|pro|enterprise|premium|business)\b", text))) > 1):
        return
    # Reattach the whole sentence so fragments such as "free" within "not free" cannot pass.
    part = src.index(text)
    if src.count(text) != 1:
        return
    left = re.split(r"[。!?\n]|\.\s+", src[:part])[-1]
    right = "" if text.endswith((".", "。", "!", "?")) else re.split(r"[。!?\n]|\.\s+", src[part+len(text):])[0]
    context = left + text + right
    if (len(context) > 340 or norm(name) not in context or
            re.search(r"\b(not|never|except|excluding|excludes|excluded|outside|without|but|unlike|however|whereas|while|only until|may|might|unavailable|unsupported|no longer|no plans|discontinued|cease|ending|ended|end of|doesn’t|isn’t)\b|"
                      r"未対応|未提供|未定|対象外|利用不可|非対応|提供終了|終了予定|利用できず|除く|含まれな|使えな|できな|提供しな|ではな|以外|ただし|一方|予定外|別機能|(?<=[a-z])n't\b", context)):
        return
    if mixed_timing(context):
        return
    if (re.search(r"\bjapan\b|日本(?:を含|国内|をはじめ|で|向け|、)", text)
            and re.search(r"\b(available|availability|rolling out|launched|launching|rollout|released)\b|提供|利用可能|公開|順次展開", text)):
        terms["日本"] = "対象地域に含む"
    if re.search(r"english.only|only in english|英語のみ", text):
        terms["言語"] = "英語のみ"
    elif re.search(r"日本語(?:に|も)?対応|supports? japanese|in japanese\b", text):
        terms["言語"] = "日本語対応"
    elif re.search(r"\bin english\b|英語で", text):
        terms["言語"] = "英語"
    if re.search(r"\bfree trial\b|無料体験|無料トライアル", context):
        terms["料金"] = "無料体験"
    elif re.search(r"for free\b|free of charge|at no (?:extra )?cost|無料(?:で|提供|$)|無償提供", text):
        terms["料金"] = "無料" if "extra" not in text else "追加料金なし"
    elif match := re.search(r"(?:\$\d+(?:\.\d+)?\s*(?:per month|/month)|月額\s*[\d,]+(?:円|ドル))", text):
        terms["料金"] = match[0]
    devices = [device for pattern, device in [(r"\bmac(?:os)?\b|mac版", "Mac"), (r"windows", "Windows"),
                                               (r"android", "Android"), (r"iphone|\bios\b", "iOS"),
                                               (r"\bweb\b|ブラウザ版", "Web")] if re.search(pattern, text)]
    if devices:
        terms["端末"] = "・".join(devices)
    account = [label for pattern, label in [
        (r"personal (?:google )?accounts?|個人(?:の|google)?アカウント", "個人アカウント"),
        (r"business (?:customers|accounts)|法人向け|法人契約", "法人"),
        (r"\benterprise\b", "Enterprise"), (r"\bpro (?:users|plan|subscribers)\b|proプラン", "Pro"),
        (r"18(?:\+| and older|歳以上)", "18歳以上")] if re.search(pattern, text)]
    if account:
        terms["対象"] = "・".join(account)
    if re.search(r"rolling out|gradual|in phases|順次|段階的", text):
        terms["提供時期"] = "順次提供"
    elif re.search(r"available now|now available|提供開始済み|提供中", text):
        terms["提供時期"] = "提供中"
    elif re.search(r"coming soon|予定|will be available", text):
        terms["提供時期"] = "提供予定"
