"""Government Scheme Navigator.

Rule-based *screening* against scheme data in data/schemes.json (sourced from official documents, with the
verification date). It never states that a user IS eligible or will be approved - it only says whether a
scheme looks worth checking and what to confirm with the official authority.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import db

DATA = Path(__file__).resolve().parent.parent / "data" / "schemes.json"
FIT_RANK = {"worth_checking": 0, "check_conditions": 1, "unlikely": 2}
STALE_AFTER_DAYS = 90


def load() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


def age_days(scheme: dict, today: date | None = None) -> int:
    return ((today or date.today()) - date.fromisoformat(scheme["last_verified"])).days


def is_stale(scheme: dict, today: date | None = None) -> bool:
    return age_days(scheme, today) > STALE_AFTER_DAYS


def mudra_tier(amount: float) -> str:
    if amount <= 50_000:
        return "Shishu (up to ₹50,000)"
    if amount <= 500_000:
        return "Kishore (₹50,001 – ₹5 lakh)"
    if amount <= 1_000_000:
        return "Tarun (₹5 lakh – ₹10 lakh)"
    if amount <= 2_000_000:
        return "Tarun Plus (₹10 – ₹20 lakh; only after repaying an earlier Tarun loan)"
    return "above MUDRA limits (₹20 lakh)"


def pmegp_rate(woman_led: bool, rural: bool) -> float:
    special = woman_led            # women are a special category; other special categories not modelled
    return {(True, True): 0.35, (True, False): 0.25, (False, True): 0.25, (False, False): 0.15}[(special, rural)]


def _inr(v: float) -> str:
    return f"₹{v:,.0f}"


def match(category: str, woman_led: bool = False, shg_member: bool = False, new_unit: bool = False,
          rural: bool = True, project_cost: float = 0.0) -> list[dict]:
    schemes = {s["id"]: s for s in load()["schemes"]}
    out = []

    def add(sid, fit, reasons, estimate=None):
        out.append(dict(id=sid, fit=fit, reasons=reasons, estimate=estimate, scheme=schemes[sid]))

    # PMFME
    if category in db.FOOD:
        est = None
        if project_cost > 0:
            est = (f"Illustration only: 35% of {_inr(project_cost)} = {_inr(0.35 * project_cost)}, capped at ₹10,00,000 "
                   f"→ up to {_inr(min(0.35 * project_cost, 1_000_000))}, if sanctioned on 'eligible' project cost.")
        add("pmfme", "worth_checking", [f"'{category}' is a food processing activity, which PMFME targets."], est)
    else:
        add("pmfme", "unlikely", ["PMFME is only for food processing enterprises."])

    # PMEGP
    if new_unit:
        rate = pmegp_rate(woman_led, rural)
        cap = 2_000_000 if category == "Retailer" else 5_000_000
        est = None
        if project_cost > 0:
            est = (f"Illustration only: {rate:.0%} of {_inr(min(project_cost, cap))} = {_inr(rate * min(project_cost, cap))} "
                   f"(rate for {'women/special category' if woman_led else 'general category'}, {'rural' if rural else 'urban'}; "
                   f"project cost ceiling {_inr(cap)}).")
        add("pmegp", "worth_checking", ["You plan a NEW unit, which is what PMEGP supports.",
                                        f"Indicative subsidy rate for your answers: {rate:.0%}."], est)
    else:
        add("pmegp", "unlikely", ["PMEGP is meant for new units. Existing PMEGP/REGP/MUDRA units can apply only for a "
                                  "second-loan upgrade."])

    # MUDRA
    reasons = ["Non-farm micro enterprises in manufacturing, trading and services are in scope."]
    est = None
    if project_cost > 0:
        est = f"A loan of {_inr(project_cost)} would fall in: {mudra_tier(project_cost)}. This is a loan, not a subsidy."
    add("mudra", "worth_checking", reasons, est)

    # DAY-NRLM
    if shg_member:
        add("nrlm", "worth_checking", ["You are part of a self-help group, which is the unit DAY-NRLM supports."])
    elif woman_led:
        add("nrlm", "check_conditions", ["DAY-NRLM works through women SHGs. Joining or forming an SHG may open this route."])
    else:
        add("nrlm", "unlikely", ["DAY-NRLM mainly supports women's self-help groups."])

    return sorted(out, key=lambda r: FIT_RANK[r["fit"]])
