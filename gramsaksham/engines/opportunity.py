"""AI Collective Opportunity Discovery: capacity pooling (linear programming) + collective procurement."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import linprog

import db
from engines import simulator

# Projection assumption: volume discount tiers on pooled spend (editable, NOT guaranteed).
DISCOUNT_TIERS = [(50000, 0.12), (25000, 0.08), (10000, 0.05)]


def allocate(units: pd.DataFrame, quantity: int, max_share: float = 1.0) -> dict:
    """Pure solver. units needs columns: business_id, cap, unit_cost. Minimises total cost subject to
    sum(x) >= quantity and 0 <= x_i <= min(cap_i, max_share*quantity)."""
    u = units[units["cap"] > 0].reset_index(drop=True).copy()
    if u.empty:
        return dict(feasible=False, shortfall=quantity, allocation=u.assign(units=[]), total_cost=0.0)
    ub = np.minimum(u["cap"].to_numpy(float), max_share * quantity)
    total_cap = float(ub.sum())
    if total_cap < quantity:
        return dict(feasible=False, shortfall=int(np.ceil(quantity - total_cap)), allocation=u.assign(units=0), total_cost=0.0)
    res = linprog(c=u["unit_cost"].to_numpy(float), A_ub=[-np.ones(len(u))], b_ub=[-quantity],
                  bounds=list(zip(np.zeros(len(u)), ub)), method="highs")
    if not res.success:
        return dict(feasible=False, shortfall=quantity, allocation=u.assign(units=0), total_cost=0.0)
    x = np.floor(res.x + 1e-9).astype(int)
    rem = int(quantity - x.sum())
    for i in np.argsort(u["unit_cost"].to_numpy()):          # hand out rounding remainder, cheapest first
        if rem <= 0:
            break
        add = int(min(rem, np.floor(ub[i]) - x[i]))
        x[i] += max(add, 0)
        rem -= max(add, 0)
    u["units"] = x
    u = u[u["units"] > 0].sort_values("units", ascending=False).reset_index(drop=True)
    u["cost"] = u["units"] * u["unit_cost"]
    return dict(feasible=True, shortfall=0, allocation=u, total_cost=float(u["cost"].sum()))


def producers(categories: list[str]) -> pd.DataFrame:
    q = ",".join("?" * len(categories))
    d = db.df(f"SELECT b.business_id, b.business_name, b.category, b.production_capacity cap, "
              f"COALESCE(AVG(p.production_cost),0) unit_cost, COALESCE(AVG(p.selling_price),0) price "
              f"FROM Businesses b LEFT JOIN Products p ON p.business_id=b.business_id "
              f"WHERE b.category IN ({q}) GROUP BY b.business_id", tuple(categories))
    util = []
    for r in d.itertuples():
        base = simulator.baseline(int(r.business_id))
        u = base["revenue"] / (r.cap * r.price) if base and r.cap and r.price else 0
        util.append(min(max(u, 0), 1))
    d["utilisation"] = util
    d["spare_cap"] = (d["cap"] * (1 - d["utilisation"])).round().astype(int)
    return d


def collective_order(categories: list[str], quantity: int, offered_price: float,
                     max_share: float = 0.5, capacity_basis: str = "full") -> dict:
    d = producers(categories)
    if capacity_basis == "spare":
        d["cap"] = d["spare_cap"]
    r = allocate(d[["business_id", "business_name", "category", "cap", "unit_cost"]], quantity, max_share)
    solo = d[d["cap"] >= quantity][["business_id", "business_name", "cap"]]
    r.update(quantity=quantity, revenue=quantity * offered_price, solo_capable=solo,
             total_capacity=int(d["cap"].sum()), n_candidates=int((d["cap"] > 0).sum()))
    r["margin"] = r["revenue"] - r["total_cost"] if r["feasible"] else None
    return r


def collective_procurement(min_businesses: int = 3) -> pd.DataFrame:
    r = db.df("SELECT r.resource_name, r.business_id, b.business_name, r.required_quantity q, r.unit_cost c "
              "FROM Resources r JOIN Businesses b USING(business_id) WHERE r.required_quantity>0")
    rows = []
    for name, g in r.groupby("resource_name"):
        if g["business_id"].nunique() < min_businesses:
            continue
        spend = float((g["q"] * g["c"]).sum())
        disc = next((d for th, d in DISCOUNT_TIERS if spend >= th), 0.0)
        rows.append(dict(resource=name, businesses=g["business_id"].nunique(), total_quantity=float(g["q"].sum()),
                         price_spread=f"₹{g['c'].min():.1f} – ₹{g['c'].max():.1f}", individual_cost=spend,
                         assumed_discount=disc, collective_cost=spend * (1 - disc), saving=spend * disc,
                         participants=list(g["business_id"].astype(int))))
    out = pd.DataFrame(rows)
    return out.sort_values("saving", ascending=False).reset_index(drop=True) if not out.empty else out
