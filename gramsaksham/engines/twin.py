"""Village Economic Digital Twin: business relationship graph + village-level statistics."""
from __future__ import annotations

import networkx as nx
import pandas as pd
import plotly.graph_objects as go

import db

FOOD = db.FOOD
CAT_COLORS = {"Pickle": "#d97706", "Papad": "#ca8a04", "Masala": "#dc2626", "Namkeen": "#ea580c",
              "Packaging Supplier": "#2563eb", "Retailer": "#7c3aed", "Dairy": "#0891b2",
              "Tailoring": "#db2777", "Handicrafts": "#16a34a"}
EDGE_STYLE = {"shared_resource": ("#cbd5e1", 0.6), "supplies": ("#2563eb", 1.2), "sells_to": ("#7c3aed", 1.0)}


def build_graph() -> nx.Graph:
    biz = db.df("SELECT business_id, business_name, category, location, production_capacity FROM Businesses")
    res = db.df("SELECT business_id, resource_name FROM Resources WHERE required_quantity>0")
    G = nx.Graph()
    for r in biz.itertuples():
        G.add_node(int(r.business_id), name=r.business_name, category=r.category,
                   location=r.location, capacity=int(r.production_capacity))
    for _, grp in res.groupby("resource_name"):
        ids = sorted(set(int(i) for i in grp["business_id"]))
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                G.add_edge(a, b, kind="shared_resource")
    cats = biz.groupby("category")["business_id"].apply(list).to_dict()
    for sup in cats.get("Packaging Supplier", []):
        for cat in FOOD:
            for f in cats.get(cat, []):
                G.add_edge(int(sup), int(f), kind="supplies")
    for cat in FOOD:
        for f in cats.get(cat, []):
            for rt in cats.get("Retailer", []):
                G.add_edge(int(f), int(rt), kind="sells_to")
    return G


def summary() -> dict:
    biz = db.df("SELECT * FROM Businesses")
    rev = db.df("SELECT business_id, AVG(revenue) r FROM (SELECT business_id, transaction_date, SUM(revenue) revenue "
                "FROM Transactions GROUP BY business_id, transaction_date) GROUP BY business_id")
    G = build_graph()
    cent = nx.degree_centrality(G)
    hubs = sorted(cent.items(), key=lambda x: -x[1])[:5]
    return dict(n_businesses=len(biz), total_capacity=int(biz["production_capacity"].sum()),
                monthly_revenue=float(rev["r"].sum()), n_edges=G.number_of_edges(),
                by_category=biz.groupby("category").agg(businesses=("business_id", "count"),
                                                        capacity=("production_capacity", "sum")).reset_index(),
                hubs=[(G.nodes[i]["name"], G.nodes[i]["category"], round(c, 2)) for i, c in hubs])


def network_figure(G: nx.Graph, kinds=("supplies", "sells_to")) -> go.Figure:
    pos = nx.spring_layout(G, seed=7, k=0.45)
    fig = go.Figure()
    for kind, (color, w) in EDGE_STYLE.items():
        if kind not in kinds:
            continue
        xs, ys = [], []
        for a, b, d in G.edges(data=True):
            if d["kind"] == kind:
                xs += [pos[a][0], pos[b][0], None]
                ys += [pos[a][1], pos[b][1], None]
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", line=dict(color=color, width=w), opacity=0.35,
                                 name=kind.replace("_", " "), hoverinfo="skip"))
    for cat, col in CAT_COLORS.items():
        ids = [n for n, d in G.nodes(data=True) if d["category"] == cat]
        if not ids:
            continue
        fig.add_trace(go.Scatter(
            x=[pos[i][0] for i in ids], y=[pos[i][1] for i in ids], mode="markers", name=cat,
            marker=dict(color=col, size=[10 + G.nodes[i]["capacity"] / 60 for i in ids], line=dict(width=1, color="white")),
            text=[f"{G.nodes[i]['name']}<br>{cat}<br>Capacity: {G.nodes[i]['capacity']}" for i in ids], hoverinfo="text"))
    fig.update_layout(height=520, margin=dict(l=0, r=0, t=10, b=0), xaxis=dict(visible=False), yaxis=dict(visible=False),
                      legend=dict(orientation="h", y=-0.05), plot_bgcolor="rgba(0,0,0,0)")
    return fig
