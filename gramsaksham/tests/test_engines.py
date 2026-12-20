"""Known-case tests (the 'financial simulation correctness' and 'opportunity matching' metrics of the spec)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
from engines import simulator as sim, opportunity as opp, language as lang


def pickle_base():
    # Spec example: revenue 20,000; raw 8,000; packaging 3,000; transport+other 2,000
    return dict(revenue=20000, raw_material=8000, packaging=3000, transport=1000, other=1000, inventory_value=5000)


def test_baseline_surplus():
    assert round(sim.evaluate(pickle_base(), sim.Scenario())["surplus"]) == 7000


def test_raw_material_plus_20():
    c = sim.compare(pickle_base(), sim.Scenario(raw_pct=20))
    assert round(c["scenario"]["surplus"]) == 5400 and round(c["drop"]) == 1600


def test_demand_drop_reduces_variable_costs():
    s = sim.evaluate(pickle_base(), sim.Scenario(demand_pct=-30))
    assert round(s["revenue"]) == 14000 and round(s["surplus"]) == 14000 - (12000 * 0.7 + 1000)


def test_collective_order_100_150_250():
    u = pd.DataFrame(dict(business_id=[1, 2, 3], cap=[100, 150, 250], unit_cost=[50, 40, 45]))
    r = opp.allocate(u, 500)
    assert r["feasible"] and int(r["allocation"]["units"].sum()) == 500
    assert not (u["cap"] >= 500).any()          # none can do it alone


def test_collective_order_infeasible_reports_shortfall():
    u = pd.DataFrame(dict(business_id=[1, 2], cap=[100, 150], unit_cost=[50, 40]))
    r = opp.allocate(u, 500)
    assert not r["feasible"] and r["shortfall"] == 250


def test_max_share_forces_more_participants():
    u = pd.DataFrame(dict(business_id=[1, 2, 3, 4], cap=[400, 400, 400, 400], unit_cost=[10, 20, 30, 40]))
    r = opp.allocate(u, 500, max_share=0.4)
    assert len(r["allocation"]) >= 3 and r["allocation"]["units"].max() <= 200


def test_intents_from_spec():
    assert lang.detect_intent("Mujhe apne business ka munafa samajhna hai.") == "profit"
    assert lang.detect_intent("Kitna bachta hai?") == "profit"
    assert lang.detect_intent("Maal banane mein kitna kharcha hua?") == "production_cost"
    assert lang.detect_intent("Bazaar mein daam badh gaye hain.") == "price_change"
    assert lang.detect_intent("Mujhe bada order mila hai.") == "big_order"
    assert lang.detect_intent("Paise kam pad rahe hain.") == "working_capital"
    assert lang.detect_intent("Mere business mein kacche maal ka kharcha 20 pratishat badh gaya hai. Ab mujhe kya karna chahiye?") == "price_change"
    assert lang.extract_pct("kharcha 20 pratishat badh gaya") == 20
    assert lang.extract_pct("खर्च २० प्रतिशत बढ़ गया") == 20


# ---------------- Government Scheme Navigator ----------------
from datetime import date
from engines import schemes, bhashini


def _fit(res, sid):
    return next(r for r in res if r["id"] == sid)


def test_scheme_data_has_sources_and_dates():
    for s in schemes.load()["schemes"]:
        assert s["official_url"].startswith("https://") and s["sources"] and s["last_verified"]


def test_pmfme_only_for_food():
    assert _fit(schemes.match("Pickle"), "pmfme")["fit"] == "worth_checking"
    assert _fit(schemes.match("Tailoring"), "pmfme")["fit"] == "unlikely"


def test_pmegp_new_units_and_rates():
    assert _fit(schemes.match("Pickle", new_unit=False), "pmegp")["fit"] == "unlikely"
    assert schemes.pmegp_rate(True, True) == 0.35 and schemes.pmegp_rate(False, True) == 0.25
    assert schemes.pmegp_rate(False, False) == 0.15
    e = _fit(schemes.match("Pickle", woman_led=True, new_unit=True, project_cost=1_000_000), "pmegp")["estimate"]
    assert "₹3,50,000" in e.replace("350,000", "3,50,000") or "350,000" in e


def test_pmfme_estimate_is_capped():
    e = _fit(schemes.match("Pickle", project_cost=5_000_000), "pmfme")["estimate"]
    assert "10,00,000" in e or "1,000,000" in e


def test_mudra_tiers():
    assert schemes.mudra_tier(30000).startswith("Shishu") and schemes.mudra_tier(300000).startswith("Kishore")
    assert schemes.mudra_tier(800000).startswith("Tarun (") and schemes.mudra_tier(1500000).startswith("Tarun Plus")
    assert "above" in schemes.mudra_tier(3_000_000)


def test_nrlm_depends_on_shg_and_gender():
    assert _fit(schemes.match("Pickle", shg_member=True), "nrlm")["fit"] == "worth_checking"
    assert _fit(schemes.match("Pickle", woman_led=True), "nrlm")["fit"] == "check_conditions"
    assert _fit(schemes.match("Pickle"), "nrlm")["fit"] == "unlikely"


def test_staleness_flag():
    s = schemes.load()["schemes"][0]
    assert not schemes.is_stale(s, date.fromisoformat(s["last_verified"]))
    assert schemes.is_stale(s, date(2027, 6, 1))


def test_scheme_intent():
    assert lang.detect_intent("Koi sarkari yojana hai kya?") == "scheme"
    assert lang.detect_intent("मुझे सब्सिडी चाहिए") == "scheme"
    assert lang.detect_intent("Paise kam pad rahe hain.") == "working_capital"


# ---------------- Bhashini adapter (tests only my ASSUMED response shapes; NOT the live service) ----------------
def _fake_http(url, headers, payload, timeout=30):
    if url == bhashini.CONFIG_URL:
        return {"pipelineInferenceAPIEndPoint": {"inferenceApiKey": {"value": "KEY"}, "callbackUrl": "https://infer"},
                "pipelineResponseConfig": [
                    {"taskType": "asr", "config": [{"language": {"sourceLanguage": "hi"}, "serviceId": "asr-hi"}]},
                    {"taskType": "translation", "config": [{"language": {"sourceLanguage": "en", "targetLanguage": "pa"}, "serviceId": "nmt-en-pa"}]},
                    {"taskType": "tts", "config": [{"language": {"sourceLanguage": "pa"}, "serviceId": "tts-pa"}]}]}
    assert headers["Authorization"] == "KEY"
    t = payload["pipelineTasks"][0]
    if t["taskType"] == "asr":
        assert t["config"]["serviceId"] == "asr-hi"
        return {"pipelineResponse": [{"output": [{"source": "namaste"}]}]}
    if t["taskType"] == "translation":
        return {"pipelineResponse": [{"output": [{"target": "sat sri akal"}]}]}
    import base64
    return {"pipelineResponse": [{"audio": [{"audioContent": base64.b64encode(b"RIFFxxxx").decode()}]}]}


def test_bhashini_adapter_with_fake_server():
    c = bhashini.BhashiniClient("u", "k", http=_fake_http)
    assert c.asr(b"wav", "hi") == "namaste"
    assert c.translate("hello", "en", "pa") == "sat sri akal"
    assert c.tts("sat sri akal", "pa").startswith(b"RIFF")


def test_bhashini_absent_falls_back(monkeypatch):
    monkeypatch.delenv("BHASHINI_USER_ID", raising=False)
    assert bhashini.safe("translate", "x", "en", "pa") is None
