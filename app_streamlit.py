"""Streamlit frontend for the SumYum reservation agent.

Run:  streamlit run app_streamlit.py

Live mode (LLM determines intent and tool calls) activates when
NVIDIA_API_KEY or LLM_API_KEY is set; see sumyum/llm.py for provider configuration.
Without a key the app runs the deterministic offline mock and says so
prominently — mock output is never presented as LLM output.
"""

import os

import streamlit as st

from sumyum import db
from sumyum.agent import Agent
from sumyum.llm import OpenAICompatibleClient, live_config
from sumyum.mock_llm import MOCK_LABEL, MockLLM

st.set_page_config(page_title="SumYum Reservations", page_icon="🍽️", layout="wide")
st.title("🍽️ SumYum Reservations")
st.caption("Conversational restaurant discovery and reservations · 60 synthetic locations · 10 Indian cities")

config = live_config()
if config:
    st.success(f"LIVE MODE — LLM `{config['model']}` via {config['base_url']} "
               "determines intent and tool calls.")
else:
    st.warning(f"{MOCK_LABEL}. Set NVIDIA_API_KEY or LLM_API_KEY (and optionally LLM_BASE_URL / "
               "LLM_MODEL) to enable the real LLM agent. The mock only "
               "understands a few phrasings — see the examples in the sidebar.")

if "agent" not in st.session_state:
    conn = db.connect(os.environ.get("SUMYUM_DB", "sumyum.db"))
    db.init_db(conn)
    llm = OpenAICompatibleClient(**config) if config else MockLLM()
    st.session_state.agent = Agent(conn, llm)
    st.session_state.conn = conn
    st.session_state.history = []

with st.sidebar:
    st.header("Try asking")
    for example in [
        "Recommend Italian in Bengaluru for 4 under 3000",
        "Search locations in Mumbai",
        "Find vegan places in Pune",
        "Book location 12 tomorrow at 7pm for 4, name Asha",
        "Cancel reservation SY-000001",
    ]:
        st.code(example, language=None)
    count = st.session_state.conn.execute(
        "SELECT COUNT(*) FROM locations").fetchone()[0]
    st.metric("Locations", count)
    if st.button("Reset conversation"):
        st.session_state.history = []
        conn = st.session_state.conn
        llm = OpenAICompatibleClient(**config) if config else MockLLM()
        st.session_state.agent = Agent(conn, llm)
        st.rerun()

for role, text in st.session_state.history:
    with st.chat_message(role):
        st.markdown(text)

if prompt := st.chat_input("Ask naturally — English or code-mixed phrasing…"):
    st.session_state.history.append(("user", prompt))
    with st.chat_message("user"):
        st.markdown(prompt)
    try:
        reply = st.session_state.agent.chat(prompt)
    except Exception as exc:  # surface LLM/network errors, don't crash UI
        reply = f"Sorry, the reservation assistant is temporarily unavailable. Please retry. ({type(exc).__name__})"
    st.session_state.history.append(("assistant", reply))
    with st.chat_message("assistant"):
        st.markdown(reply)
    if st.session_state.agent.pending_booking is not None:
        st.info("A booking is awaiting your confirmation — reply **yes** to "
                "confirm, or say what to change.")
