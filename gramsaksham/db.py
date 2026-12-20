"""SQLite data layer for GramSaksham: schema, helpers and simulated village seed data.

ALL SEED DATA IS SIMULATED. It is not based on real businesses.
"""
from __future__ import annotations

import json
import random
import sqlite3
from datetime import date
from pathlib import Path

import pandas as pd

import os
import tempfile


def _db_path() -> Path:
    """DB location: $GRAMSAKSHAM_DB if set, else ./data/, falling back to a temp dir if the app folder is read-only."""
    if os.environ.get("GRAMSAKSHAM_DB"):
        return Path(os.environ["GRAMSAKSHAM_DB"])
    p = Path(__file__).parent / "data"
    try:
        p.mkdir(parents=True, exist_ok=True)
        if os.access(p, os.W_OK):
            return p / "gramsaksham.db"
    except OSError:
        pass
    return Path(tempfile.gettempdir()) / "gramsaksham.db"


DB_PATH = _db_path()

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS Businesses (
    business_id INTEGER PRIMARY KEY AUTOINCREMENT,
    business_name TEXT NOT NULL,
    owner_identifier TEXT,
    category TEXT NOT NULL,
    location TEXT,
    preferred_language TEXT DEFAULT 'Hindi',
    production_capacity INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS Products (
    product_id INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id INTEGER NOT NULL REFERENCES Businesses(business_id) ON DELETE CASCADE,
    product_name TEXT NOT NULL,
    selling_price REAL,
    production_cost REAL,
    available_quantity INTEGER
);
CREATE TABLE IF NOT EXISTS Transactions (
    transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id INTEGER NOT NULL REFERENCES Businesses(business_id) ON DELETE CASCADE,
    transaction_date TEXT NOT NULL,
    revenue REAL DEFAULT 0,
    expenses REAL DEFAULT 0,
    transaction_type TEXT NOT NULL  -- sale | raw_material | packaging | transport | other
);
CREATE TABLE IF NOT EXISTS Resources (
    resource_id INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id INTEGER NOT NULL REFERENCES Businesses(business_id) ON DELETE CASCADE,
    resource_name TEXT NOT NULL,
    required_quantity REAL,
    available_quantity REAL,
    unit_cost REAL
);
CREATE TABLE IF NOT EXISTS Collaborations (
    collaboration_id INTEGER PRIMARY KEY AUTOINCREMENT,
    participating_businesses TEXT,   -- JSON list of business_ids
    opportunity_type TEXT,
    estimated_cost REAL,
    estimated_capacity REAL,
    status TEXT DEFAULT 'Proposed - awaiting human confirmation'
);
CREATE TABLE IF NOT EXISTS Simulations (
    simulation_id INTEGER PRIMARY KEY AUTOINCREMENT,
    business_id INTEGER REFERENCES Businesses(business_id) ON DELETE CASCADE,
    scenario_type TEXT,
    changed_assumptions TEXT,
    estimated_result TEXT
);
"""

FOOD = ["Pickle", "Papad", "Masala", "Namkeen"]

# n = number of businesses, prod = (name, price/packet, cost/packet), cap = packets/month
CFG = {
    "Pickle": dict(n=11, words=["Achar", "Pickles", "Foods"], cap=(120, 400),
                   prod=[("Mango Pickle", 120, 55), ("Mixed Pickle", 110, 50), ("Lemon Pickle", 100, 46)],
                   res=[("Glass jars", 22, 1.0), ("Mustard oil", 140, 0.12), ("Spices", 300, 0.06)]),
    "Papad": dict(n=9, words=["Papad", "Papad Udyog", "Home Foods"], cap=(150, 450),
                  prod=[("Moong Papad", 60, 28), ("Urad Papad", 55, 26)],
                  res=[("Plastic pouches", 2.6, 1.0), ("Lentil flour", 85, 0.25)]),
    "Masala": dict(n=6, words=["Masale", "Spices", "Masala Works"], cap=(100, 350),
                   prod=[("Garam Masala", 90, 42), ("Chaat Masala", 70, 33)],
                   res=[("Plastic pouches", 2.6, 1.0), ("Spices", 300, 0.08)]),
    "Namkeen": dict(n=4, words=["Namkeen", "Snacks", "Bhandar"], cap=(120, 380),
                    prod=[("Bhujia", 80, 38), ("Mixture", 75, 36)],
                    res=[("Plastic pouches", 2.6, 1.0), ("Edible oil", 130, 0.15)]),
    "Packaging Supplier": dict(n=4, words=["Packaging", "Pack Works", "Containers"], cap=(500, 1500),
                               prod=[("Pouch bundle", 2.6, 1.8)],
                               res=[("Plastic granules", 95, 40.0), ("Cartons", 14, 20.0)], rev=(30000, 60000)),
    "Retailer": dict(n=4, words=["General Store", "Kirana", "Mart"], cap=(0, 0),
                     prod=[("Assorted goods", 100, 78)], res=[("Cartons", 14, 15.0)], rev=(40000, 90000)),
    "Dairy": dict(n=4, words=["Dairy", "Doodh Kendra", "Milk Centre"], cap=(60, 200),
                  prod=[("Ghee jar", 650, 480), ("Paneer pack", 320, 240)],
                  res=[("Milk cans", 650, 2.0), ("Cartons", 14, 10.0)], rev=(20000, 45000)),
    "Tailoring": dict(n=4, words=["Tailors", "Silai Centre", "Boutique"], cap=(30, 90),
                      prod=[("Stitched suit", 900, 520)],
                      res=[("Fabric rolls", 1800, 1.0), ("Thread cones", 45, 6.0)], rev=(12000, 30000)),
    "Handicrafts": dict(n=4, words=["Crafts", "Kala Kendra", "Handicrafts"], cap=(30, 120),
                        prod=[("Bamboo basket", 350, 170)],
                        res=[("Bamboo bundles", 350, 3.0), ("Cartons", 14, 8.0)], rev=(10000, 28000)),
}
NAMES = ["Lakshmi", "Sita", "Radha", "Meena", "Sunita", "Kavita", "Geeta", "Anita", "Pooja", "Rekha",
         "Savitri", "Durga", "Kamla", "Sarla", "Usha", "Bimla", "Parvati", "Shanti", "Gulab", "Champa",
         "Ramesh", "Suresh", "Mahesh", "Dinesh", "Harpreet", "Jaswant", "Mohan", "Kishan", "Balbir", "Sohan"]
HAMLETS = ["Rampur", "Sundarpur", "Keshavpura", "Nai Basti", "Devgarh"]
LANGS = ["Hindi"] * 7 + ["Punjabi"] * 2 + ["Marathi"]


def conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.execute("PRAGMA foreign_keys = ON")
    return c


def df(sql: str, params: tuple = ()) -> pd.DataFrame:
    with conn() as c:
        return pd.read_sql_query(sql, c, params=params)


def execute(sql: str, params: tuple = ()) -> int:
    c = conn()
    try:
        cur = c.execute(sql, params)
        c.commit()
        return cur.lastrowid
    finally:
        c.close()


def month_starts(n: int = 6) -> list[str]:
    today = date.today()
    y, m = today.year, today.month
    out = []
    for _ in range(n):
        out.append(f"{y:04d}-{m:02d}-01")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return out[::-1]


def init_db(seed: bool = True, reset: bool = False) -> None:
    if reset and DB_PATH.exists():
        DB_PATH.unlink()
    c = conn()
    c.executescript(SCHEMA)
    c.commit()
    n = c.execute("SELECT COUNT(*) FROM Businesses").fetchone()[0]
    c.close()
    if seed and n == 0:
        seed_village()


def seed_village(seed: int = 42) -> None:
    rnd = random.Random(seed)
    c = conn()
    months = month_starts(6)
    used = set()
    for cat, cfg in CFG.items():
        for _ in range(cfg["n"]):
            while True:
                nm = f"{rnd.choice(NAMES)} {rnd.choice(cfg['words'])}"
                if nm not in used:
                    used.add(nm)
                    break
            cap = rnd.randint(*cfg["cap"]) if cfg["cap"][1] else 0
            cur = c.execute(
                "INSERT INTO Businesses(business_name, owner_identifier, category, location, preferred_language, production_capacity)"
                " VALUES (?,?,?,?,?,?)",
                (nm, f"OWN-{rnd.randint(1000, 9999)}", cat, rnd.choice(HAMLETS), rnd.choice(LANGS), cap))
            bid = cur.lastrowid

            prods = rnd.sample(cfg["prod"], k=min(len(cfg["prod"]), rnd.randint(1, 2)))
            avg_price = 0
            for pn, price, cost in prods:
                price *= rnd.uniform(0.95, 1.08)
                cost *= rnd.uniform(0.93, 1.1)
                avg_price += price / len(prods)
                c.execute("INSERT INTO Products(business_id, product_name, selling_price, production_cost, available_quantity)"
                          " VALUES (?,?,?,?,?)", (bid, pn, round(price, 1), round(cost, 1), rnd.randint(10, 120)))

            if cat in FOOD:
                monthly_rev = cap * avg_price * rnd.uniform(0.6, 0.9)
            else:
                monthly_rev = rnd.uniform(*cfg["rev"])
            raw_r, pack_r = rnd.uniform(0.40, 0.55), rnd.uniform(0.08, 0.14)
            tr_r, oth_r = rnd.uniform(0.05, 0.10), rnd.uniform(0.08, 0.14)
            for ms in months:
                f = rnd.uniform(0.9, 1.1)
                rev = monthly_rev * f
                c.execute("INSERT INTO Transactions(business_id, transaction_date, revenue, expenses, transaction_type)"
                          " VALUES (?,?,?,?,?)", (bid, ms, round(rev), 0, "sale"))
                for t, r in (("raw_material", raw_r), ("packaging", pack_r), ("transport", tr_r), ("other", oth_r)):
                    c.execute("INSERT INTO Transactions(business_id, transaction_date, revenue, expenses, transaction_type)"
                              " VALUES (?,?,?,?,?)", (bid, ms, 0, round(rev * r * rnd.uniform(0.95, 1.05)), t))

            for rn, base_cost, per_cap in cfg["res"]:
                req = max(5, round((cap if cap else 100) * per_cap * rnd.uniform(0.6, 0.9))) if per_cap >= 1 else \
                    max(5, round(cap * per_cap * rnd.uniform(0.6, 1.2)))
                if cat in ("Packaging Supplier", "Dairy", "Tailoring", "Handicrafts", "Retailer"):
                    req = round(per_cap * rnd.uniform(8, 40)) if per_cap >= 1 else req
                c.execute("INSERT INTO Resources(business_id, resource_name, required_quantity, available_quantity, unit_cost)"
                          " VALUES (?,?,?,?,?)",
                          (bid, rn, req, round(req * rnd.uniform(0.1, 0.5)), round(base_cost * rnd.uniform(0.9, 1.12), 2)))
    c.commit()
    c.close()


def add_business(name, owner, category, location, language, capacity, product, price, cost, qty,
                 revenue, raw, packaging, transport, other, resource=None) -> int:
    c = conn()
    try:
        bid = c.execute(
            "INSERT INTO Businesses(business_name, owner_identifier, category, location, preferred_language, production_capacity)"
            " VALUES (?,?,?,?,?,?)", (name, owner, category, location, language, int(capacity))).lastrowid
        c.execute("INSERT INTO Products(business_id, product_name, selling_price, production_cost, available_quantity)"
                  " VALUES (?,?,?,?,?)", (bid, product, price, cost, int(qty)))
        ms = month_starts(1)[0]
        c.execute("INSERT INTO Transactions(business_id, transaction_date, revenue, expenses, transaction_type) VALUES (?,?,?,?,?)",
                  (bid, ms, revenue, 0, "sale"))
        for t, v in (("raw_material", raw), ("packaging", packaging), ("transport", transport), ("other", other)):
            c.execute("INSERT INTO Transactions(business_id, transaction_date, revenue, expenses, transaction_type) VALUES (?,?,?,?,?)",
                      (bid, ms, 0, v, t))
        if resource and resource[0]:
            c.execute("INSERT INTO Resources(business_id, resource_name, required_quantity, available_quantity, unit_cost)"
                      " VALUES (?,?,?,?,?)", (bid, resource[0], resource[1], 0, resource[2]))
        c.commit()
        return bid
    finally:
        c.close()


def save_collaboration(participants: list[int], kind: str, cost: float, capacity: float) -> int:
    return execute(
        "INSERT INTO Collaborations(participating_businesses, opportunity_type, estimated_cost, estimated_capacity)"
        " VALUES (?,?,?,?)", (json.dumps([int(p) for p in participants]), kind, float(cost), float(capacity)))


def save_simulation(business_id: int, scenario_type: str, assumptions: dict, result: dict) -> int:
    return execute("INSERT INTO Simulations(business_id, scenario_type, changed_assumptions, estimated_result) VALUES (?,?,?,?)",
                   (int(business_id), scenario_type, json.dumps(assumptions), json.dumps(result)))
