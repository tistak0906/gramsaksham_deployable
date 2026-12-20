"""GramSaksham - AI-Powered Multilingual Rural Enterprise Intelligence & Economic Resilience Platform."""
import json

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import db
from engines import language as lang, opportunity as opp, schemes, simulator as sim, twin

st.set_page_config(page_title="GramSaksham", page_icon="🌾", layout="wide")


@st.cache_resource
def _init():
    db.init_db()
    return True


_init()

NAV = {"overview": ("Village Overview", "गाँव की तस्वीर"), "register": ("Business Registration", "व्यवसाय पंजीकरण"),
       "opps": ("Opportunity Discovery", "अवसर खोज"), "stress": ("Business Stress Testing", "जोखिम परीक्षण"),
       "schemes": ("Government Scheme Navigator", "सरकारी योजना सहायक"),
       "assistant": ("AI Insights & Voice Assistant", "AI सलाह और आवाज़ सहायक")}
RISK_ICON = {"High": "🔴", "Medium": "🟠", "Low": "🟢"}
inr = lambda v: f"₹{v:,.0f}"

# ------------------------------------------------------------------ sidebar
st.sidebar.title("🌾 GramSaksham")
st.sidebar.caption("Your Language. Your Business. Your Growth.")
language = st.sidebar.selectbox("Language / भाषा", list(lang.LANGUAGES), index=0,
                                format_func=lambda n: f"{n} ({lang.LANGUAGES[n][2]})")
ui_hi = lang.effective_code(language)[0] == "hi"
page = st.sidebar.radio("Menu", list(NAV), format_func=lambda k: NAV[k][1] if ui_hi else NAV[k][0])
if not lang.effective_code(language)[1]:
    st.sidebar.info(f"{language} is planned. The prototype currently responds in Hindi and English.")

biz_all = db.df("SELECT business_id, business_name, category, preferred_language FROM Businesses ORDER BY business_name")
choice = st.sidebar.selectbox("My business", biz_all["business_id"], index=None, placeholder="Choose a business",
                              format_func=lambda i: f"{biz_all.set_index('business_id').loc[i, 'business_name']} "
                                                    f"({biz_all.set_index('business_id').loc[i, 'category']})")
my_biz = int(choice) if choice is not None else None
st.sidebar.warning("⚠️ All data shown is **simulated** demonstration data. Savings and risk figures are projections, "
                   "not guaranteed outcomes.")

# ------------------------------------------------------------------ 1. Village overview
if page == "overview":
    st.title("Village Overview — Economic Digital Twin")
    s = twin.summary()
    imp = sim.village_impact(sim.Scenario(raw_pct=20))
    base_rows = sim.village_impact(sim.Scenario())
    c = st.columns(5)
    c[0].metric("Registered businesses", s["n_businesses"])
    c[1].metric("Village monthly revenue", inr(s["monthly_revenue"]))
    c[2].metric("Monthly production capacity", f"{s['total_capacity']:,}")
    c[3].metric("Business relationships", s["n_edges"])
    c[4].metric("At high risk today", int((base_rows["risk"] == "High").sum()))

    l, r = st.columns(2)
    with l:
        fig = px.bar(s["by_category"], x="category", y="businesses", color="category",
                     color_discrete_map=twin.CAT_COLORS, title="Businesses by category")
        fig.update_layout(showlegend=False, height=340, margin=dict(t=40, b=0))
        st.plotly_chart(fig, width="stretch")
    with r:
        rev = db.df("SELECT b.category, AVG(m.rev) monthly_revenue FROM Businesses b JOIN "
                    "(SELECT business_id, transaction_date, SUM(revenue) rev FROM Transactions GROUP BY 1,2) m "
                    "USING(business_id) GROUP BY b.category")
        rev["monthly_revenue"] = rev["monthly_revenue"] * s["by_category"].set_index("category").loc[rev["category"], "businesses"].values
        fig = px.pie(rev, names="category", values="monthly_revenue", hole=0.45, color="category",
                     color_discrete_map=twin.CAT_COLORS, title="Share of village revenue")
        fig.update_layout(height=340, margin=dict(t=40, b=0))
        st.plotly_chart(fig, width="stretch")

    st.subheader("Business relationship network")
    kinds = st.multiselect("Show relationships", list(twin.EDGE_STYLE), default=["supplies", "sells_to"])
    st.plotly_chart(twin.network_figure(twin.build_graph(), tuple(kinds)), width="stretch")
    st.caption("Bigger dots = higher capacity. 'shared resource' = businesses buying the same inputs (collective procurement candidates).")
    st.write("**Most connected businesses (hubs):** " + "; ".join(f"{n} ({c_})" for n, c_, _ in s["hubs"]))

    st.subheader("Vulnerability indicators — if raw material costs rise 20%")
    show = imp.head(10).assign(risk=lambda d: d["risk"].map(lambda x: f"{RISK_ICON[x]} {x}"))
    st.dataframe(show[["business", "category", "surplus_now", "surplus_after", "drop", "risk"]].style.format(
        {"surplus_now": inr, "surplus_after": inr, "drop": inr}), width="stretch", hide_index=True)
    st.write(f"Potential collaborations saved so far: **{len(db.df('SELECT 1 FROM Collaborations'))}**")

# ------------------------------------------------------------------ 2. Registration
elif page == "register":
    st.title("Business Registration")
    cats = list(db.CFG)
    with st.form("reg"):
        a, b = st.columns(2)
        name = a.text_input("Business name *")
        owner = b.text_input("Owner identifier (no Aadhaar/ID numbers please)")
        category = a.selectbox("Category", cats)
        location = b.text_input("Location / hamlet", "Rampur")
        pref = a.selectbox("Preferred language", list(lang.LANGUAGES))
        capacity = b.number_input("Production capacity (units per month)", 0, 100000, 200)
        st.markdown("**Main product**")
        p1, p2, p3, p4 = st.columns(4)
        pname = p1.text_input("Product name")
        price = p2.number_input("Selling price (₹)", 0.0, 100000.0, 100.0)
        cost = p3.number_input("Production cost (₹)", 0.0, 100000.0, 50.0)
        qty = p4.number_input("Stock available", 0, 100000, 50)
        st.markdown("**Typical monthly money (₹)**")
        m = st.columns(5)
        revenue = m[0].number_input("Revenue", 0, 10_000_000, 20000)
        raw = m[1].number_input("Raw material", 0, 10_000_000, 8000)
        pack = m[2].number_input("Packaging", 0, 10_000_000, 3000)
        trn = m[3].number_input("Transport", 0, 10_000_000, 1000)
        oth = m[4].number_input("Other", 0, 10_000_000, 1000)
        st.markdown("**Key input resource (optional)**")
        r1, r2, r3 = st.columns(3)
        rname = r1.text_input("Resource (e.g. Glass jars)")
        rqty = r2.number_input("Monthly quantity needed", 0.0, 1e7, 0.0)
        rcost = r3.number_input("Unit cost (₹)", 0.0, 1e6, 0.0)
        ok = st.form_submit_button("Register business")
    if ok:
        if not name.strip():
            st.error("Business name is required.")
        else:
            bid = db.add_business(name.strip(), owner, category, location, pref, capacity, pname or "Main product",
                                  price, cost, qty, revenue, raw, pack, trn, oth, (rname, rqty, rcost))
            st.success(f"Registered '{name}' (ID {bid}). Estimated monthly surplus: {inr(revenue - raw - pack - trn - oth)}.")
    st.subheader("Registered businesses")
    st.dataframe(db.df("SELECT business_id, business_name, category, location, preferred_language, production_capacity "
                       "FROM Businesses ORDER BY business_id DESC"), width="stretch", hide_index=True)

# ------------------------------------------------------------------ 3. Opportunity discovery
elif page == "opps":
    st.title("Opportunity Discovery")
    t1, t2, t3, t4 = st.tabs(["Collective order fulfilment", "Collective procurement", "Complementary matches", "Saved proposals"])
    with t1:
        st.write("A buyer wants a bulk order. Can independent businesses fulfil it together at the lowest cost?")
        a, b, c_, d = st.columns(4)
        fam = a.selectbox("Product family", ["All packaged food"] + db.FOOD)
        qty = b.number_input("Order quantity (packets)", 50, 20000, 500, step=50)
        offer = c_.number_input("Offered price per packet (₹)", 1.0, 5000.0, 80.0)
        share = d.slider("Max share of order per business", 0.2, 1.0, 0.4, 0.05,
                         help="Lower values spread work across more businesses.")
        basis = st.radio("Capacity basis", ["full", "spare"], horizontal=True,
                         format_func=lambda x: "Full monthly capacity" if x == "full" else "Spare capacity only (capacity not already used)")
        cats = db.FOOD if fam == "All packaged food" else [fam]
        r = opp.collective_order(cats, int(qty), offer, share, basis)
        if not r["solo_capable"].empty:
            st.info(f"{len(r['solo_capable'])} business(es) could do this alone, but pooling may spread the work and risk.")
        if r["feasible"]:
            al = r["allocation"]
            st.success(f"✅ Feasible: {len(al)} businesses can together produce {qty:,} packets. "
                       f"Estimated production cost {inr(r['total_cost'])} → projected margin {inr(r['margin'])} at ₹{offer:g}/packet.")
            st.dataframe(al.rename(columns={"business_name": "Business", "cap": "Capacity", "unit_cost": "Cost/packet",
                                            "units": "Allocated packets", "cost": "Est. cost"})
                         [["Business", "category", "Capacity", "Allocated packets", "Cost/packet", "Est. cost"]]
                         .style.format({"Cost/packet": "₹{:.1f}", "Est. cost": inr}), width="stretch", hide_index=True)
            fig = px.bar(al, x="business_name", y=["cap", "units"], barmode="group",
                         labels={"value": "Packets", "business_name": ""}, title="Capacity vs allocated production")
            st.plotly_chart(fig, width="stretch")
            if st.button("Save as proposal (needs human confirmation)"):
                db.save_collaboration(list(al["business_id"]), "Collective order fulfilment", r["total_cost"], qty)
                st.success("Saved as a *proposed* collaboration. No business is committed until its owner confirms.")
        else:
            st.error(f"Not feasible with current constraints. Shortfall: {r['shortfall']:,} packets "
                     f"(pooled capacity {r['total_capacity']:,}). Try raising the max share or using full capacity.")
    with t2:
        st.write("Businesses buying the same inputs separately could pool purchases.")
        st.caption("Savings use assumed volume-discount tiers on pooled spend (5% ≥ ₹10k, 8% ≥ ₹25k, 12% ≥ ₹50k). "
                   "These are projections to be verified with real supplier quotes.")
        mb = st.slider("Minimum businesses buying the same item", 2, 10, 3)
        p = opp.collective_procurement(mb)
        if p.empty:
            st.info("No shared purchasing opportunities found.")
        else:
            st.metric("Projected monthly saving across all opportunities", inr(p["saving"].sum()))
            st.dataframe(p.drop(columns="participants").rename(columns=str.title).style.format(
                {"Individual_Cost": inr, "Collective_Cost": inr, "Saving": inr, "Assumed_Discount": "{:.0%}", "Total_Quantity": "{:,.0f}"}),
                width="stretch", hide_index=True)
            pick = st.selectbox("Save a proposal for", p["resource"])
            if st.button("Save procurement proposal"):
                row = p[p["resource"] == pick].iloc[0]
                db.save_collaboration(row["participants"], f"Collective procurement: {pick}", row["collective_cost"], row["total_quantity"])
                st.success("Saved as a proposal awaiting human confirmation.")
    with t3:
        G = twin.build_graph()
        sup = [(u, v) for u, v, d in G.edges(data=True) if d["kind"] == "supplies"]
        st.write(f"**{len(sup)}** supplier ↔ producer links and "
                 f"**{sum(1 for *_, d in G.edges(data=True) if d['kind'] == 'sells_to')}** producer ↔ retailer links found.")
        rows = []
        for cat in db.df("SELECT DISTINCT category FROM Businesses")["category"]:
            ids = [n for n, d in G.nodes(data=True) if d["category"] == cat]
            rows.append(dict(category=cat, businesses=len(ids), avg_connections=round(sum(G.degree(i) for i in ids) / len(ids), 1),
                             capacity=sum(G.nodes[i]["capacity"] for i in ids)))
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
        st.plotly_chart(twin.network_figure(G, ("supplies", "sells_to")), width="stretch")
    with t4:
        col = db.df("SELECT * FROM Collaborations ORDER BY collaboration_id DESC")
        st.dataframe(col, width="stretch", hide_index=True) if len(col) else st.info("No proposals saved yet.")

# ------------------------------------------------------------------ 4. Stress testing
elif page == "stress":
    st.title("Business Stress Testing")
    mode = st.radio("Scope", ["One business", "Whole village"], horizontal=True)
    preset = st.selectbox("Start from a scenario", ["Custom"] + list(sim.PRESETS))
    p = sim.PRESETS.get(preset, sim.Scenario())
    c = st.columns(5)
    sc = sim.Scenario(
        raw_pct=c[0].slider("Raw material cost %", -30, 100, int(p.raw_pct), key=f"r{preset}"),
        packaging_pct=c[1].slider("Packaging cost %", -30, 100, int(p.packaging_pct), key=f"k{preset}"),
        transport_pct=c[2].slider("Transport cost %", -30, 100, int(p.transport_pct), key=f"t{preset}"),
        demand_pct=c[3].slider("Demand %", -80, 50, int(p.demand_pct), key=f"d{preset}"),
        price_pct=c[4].slider("Selling price %", -30, 50, int(p.price_pct), key=f"p{preset}"))
    with st.expander("Model assumptions"):
        st.markdown("- Raw material, packaging and transport costs scale with sales volume.\n- 'Other' expenses are fixed.\n"
                    "- Baseline = average of the last 3 recorded months.\n- Monte Carlo adds random variation (demand ±12%, raw material ±8%) around your scenario.")
    if mode == "Whole village":
        imp = sim.village_impact(sc)
        st.metric("Businesses that would run at a loss", int((imp["surplus_after"] < 0).sum()), delta=None)
        st.dataframe(imp.drop(columns="business_id").assign(risk=imp["risk"].map(lambda x: f"{RISK_ICON[x]} {x}")).style.format(
            {"surplus_now": inr, "surplus_after": inr, "drop": inr, "margin_after": "{:.0%}"}), width="stretch", hide_index=True)
    elif my_biz is None:
        st.info("Choose your business in the sidebar.")
    else:
        base = sim.baseline(my_biz)
        res = sim.compare(base, sc)
        b, s = res["baseline"], res["scenario"]
        m = st.columns(4)
        m[0].metric("Monthly surplus", inr(s["surplus"]), delta=inr(-res["drop"]) if res["drop"] else None)
        m[1].metric("Profit margin", f"{s['margin']:.0%}", delta=f"{(s['margin'] - b['margin']) * 100:.1f} pts" if res["drop"] else None)
        m[2].metric("Break-even revenue", inr(s["breakeven_revenue"]) if s["breakeven_revenue"] != float("inf") else "Not reachable")
        m[3].metric("Risk", f"{RISK_ICON[s['risk']]} {s['risk']}")
        keys = ["revenue", "raw_material", "packaging", "transport", "other", "surplus"]
        fig = go.Figure([go.Bar(name="Now", x=keys, y=[b[k] for k in keys]), go.Bar(name="Scenario", x=keys, y=[s[k] for k in keys])])
        fig.update_layout(barmode="group", height=340, margin=dict(t=10, b=0), yaxis_title="₹ per month")
        st.plotly_chart(fig, width="stretch")
        if s["inventory_months"] is not None:
            st.caption(f"Working-capital indicator: stock on hand ≈ {s['inventory_months']:.1f} months of expenses. "
                       f"Safety margin above break-even: {'n/a' if s['safety_margin'] is None else f'{s['safety_margin']:.0%}'}.")
        M = lang.MSG[lang.effective_code(language)[0]]
        ALERT = {"loss": "Business would make a loss.", "thin_margin": "Margin is below 10%.",
                 "big_drop": "Surplus falls by more than 25%.", "raw_heavy": "Raw material is over half of all expenses."}
        for a in res["alerts"]:
            st.warning(ALERT[a])
        if res["actions"]:
            st.markdown("**Suggested actions:**\n" + "\n".join(f"- {M['ACT'][a]}" for a in res["actions"]))
        mc = sim.monte_carlo(base, sc)
        h = px.histogram(x=mc["samples"], nbins=40, labels={"x": "Monthly surplus (₹)"}, title="Monte Carlo: range of possible monthly surplus")
        h.add_vline(x=0, line_dash="dash", line_color="red")
        h.update_layout(height=300, showlegend=False, margin=dict(t=40, b=0))
        st.plotly_chart(h, width="stretch")
        st.write(f"Chance of a monthly loss: **{mc['prob_loss']:.0%}** · typical surplus {inr(mc['p50'])} · bad month (5th percentile) {inr(mc['p5'])}")
        if st.button("Save this simulation"):
            db.save_simulation(my_biz, preset, sc.__dict__, dict(surplus=s["surplus"], risk=s["risk"]))
            st.success("Saved.")

# ------------------------------------------------------------------ 6. Government Scheme Navigator
elif page == "schemes":
    st.title("Government Scheme Navigator")
    meta = schemes.load()
    st.info("This screen helps you **discover** schemes worth checking. It cannot confirm that you are eligible or will be approved. "
            "Rules, amounts and whether a scheme is open change; confirm on the official portal or with the authority. "
            + meta["_meta"]["documents_note"])
    default_cat = None
    if my_biz is not None:
        default_cat = biz_all.set_index("business_id").loc[my_biz, "category"]
    cats = list(db.CFG)
    a, b = st.columns(2)
    category = a.selectbox("Business category", cats, index=cats.index(default_cat) if default_cat in cats else 0)
    new_unit = b.radio("Are you planning a NEW unit, or already running?", ["Already running", "Planning a new unit"],
                       horizontal=True) == "Planning a new unit"
    c1, c2, c3 = st.columns(3)
    woman = c1.checkbox("Woman-led business")
    shg = c2.checkbox("Member of a self-help group (SHG)")
    rural = c3.checkbox("Located in a rural area", value=True)
    cost = st.number_input("Project / loan amount you are thinking about (₹, optional)", 0, 100_000_000, 0, step=50_000)
    results = schemes.match(category, woman, shg, new_unit, rural, float(cost))
    FIT = {"worth_checking": "🟢 Worth checking", "check_conditions": "🟠 Check conditions", "unlikely": "⚪ Unlikely to apply"}
    for r in results:
        sc = r["scheme"]
        title = sc["name_hi"] if ui_hi else sc["name"]
        with st.expander(f"{FIT[r['fit']]} — {title}", expanded=r["fit"] == "worth_checking"):
            st.caption(f"{sc['ministry']} · {sc['kind']}")
            st.write(sc["benefit_hi"] if ui_hi else sc["benefit_en"])
            for why in r["reasons"]:
                st.write("• " + why)
            if r["estimate"]:
                st.success(r["estimate"])
            st.markdown("**Key conditions**\n" + "\n".join(f"- {x}" for x in sc["conditions_en"]))
            st.markdown("**Confirm before applying**\n" + "\n".join(f"- {x}" for x in sc["verify_en"]))
            st.markdown(f"[Official portal]({sc['official_url']})  ·  Sources: " + ", ".join(f"[{i + 1}]({u})" for i, u in enumerate(sc["sources"])))
            age = schemes.age_days(sc)
            stale = schemes.is_stale(sc)
            (st.warning if stale else st.caption)(
                f"Information last verified {sc['last_verified']} ({age} days ago)." + (" Re-check before relying on it." if stale else ""))

# ------------------------------------------------------------------ 5. Assistant
else:
    st.title("AI Insights & Voice Assistant")
    st.caption("Ask in Hindi (Devanagari or Roman) or English. Example: *Mere business mein kacche maal ka kharcha 20 pratishat badh gaya hai. Ab mujhe kya karna chahiye?*")
    if "chat" not in st.session_state:
        st.session_state.chat = []
    ex = st.columns(5)
    prompts = ["Mujhe apne business ka munafa samajhna hai.", "Maal banane mein kitna kharcha hua?",
               "Mere business mein kacche maal ka kharcha 20 pratishat badh gaya hai. Ab mujhe kya karna chahiye?",
               "Mujhe 500 ka bada order mila hai.", "Paise kam pad rahe hain."]
    clicked = None
    for col, q in zip(ex, prompts):
        if col.button(q[:28] + "…", help=q):
            clicked = q
    audio = st.audio_input("🎤 Speak (needs BHASHINI_* or GEMINI_API_KEY for speech-to-text)") if hasattr(st, "audio_input") else None
    spoken = None
    if audio is not None and st.session_state.get("last_audio") != audio.size:
        st.session_state.last_audio = audio.size
        spoken = lang.transcribe(audio.getvalue(), language)
        if not spoken:
            st.warning("Could not transcribe audio (speech-to-text provider not configured). Please type your question.")
    typed = st.chat_input("Type your question")
    q = clicked or spoken or typed
    if q:
        out = lang.answer(q, language, my_biz)
        reply = lang.gemini_polish(out["reply"], language) if st.session_state.get("polish") else out["reply"]
        st.session_state.chat.append(dict(q=q, reply=reply, intent=out["intent"], notice=out["notice"],
                                          audio=lang.speak(reply, out["spoken_lang"])))
    st.sidebar.checkbox("Simplify replies with Gemini", key="polish", help="Requires GEMINI_API_KEY")
    for turn in st.session_state.chat[-6:]:
        with st.chat_message("user"):
            st.write(turn["q"])
        with st.chat_message("assistant"):
            if turn["notice"]:
                st.caption(turn["notice"])
            st.write(turn["reply"])
            st.caption(f"Understood as: {turn['intent']}")
            if turn["audio"]:
                st.audio(turn["audio"], format="audio/wav" if turn["audio"][:4] == b"RIFF" else "audio/mp3")
