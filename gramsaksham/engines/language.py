"""Multilingual voice-first layer.

Pipeline: STT -> intent understanding -> economic engine -> explanation -> TTS.
Each stage is a separate function so providers (Bhashini, AI4Bharat, Gemini, gTTS...) can be swapped
without touching the business engines. Hindi and English are implemented; other languages fall back.
"""
from __future__ import annotations

import io
import os
import re

from engines import simulator, opportunity, schemes, bhashini

LANGUAGES = {  # name -> (code, tts code, status)
    "Hindi": ("hi", "hi", "Implemented"), "English": ("en", "en", "Implemented"),
    "Punjabi": ("pa", None, "Expansion"), "Marathi": ("mr", "mr", "Expansion"), "Bengali": ("bn", "bn", "Expansion"),
    "Gujarati": ("gu", "gu", "Future"), "Tamil": ("ta", "ta", "Future"), "Telugu": ("te", "te", "Future"),
    "Kannada": ("kn", "kn", "Future"), "Malayalam": ("ml", "ml", "Future"),
}

INTENTS = {  # checked in this order
    "big_order": ["bada order", "bade order", "order mila", "bulk order", "big order", "large order", "ऑर्डर", "आर्डर"],
    "scheme": ["yojana", "scheme", "subsidy", "sarkari", "mudra", "pmegp", "pmfme", "सरकारी", "योजना", "सब्सिडी", "मुद्रा", "अनुदान", "loan", "लोन", "ऋण"],
    "working_capital": ["paise kam", "paisa kam", "paise nahi", "cash", "working capital", "पैसे कम", "पैसा कम", "नकदी"],
    "price_change": ["daam", "dam badh", "bhav", "kacche", "kaccha", "kachche", "raw material", "mehnga", "mahanga", "price",
                     "दाम", "भाव", "कच्चे", "कच्चा", "महंगा", "महँगा"],
    "production_cost": ["banane mein", "banane me", "production cost", "cost of making", "lagat", "बनाने", "लागत"],
    "profit": ["munafa", "bachta", "bachat", "profit", "kamai", "surplus", "kitna bach", "मुनाफा", "मुनाफ़ा", "बचता", "बचत", "कमाई"],
}
_DEV = str.maketrans("०१२३४५६७८९", "0123456789")

MSG = {
    "hi": {
        "no_biz": "कृपया पहले बाएँ मेनू से अपना व्यवसाय चुनें।",
        "profit": "{name}: औसत मासिक बिक्री ₹{rev:,.0f}, कुल खर्च ₹{exp:,.0f}। हर महीने लगभग ₹{surplus:,.0f} बचते हैं (मार्जिन {margin:.0f}%)।",
        "cost": "हर महीने का खर्च: कच्चा माल ₹{raw:,.0f}, पैकेजिंग ₹{pack:,.0f}, ढुलाई ₹{tr:,.0f}, अन्य ₹{oth:,.0f}। कुल ₹{exp:,.0f}।{unit}",
        "unit": " प्रति पैकेट औसत लागत लगभग ₹{u:,.1f} है।",
        "price": "अगर कच्चे माल का खर्च {pct:g}% बढ़ता है तो मासिक बचत ₹{before:,.0f} से घटकर ₹{after:,.0f} रह जाएगी (₹{drop:,.0f} कम)।{assume}",
        "assume": " (आपने प्रतिशत नहीं बताया, इसलिए {pct:g}% मानकर गणना की है।)",
        "wc": "आपके पास लगभग {inv:.1f} महीने के खर्च जितना तैयार माल/स्टॉक है और मासिक बचत ₹{surplus:,.0f} है। {tip}",
        "wc_tip_low": "नकद की कमी हो तो बकाया वसूली तेज़ करें और ज़रूरत से ज़्यादा स्टॉक न रखें।",
        "wc_tip_ok": "सामूहिक खरीद से कच्चे माल पर नकद खर्च कम हो सकता है।",
        "order_solo": "आपकी मासिक क्षमता {cap} है, यानी आप {qty} का ऑर्डर अकेले पूरा कर सकते हैं।",
        "order_team": "आपकी मासिक क्षमता {cap} है, जो {qty} के लिए कम है। गाँव के {n} व्यवसाय मिलकर इसे पूरा कर सकते हैं (अनुमानित उत्पादन लागत ₹{cost:,.0f})। 'अवसर खोज' स्क्रीन पर देखें; साझेदारी की पुष्टि आपको स्वयं करनी होगी।",
        "order_no": "इतने बड़े ऑर्डर के लिए गाँव की मौजूदा क्षमता कम पड़ रही है (कमी: {short} इकाई)।",
        "scheme": "आपके व्यवसाय ({cat}) के लिए ये सरकारी योजनाएँ देखने लायक हैं: {names}। यह केवल जानकारी है; पात्रता और मंज़ूरी की पुष्टि संबंधित अधिकारी या आधिकारिक पोर्टल से ज़रूर करें। विवरण 'सरकारी योजना सहायक' स्क्रीन पर है।",
        "scheme_none": "इस समय आपके व्यवसाय के लिए कोई योजना स्पष्ट रूप से मेल नहीं खाती; 'सरकारी योजना सहायक' स्क्रीन पर जवाब बदलकर देखें।",
        "actions": "सुझाव:",
        "unknown": "मैं मुनाफ़ा, उत्पादन खर्च, दाम बढ़ने का असर, बड़े ऑर्डर और पैसों की कमी पर मदद कर सकता हूँ। जैसे: 'मुझे अपने business का munafa समझना है।'",
        "risk": "जोखिम स्तर: {r}।",
        "RISK": {"High": "ऊँचा", "Medium": "मध्यम", "Low": "कम"},
        "ACT": {"review_price": "बिक्री मूल्य की समीक्षा करें", "collective_procurement": "अन्य व्यवसायों के साथ सामूहिक खरीद करें",
                "reduce_cost": "अनावश्यक खर्च घटाएँ", "diversify_buyers": "एक ही खरीदार पर निर्भरता घटाएँ",
                "reduce_stock": "स्टॉक कम रखें", "shared_transport": "ढुलाई साझा करें"},
    },
    "en": {
        "no_biz": "Please choose your business from the sidebar first.",
        "profit": "{name}: average monthly sales ₹{rev:,.0f}, total expenses ₹{exp:,.0f}. You keep about ₹{surplus:,.0f} per month (margin {margin:.0f}%).",
        "cost": "Monthly costs: raw material ₹{raw:,.0f}, packaging ₹{pack:,.0f}, transport ₹{tr:,.0f}, other ₹{oth:,.0f}. Total ₹{exp:,.0f}.{unit}",
        "unit": " Average cost per packet is about ₹{u:,.1f}.",
        "price": "If raw material costs rise {pct:g}%, your monthly surplus falls from ₹{before:,.0f} to ₹{after:,.0f} (₹{drop:,.0f} less).{assume}",
        "assume": " (You did not give a percentage, so I assumed {pct:g}%.)",
        "wc": "Your stock is worth about {inv:.1f} months of expenses and your monthly surplus is ₹{surplus:,.0f}. {tip}",
        "wc_tip_low": "If cash is tight, speed up collecting dues and avoid holding excess stock.",
        "wc_tip_ok": "Collective purchasing may reduce your cash outlay on raw materials.",
        "order_solo": "Your monthly capacity is {cap}, so you can fulfil an order of {qty} alone.",
        "order_team": "Your monthly capacity is {cap}, below {qty}. {n} village businesses could fulfil it together (estimated production cost ₹{cost:,.0f}). See the Opportunity Discovery screen; you must confirm any partnership yourself.",
        "order_no": "The village's current capacity is not enough for this order (shortfall: {short} units).",
        "scheme": "Schemes worth checking for your business ({cat}): {names}. This is information only; confirm eligibility and approval with the official portal or authority. Details are on the Government Scheme Navigator screen.",
        "scheme_none": "No scheme clearly matches right now; try different answers on the Government Scheme Navigator screen.",
        "actions": "Suggestions:",
        "unknown": "I can help with profit, production cost, price increases, big orders and cash shortage. For example: 'Mujhe apne business ka munafa samajhna hai.'",
        "risk": "Risk level: {r}.",
        "RISK": {"High": "High", "Medium": "Medium", "Low": "Low"},
        "ACT": {"review_price": "Review your selling prices", "collective_procurement": "Buy collectively with other businesses",
                "reduce_cost": "Cut non-essential costs", "diversify_buyers": "Reduce dependence on a single buyer",
                "reduce_stock": "Hold less stock", "shared_transport": "Share transport"},
    },
}


def effective_code(language: str) -> tuple[str, bool]:
    code = LANGUAGES[language][0]
    return (code, True) if code in MSG else ("en", False)


def _norm(text: str) -> str:
    return text.lower().translate(_DEV)


def detect_intent(text: str) -> str:
    t = _norm(text)
    for intent, kws in INTENTS.items():
        if any(k in t for k in kws):
            return intent
    return "unknown"


def extract_pct(text: str) -> float | None:
    t = _norm(text)
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|percent|per cent|pratishat|prtishat|fisadi|फीसदी|प्रतिशत|प्रतिशत)", t)
    if m:
        return float(m.group(1))
    m = re.search(r"\d+(?:\.\d+)?", t)
    return float(m.group(0)) if m else None


def extract_quantity(text: str) -> int | None:
    m = re.search(r"\d+", _norm(text))
    return int(m.group(0)) if m else None


def answer(text: str, language: str, business_id: int | None) -> dict:
    """Returns dict(intent, reply, language_used, notice)."""
    code, ok = effective_code(language)
    M = MSG[code]
    intent = detect_intent(text)
    notice = None if ok else f"{language} is not implemented yet; replying in English."
    if intent == "unknown":
        return dict(intent=intent, reply=M["unknown"], notice=notice, code=code, spoken_lang=code)
    if not business_id:
        return dict(intent=intent, reply=M["no_biz"], notice=notice, code=code, spoken_lang=code)
    base = simulator.baseline(business_id)
    if not base:
        return dict(intent=intent, reply=M["no_biz"], notice=notice, code=code, spoken_lang=code)
    now = simulator.evaluate(base, simulator.Scenario())

    if intent == "profit":
        reply = M["profit"].format(name=base["name"], rev=now["revenue"], exp=now["expenses"],
                                   surplus=now["surplus"], margin=now["margin"] * 100)
    elif intent == "production_cost":
        from db import df
        u = df("SELECT AVG(production_cost) u FROM Products WHERE business_id=?", (business_id,))["u"][0]
        unit = M["unit"].format(u=u) if u else ""
        reply = M["cost"].format(raw=now["raw_material"], pack=now["packaging"], tr=now["transport"],
                                 oth=now["other"], exp=now["expenses"], unit=unit)
    elif intent == "price_change":
        pct = extract_pct(text)
        assume = "" if pct else M["assume"].format(pct=10)
        pct = pct or 10.0
        c = simulator.compare(base, simulator.Scenario(raw_pct=pct))
        reply = M["price"].format(pct=pct, before=c["baseline"]["surplus"], after=c["scenario"]["surplus"],
                                  drop=c["drop"], assume=assume)
        reply += " " + M["risk"].format(r=M["RISK"][c["scenario"]["risk"]])
        if c["actions"]:
            reply += "\n\n" + M["actions"] + "\n" + "\n".join(f"• {M['ACT'][a]}" for a in c["actions"])
    elif intent == "scheme":
        hits = [m for m in schemes.match(base["category"], new_unit=False) if m["fit"] == "worth_checking"]
        key = "name_hi" if code == "hi" else "name"
        reply = (M["scheme"].format(cat=base["category"], names="; ".join(h["scheme"][key] for h in hits))
                 if hits else M["scheme_none"])
    elif intent == "working_capital":
        inv = now["inventory_months"] or 0
        tip = M["wc_tip_low"] if (now["surplus"] <= 0 or inv > 1.5) else M["wc_tip_ok"]
        reply = M["wc"].format(inv=inv, surplus=now["surplus"], tip=tip)
    else:  # big_order
        qty = extract_quantity(text) or 500
        if base["capacity"] >= qty:
            reply = M["order_solo"].format(cap=base["capacity"], qty=qty)
        else:
            r = opportunity.collective_order(opportunity.db.FOOD, qty, 0, max_share=0.5)
            if r["feasible"]:
                reply = M["order_team"].format(cap=base["capacity"], qty=qty, n=len(r["allocation"]), cost=r["total_cost"])
            else:
                reply = M["order_no"].format(short=r["shortfall"])
    spoken = code
    if not ok and bhashini.available():
        tr = bhashini.safe("translate", reply, "en", LANGUAGES[language][0])
        if tr:
            reply, spoken, notice = tr, LANGUAGES[language][0], f"Translated to {language} with Bhashini."
    return dict(intent=intent, reply=reply, notice=notice, code=code, spoken_lang=spoken)


# ---------- optional, pluggable providers (need network + keys; not required for the core demo) ----------
def gemini_polish(reply: str, language: str) -> str:
    """Optionally rewrites the reply in simpler words using Gemini. Numbers must be preserved."""
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        return reply
    try:
        from google import genai
        client = genai.Client(api_key=key)
        prompt = (f"Rewrite this business explanation in very simple {language} for a rural entrepreneur. "
                  f"Keep every number and rupee amount exactly the same. Do not add new facts.\n\n{reply}")
        out = client.models.generate_content(model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"), contents=prompt)
        return (out.text or reply).strip()
    except Exception:
        return reply


def transcribe(audio_bytes: bytes, language: str) -> str | None:
    """Speech-to-text: Bhashini if configured, else Gemini if GEMINI_API_KEY is set, else None."""
    t = bhashini.safe("asr", audio_bytes, LANGUAGES[language][0])
    if t:
        return t
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        return None
    try:
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=key)
        out = client.models.generate_content(
            model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            contents=[f"Transcribe this {language} speech exactly. Return only the transcript.",
                      types.Part.from_bytes(data=audio_bytes, mime_type="audio/wav")])
        return (out.text or "").strip() or None
    except Exception:
        return None


GTTS_CODES = {"hi", "en", "mr", "bn", "gu", "kn", "ml", "ta", "te"}


def speak(text: str, code: str) -> bytes | None:
    """Text-to-speech for text written in language `code`: Bhashini if configured, else gTTS."""
    clean = text.replace("•", "")
    audio = bhashini.safe("tts", clean, code)
    if audio:
        return audio
    if code not in GTTS_CODES:
        return None
    try:
        from gtts import gTTS
        buf = io.BytesIO()
        gTTS(text=clean, lang=code).write_to_fp(buf)
        return buf.getvalue()
    except Exception:
        return None
