"""Shared presentation components for the Streamlit workspace."""
from base64 import b64encode
from datetime import datetime
from html import escape
from math import exp, sin
from pathlib import Path
import os

import streamlit as st


def artwork(svg):
    data = svg.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ')
    return '<img alt="" src="data:image/svg+xml;base64,' + b64encode(data.encode()).decode() + '">'


def waveform():
    bars = []
    for i in range(85):
        amplitude = sum(weight * exp(-((i-center)/spread)**2)
                        for center, weight, spread in [(18, 14, 6), (36, 34, 9), (51, 20, 5), (66, 13, 6)])
        h = 1.5 + amplitude * (.65 + .35*sin(1.75*i))
        bars.append(f'<path d="M{i*4+2} {38-h:.1f}v{2*h:.1f}" opacity="{.23+.7*h/34:.2f}"/>')
    return '<svg aria-hidden="true" viewBox="0 0 340 76" stroke="#6552ee" stroke-width="2.35" stroke-linecap="round">' + "".join(bars) + '</svg>'


def header():
    st.html(Path(__file__).with_name("style.css"))
    with st.container(key="topbar", horizontal=True, vertical_alignment="center", wrap=False):
        st.html("""<div class="identity">""" + artwork("""<svg aria-hidden="true" viewBox="0 0 36 36">
        <rect width="36" height="36" rx="11" fill="#5945d9"/>
        <path d="M8 16v4m5-10v16m5-20v24m5-18v12m5-9v6" fill="none" stroke="white"
        stroke-width="3.1" stroke-linecap="round"/></svg>""") + """AI Video Assistant</div>""", width="stretch")
        with st.popover("Help", icon=":material/help_outline:", type="tertiary"):
            st.markdown("**Getting started**")
            st.write("Choose a file, a public YouTube video, or a path on this computer. Select the spoken language and the output you want.")
            st.write("English uses Whisper on this computer. The first run may download model files. Hinglish sends audio to Sarvam for translation into English.")
            st.write("Full analysis sends text to Mistral for summaries and answers. Download your report before refreshing the page.")
        with st.popover("Settings", icon=":material/settings:", key="settings", type="secondary"):
            st.markdown("**Service settings**")
            st.caption("English transcription is available locally.")
            for label, key in [("Full analysis", "MISTRAL_API_KEY"), ("Hinglish", "SARVAM_API_KEY")]:
                enabled = bool(os.getenv(key, "").strip())
                st.write(f"{label} · {'Key configured' if enabled else 'Key required'}")
                st.code(key, language=None)
            st.caption("Set these keys in the project’s .env file and restart Streamlit. Never share your keys in chat.")


def heading(title, subtitle):
    st.html(f'<div class="intro"><div><h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div>{artwork(waveform())}</div>')


def service_error(error, service):
    response = getattr(error, "response", None)
    status = getattr(response, "status_code", None) or getattr(error, "status_code", None)
    if status in (401, 403):
        return f"{service} denied access. Verify the API key and model access in your account."
    if status == 429:
        return f"{service} reached a request or usage limit. Check your quota and retry later."
    if status == 402:
        return f"{service} requires billing or credits. Check your account balance."
    return None


def report(result):
    fields = ["title", "summary", "action_items", "key_decisions", "open_questions", "transcript"]
    sections = [f"AI Video Assistant · {datetime.now():%Y-%m-%d %H:%M}"]
    sections.extend(f"{k.replace('_', ' ').upper()}\n{result[k]}" for k in fields if k in result)
    return "\n\n".join(sections)


@st.dialog("Clear chat?")
def confirm_clear():
    st.write("This removes all messages for this recording. Your transcript and report will stay available.")
    with st.container(horizontal=True):
        if st.button("Cancel"):
            st.rerun()
        if st.button("Clear messages", type="primary"):
            st.session_state.chat_history = []
            st.rerun()


def chat(result):
    messages = st.session_state.chat_history
    if messages:
        if st.button("Clear chat", icon=":material/delete_outline:", type="tertiary"):
            confirm_clear()
    else:
        st.write("Ask a question about this recording.")
        st.caption("Try “What did the team decide?” or “Who owns the next steps?”")
    with st.container(height=310, border=False, autoscroll=True):
        for role, text in messages:
            with st.chat_message(role, avatar=":material/person:" if role == "user" else ":material/graphic_eq:"):
                st.text(text)
    question = st.chat_input("Ask about this recording", max_chars=2000)
    if question and question.strip():
        from main import ask_question
        try:
            with st.spinner("Searching the transcript…"):
                answer = ask_question(result["rag_chain"], question.strip())
        except Exception as exc:
            st.error(service_error(exc, "Mistral") or "Couldn’t get an answer. Check your connection and Mistral settings, then try again.")
            st.text(question)
        else:
            messages.extend([("user", question.strip()), ("assistant", answer)])
            st.rerun()


def results():
    result = st.session_state.result
    full = "rag_chain" in result
    with st.container(key="results", border=True, gap="medium"):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.html(f'<h2>{escape(result.get("title", "Transcript"))}</h2>', width="stretch")
            st.download_button("Download report" if full else "Download transcript",
                               report(result) if full else result["transcript"],
                               "meeting_report.txt" if full else "transcript.txt",
                               mime="text/plain", icon=":material/download:", on_click="ignore")
        st.caption(st.session_state.recording + f" · {len(result['transcript'].split()):,} words")
        if full:
            overview, transcript, conversation = st.tabs(["Overview", "Transcript", "Chat"])
            with overview:
                for key in ["summary", "action_items", "key_decisions", "open_questions"]:
                    st.subheader(key.replace("_", " ").capitalize(), anchor=False)
                    st.text(result[key])
            with conversation:
                chat(result)
        else:
            transcript = st.container()
        with transcript:
            with st.container(height=350 if len(result["transcript"]) > 1400 else "content", border=False):
                st.text(result["transcript"])
        with st.expander("Processing details"):
            for step, duration in st.session_state.timings.items():
                st.write(f"{step} · {duration:.1f} s")
