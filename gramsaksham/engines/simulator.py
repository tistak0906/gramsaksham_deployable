"""Business Survival Simulator: transparent financial scenario calculations + Monte Carlo.

Model assumptions (shown to the user in the app):
  * Raw material, packaging and transport costs vary with sales volume.
  * 'Other' expenses are treated as fixed.
  * Demand change alters volume; price change alters revenue per unit.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np
import pandas as pd

import db


@dataclass
class Scenario:
    raw_pct: float = 0.0
    packaging_pct: float = 0.0
    transport_pct: float = 0.0
    demand_pct: float = 0.0
    price_pct: float = 0.0

    def is_baseline(self) -> bool:
        return not any(asdict(self).values())


PRESETS = {
    "Raw material costs +20%": Scenario(raw_pct=20),
    "Customer demand -30%": Scenario(demand_pct=-30),
    "Transportation costs +25%": Scenario(transport_pct=25),
    "Major buyer cancels (30% of sales lost)": Scenario(demand_pct=-30),
    "Perfect storm (raw +20%, demand -15%, transport +15%)": Scenario(raw_pct=20, demand_pct=-15, transport_pct=15),
}


def baseline(business_id: int, months: int = 3) -> dict | None:
    dates = db.df("SELECT DISTINCT transaction_date d FROM Transactions WHERE business_id=? ORDER BY d DESC LIMIT ?",
                  (business_id, months))
    if dates.empty:
        return None
    n, cutoff = len(dates), dates["d"].min()
    t = db.df("SELECT transaction_type t, SUM(revenue) r, SUM(expenses) e FROM Transactions "
              "WHERE business_id=? AND transaction_date>=? GROUP BY transaction_type", (business_id, cutoff)).set_index("t")

    def g(col, key):
        return float(t[col].get(key, 0.0)) / n

    inv = db.df("SELECT COALESCE(SUM(available_quantity*production_cost),0) v FROM Products WHERE business_id=?",
                (business_id,))["v"][0]
    b = db.df("SELECT business_name, category, production_capacity FROM Businesses WHERE business_id=?", (business_id,)).iloc[0]
    return dict(business_id=business_id, name=b["business_name"], category=b["category"], capacity=int(b["production_capacity"]),
                revenue=g("r", "sale"), raw_material=g("e", "raw_material"), packaging=g("e", "packaging"),
                transport=g("e", "transport"), other=g("e", "other"), inventory_value=float(inv))


def evaluate(base: dict, sc: Scenario) -> dict:
    v = max(0.0, 1 + sc.demand_pct / 100)
    p = max(0.0, 1 + sc.price_pct / 100)
    rev = base["revenue"] * v * p
    raw = base["raw_material"] * v * (1 + sc.raw_pct / 100)
    pack = base["packaging"] * v * (1 + sc.packaging_pct / 100)
    tr = base["transport"] * v * (1 + sc.transport_pct / 100)
    other = base["other"]
    exp = raw + pack + tr + other
    surplus = rev - exp
    margin = surplus / rev if rev > 0 else -1.0
    cm = (rev - (raw + pack + tr)) / rev if rev > 0 else 0.0
    be_rev = other / cm if cm > 0 else float("inf")
    safety = (1 - be_rev / rev) if (rev > 0 and np.isfinite(be_rev)) else None
    inv_months = base["inventory_value"] / exp if exp > 0 else None
    risk = "High" if (surplus < 0 or margin < 0.05) else "Medium" if margin < 0.15 else "Low"
    return dict(revenue=rev, raw_material=raw, packaging=pack, transport=tr, other=other, expenses=exp,
                surplus=surplus, margin=margin, breakeven_revenue=be_rev, safety_margin=safety,
                inventory_months=inv_months, risk=risk)


def compare(base: dict, sc: Scenario) -> dict:
    b, s = evaluate(base, Scenario()), evaluate(base, sc)
    drop = b["surplus"] - s["surplus"]
    alerts, actions = [], []
    if s["surplus"] < 0:
        alerts.append("loss")
    elif s["margin"] < 0.10:
        alerts.append("thin_margin")
    if b["surplus"] > 0 and drop / b["surplus"] > 0.25:
        alerts.append("big_drop")
    if s["expenses"] > 0 and s["raw_material"] / s["expenses"] > 0.5:
        alerts.append("raw_heavy")
    if sc.raw_pct > 0 or "raw_heavy" in alerts:
        actions += ["review_price", "collective_procurement"]
    if sc.packaging_pct > 0:
        actions.append("collective_procurement")
    if sc.demand_pct < 0:
        actions += ["diversify_buyers", "reduce_stock"]
    if sc.transport_pct > 0:
        actions.append("shared_transport")
    if s["surplus"] < 0:
        actions.append("reduce_cost")
    return dict(baseline=b, scenario=s, drop=drop, drop_pct=(drop / b["surplus"] if b["surplus"] > 0 else None),
                alerts=alerts, actions=list(dict.fromkeys(actions)))


def monte_carlo(base: dict, sc: Scenario, n: int = 2000, demand_sd: float = 12, raw_sd: float = 8, seed: int = 0) -> dict:
    rng = np.random.default_rng(seed)
    v = np.clip(1 + rng.normal(sc.demand_pct, demand_sd, n) / 100, 0, None)
    r = 1 + rng.normal(sc.raw_pct, raw_sd, n) / 100
    p = max(0.0, 1 + sc.price_pct / 100)
    rev = base["revenue"] * v * p
    exp = (base["raw_material"] * r + base["packaging"] * (1 + sc.packaging_pct / 100)
           + base["transport"] * (1 + sc.transport_pct / 100)) * v + base["other"]
    s = rev - exp
    return dict(samples=s, prob_loss=float((s < 0).mean()), p5=float(np.percentile(s, 5)),
                p50=float(np.percentile(s, 50)), p95=float(np.percentile(s, 95)))


def village_impact(sc: Scenario) -> pd.DataFrame:
    rows = []
    for bid in db.df("SELECT business_id FROM Businesses")["business_id"]:
        base = baseline(int(bid))
        if not base:
            continue
        c = compare(base, sc)
        rows.append(dict(business_id=bid, business=base["name"], category=base["category"],
                         surplus_now=c["baseline"]["surplus"], surplus_after=c["scenario"]["surplus"],
                         drop=c["drop"], margin_after=c["scenario"]["margin"], risk=c["scenario"]["risk"]))
    return pd.DataFrame(rows).sort_values("drop", ascending=False).reset_index(drop=True)
