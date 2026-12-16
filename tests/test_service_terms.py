from service_terms import extract_terms


def parse(text, quote=None):
    a = {"title_ja": "Geminiの新機能", "service": "Gemini", "access_quote": quote or text}
    extract_terms(a, text)
    assert "access_quote" not in a
    return a["access"]


def test_terms_separate_japan_and_japanese():
    raw = "Gemini for Mac is rolling out for free in Japan in English only for personal accounts, 18+."
    assert parse(raw) == {"日本": "対象地域に含む", "言語": "英語のみ", "料金": "無料", "端末": "Mac",
                          "対象": "個人アカウント・18歳以上", "提供時期": "順次提供"}
    assert parse("Gemini supports Japanese")["日本"] == "未確認"
    assert parse("Gemini for Mac is not available for free", "available for free")["料金"] == "未確認"
    assert parse("Geminiの無料体験")["料金"] == "無料体験"
    assert parse("Gemini新機能", "Gemini無料提供")["料金"] == "未確認"
    assert parse("Gemini for Mac. Other app is available for free.", "Other app is available for free.")["料金"] == "未確認"
    assert parse("Gemini Basic is available for free. Gemini Pro is available now in Japan.")["料金"] == "未確認"


def test_japan_is_not_implied_by_a_country_name():
    for s in ["Gemini is unavailable in Japan.", "Gemini is no longer available in Japan.",
              "Gemini is developed in Japan.", "Geminiは日本で未提供。", "Geminiは日本で提供終了。"]:
        assert parse(s)["日本"] == "未確認", s
    assert parse("Gemini is available in Japan.")["日本"] == "対象地域に含む"

def test_regional_dates_do_not_bleed_between_markets():
    from editorial_review import supported
    en = "Gemini is available now in the US, coming soon to Japan."
    for text in [en, "Geminiは米国で提供中、日本では来月提供予定。"]:
        assert parse(text)["日本"] == "未確認"
        assert parse(text)["提供時期"] == "未確認"
        assert not supported("日本で利用可能", text)
    assert parse(en, "Gemini is available now in the US")["提供時期"] == "未確認"
    assert parse("Gemini will be available in Japan.")["提供時期"] == "提供予定"
