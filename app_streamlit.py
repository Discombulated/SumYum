"""Streamlit frontend for the SumYum reservation agent.

NVIDIA can power the reservation LLM while Sarvam independently powers
Saaras speech recognition and the user's cloned voice.
"""
import os

import streamlit as st

from sumyum import db
from sumyum.agent import Agent
from sumyum.llm import OpenAICompatibleClient, live_config
from sumyum.mock_llm import MOCK_LABEL, MockLLM
from sumyum.sarvam_voice import SarvamVoiceClient, SarvamVoiceError

st.set_page_config(page_title="SumYum Reservations", page_icon="🍽️", layout="wide")
st.title("🍽️ SumYum Reservations")
st.caption("Conversational restaurant discovery and reservations · 60 synthetic locations · 10 Indian cities")

config = live_config()
if config:
    st.success(f"LIVE MODE — LLM `{config['model']}` via {config['base_url']} determines intent and tools.")
else:
    st.warning(f"{MOCK_LABEL}. Set NVIDIA_API_KEY or SARVAM_API_KEY to enable a live LLM agent.")

if "agent" not in st.session_state:
    conn = db.connect(os.environ.get("SUMYUM_DB", "sumyum.db"))
    db.init_db(conn)
    llm = OpenAICompatibleClient(**config) if config else MockLLM()
    st.session_state.agent = Agent(conn, llm)
    st.session_state.conn = conn
    st.session_state.history = []
    st.session_state.voice_id = os.environ.get("SARVAM_VOICE_ID", "").strip()

def speak_reply(reply: str):
    """Play a cloned-voice response when a Sarvam voice is configured."""
    if not st.session_state.get("voice_id") or not os.environ.get("SARVAM_API_KEY"):
        return
    try:
        audio = SarvamVoiceClient().speak(reply, st.session_state.voice_id)
        st.audio(audio, format="audio/wav")
    except SarvamVoiceError as exc:
        st.warning(f"Voice reply unavailable: {exc}")

def handle_text(prompt: str):
    st.session_state.history.append(("user", prompt))
    with st.chat_message("user"):
        st.markdown(prompt)
    try:
        reply = st.session_state.agent.chat(prompt)
    except Exception as exc:
        reply = f"Sorry, the reservation assistant is temporarily unavailable. Please retry. ({type(exc).__name__})"
    st.session_state.history.append(("assistant", reply))
    with st.chat_message("assistant"):
        st.markdown(reply)
        speak_reply(reply)
    if st.session_state.agent.pending_booking is not None:
        st.info("A booking is awaiting your confirmation — reply **yes** to confirm, or say what to change.")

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
    count = st.session_state.conn.execute("SELECT COUNT(*) FROM locations").fetchone()[0]
    st.metric("Locations", count)
    if st.button("Reset conversation"):
        st.session_state.history = []
        conn = st.session_state.conn
        llm = OpenAICompatibleClient(**config) if config else MockLLM()
        st.session_state.agent = Agent(conn, llm)
        st.rerun()

    with st.expander("Set up your cloned voice", expanded=bool(os.environ.get("SARVAM_API_KEY") and not st.session_state.voice_id)):
        if not os.environ.get("SARVAM_API_KEY"):
            st.info("Add SARVAM_API_KEY to enable voice cloning and speech.")
        elif st.session_state.voice_id:
            st.success("Your cloned voice is configured for replies.")
            st.code(f"SARVAM_VOICE_ID={st.session_state.voice_id}")
            st.caption("Save this voice ID as an environment variable to reuse it after restarting the app.")
        else:
            st.write("Record 10–15 seconds of your own clear speech in a quiet room.")
            reference = st.audio_input("Record your voice sample", key="clone_reference")
            clone_language = st.selectbox(
                "Language spoken in the sample",
                ["en-IN", "hi-IN", "bn-IN", "ta-IN", "te-IN", "mr-IN"],
                index=0,
            )
            consent = st.checkbox(
                "I confirm this is my voice (or I have the speaker's permission) and consent to cloning it."
            )
            if st.button("Create my voice clone", disabled=not (reference and consent)):
                try:
                    with st.spinner("Creating your voice clone with Sarvam…"):
                        voice_id = SarvamVoiceClient().create_voice(
                            reference.getvalue(), language=clone_language
                        )
                    st.session_state.voice_id = voice_id
                    st.success("Voice clone created.")
                    st.code(f"SARVAM_VOICE_ID={voice_id}")
                    st.rerun()
                except SarvamVoiceError as exc:
                    st.error(str(exc))

for role, message in st.session_state.history:
    with st.chat_message(role):
        st.markdown(message)

if prompt := st.chat_input("Ask naturally — English or code-mixed phrasing…"):
    handle_text(prompt)

st.divider()
st.subheader("🎙️ Talk to SumYum")
st.caption("Record a short request. Saaras v4 transcribes it, then the same booking agent handles it.")
voice_recording = st.audio_input("Record your restaurant request", key="customer_voice")
if st.button("Transcribe and send voice request", disabled=not (voice_recording and os.environ.get("SARVAM_API_KEY"))):
    try:
        with st.spinner("Listening with Sarvam Saaras v4…"):
            transcript, detected_language = SarvamVoiceClient().transcribe(voice_recording.getvalue())
        st.caption(f"Detected language: {detected_language or 'not identified'}")
        st.info(f"Recognized: {transcript}")
        handle_text(transcript)
    except SarvamVoiceError as exc:
        st.error(str(exc))
