# GramSaksham — Your Language. Your Business. Your Growth.

AI-Powered Multilingual Rural Enterprise Intelligence & Economic Resilience Platform (working prototype).

## Run
```bash
pip install -r requirements.txt
streamlit run app.py          # DB with 50 SIMULATED businesses is created on first run
pytest tests                  # known-case checks (₹20,000 pickle example, 100/150/250 order, Hindi intents)
```
Optional: `export BHASHINI_USER_ID=... BHASHINI_API_KEY=...` (Bhashini speech + translation; also lets the assistant answer in
Punjabi/Marathi/Bengali etc. by translating the Hindi/English reply) and/or `export GEMINI_API_KEY=...` enables speech-to-text from the mic and "Simplify replies with Gemini".
Spoken replies use gTTS (internet needed). Without them the assistant still works by text.

## Structure
| File | Role |
|---|---|
| `app.py` | Streamlit UI — the 5 screens from the spec |
| `db.py` | SQLite schema (6 tables), helpers, simulated village seed |
| `engines/twin.py` | Village Economic Digital Twin (NetworkX graph, Plotly network, stats) |
| `engines/opportunity.py` | Collective order fulfilment (SciPy linear programming) + collective procurement |
| `engines/simulator.py` | Survival Simulator: scenarios, break-even, Monte Carlo, village-wide impact |
| `engines/language.py` | Hindi/English intent understanding, replies, pluggable STT / TTS / Gemini hooks |
| `engines/schemes.py` + `data/schemes.json` | Government Scheme Navigator: screening rules + scheme facts with source links and verification date |
| `engines/bhashini.py` | Bhashini ASR / translation / TTS adapter (untested against the live service) |
| `tests/test_engines.py` | Correctness tests for the evaluation metrics |

## Demo script (spec §12)
1. **Village Overview** – 50 businesses, network, vulnerability table.
2. **Opportunity Discovery** → 500 packets, max share 40% → 3 businesses are matched; save as *proposal*.
3. **Stress Testing** → preset "Raw material costs +20%", scope *Whole village* → most affected businesses.
4. **Assistant** (language Hindi, pick a business) → click the 20 pratishat prompt.

## Honest limitations
- All data is simulated; procurement savings use *assumed* discount tiers (projections, not guarantees).
- Intent understanding is keyword-based (Hindi Devanagari/Roman + English); Gemini is optional. Other languages fall back to English.
- STT/TTS/Gemini hooks are written but need keys/network; Bhashini / AI4Bharat adapters are not wired in (swap inside `transcribe()` / `speak()`).
- Bhashini adapter: request/response fields follow a community client, not official docs; tested only against a fake server.
  Speech-to-text order: Bhashini -> Gemini; text-to-speech order: Bhashini -> gTTS.
- Scheme Navigator covers 4 schemes (PMFME, PMEGP, MUDRA, DAY-NRLM), compiled 16 Dec 2026 from government sources. It only
  says "worth checking"; it never says a user is eligible. PMFME's published period was 2020-21 to 2025-26, so confirm it is open.
  DAY-NRLM revolving-fund amounts differ between RBI circulars (latest used). Required-document lists were NOT verified and
  are deliberately left to the official portal. The app warns when data is older than 90 days - re-verify and update the JSON.
- ML demand forecasting and offline sync are still not built.
- Matches are proposals only; nothing commits a business to an agreement.
