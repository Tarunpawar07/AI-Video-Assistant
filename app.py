"""AI Video Assistant — local Streamlit entry point."""
import os
from pathlib import Path
from time import monotonic
from utils.audio_processor import youtube_video_url

import streamlit as st
from dotenv import load_dotenv

import workspace_ui as ui

load_dotenv()
st.set_page_config(page_title="AI Video Assistant", page_icon=":material/graphic_eq:", layout="wide")
state = st.session_state
state.setdefault("result", None)
state.setdefault("chat_history", [])

STEPS = {
    "audio": "Preparing audio", "transcript": "Transcribing speech",
    "title": "Generating a title", "summary": "Summarizing the recording",
    "extract": "Finding decisions and next steps", "rag": "Preparing chat",
}
SOURCES = {"Upload file": "cloud_upload", "YouTube": "smart_display", "Local path": "folder_open"}
FORMATS = ["mp4", "mov", "mkv", "webm", "mp3", "wav", "m4a", "flac", "ogg"]


def source_input():
    source_type = st.segmented_control(
        "Media source", (["Upload file", "YouTube"] if os.getenv("HOSTED_WORKSPACE") == "1" else list(SOURCES)), default="Upload file", required=True, width="stretch",
        format_func=lambda s: f":material/{SOURCES[s]}: {s}", label_visibility="collapsed", key="sources"
    )
    if source_type == "Upload file":
        source = st.file_uploader("Upload audio or video", type=FORMATS, label_visibility="collapsed")
    elif source_type == "YouTube":
        source = st.text_input("YouTube URL", placeholder="https://www.youtube.com/watch?v=…").strip()
        st.caption("Use a link to a single public video. Playlists are not supported.")
    else:
        source = st.text_input("Local file path", placeholder=r"C:\Recordings\Team meeting.mp4").strip().strip('"')
        st.caption("Enter the full path to an audio or video file on this computer.")
    return source_type, source


def validate(mode, source):
    if not source:
        return {"Upload file": "Choose an audio or video file to continue.",
                "YouTube": "Paste a YouTube video link to continue.",
                "Local path": "Enter a file path to continue."}[mode]
    if mode == "Upload file" and source.size == 0:
        return "This file is empty. Choose another recording."
    if mode == "YouTube":
        try:
            youtube_video_url(source)
        except ValueError as exc:
            return str(exc)
    if mode == "Local path" and ("://" in source or not Path(source).is_file()):
        return "File not found. Check the path or choose Upload file."


@st.dialog("Processing recording", dismissible=False)
def analyze(source, language, transcript_only, label):
    if state.pop("failure", False):
        st.rerun()
    from main import run_pipeline
    state.pipeline_steps = {}
    timings = {}
    current = None
    started = monotonic()
    total = 2 if transcript_only else len(STEPS)
    bar = st.empty()

    def progress(step):
        nonlocal current, started
        now = monotonic()
        if current:
            timings[STEPS[current]] = now - started
            state.pipeline_steps[current] = "done"
        current, started = step, now
        if step:
            state.pipeline_steps[step] = "active"
            bar.progress(len(timings) / total, text=f"Step {len(timings)+1} of {total} · {STEPS[step]}…")

    try:
        with st.spinner("Keep this tab open while processing.", show_time=True):
            result = run_pipeline(source, language.lower(), transcript_only, progress)
    except Exception as exc:
        if current:
            state.pipeline_steps[current] = "failed"
        provider = "Sarvam" if current == "transcript" and language == "Hinglish" else "Mistral"
        detail = ui.service_error(exc, provider) if current in {"title", "summary", "extract"} or (current == "transcript" and language == "Hinglish") else None
        if detail:
            st.error(detail)
        elif isinstance(exc, ValueError):
            st.error(str(exc))
        elif current == "audio":
            st.error("Couldn’t read this recording. Check the file or video access and your FFmpeg installation.")
        else:
            st.error("Processing stopped. Check your connection, models and service settings, then retry.")
        if state.result:
            st.info("Your previous result is still available under Back to results.")
        state.failure = True
        st.button("Return to setup")
        return
    finally:
        bar.empty()
    progress(None)
    previous = state.result
    state.update(result=result, chat_history=[], timings=timings, recording=label, complete=True)
    if previous and "store" in previous:
        try:
            previous["store"].delete_collection()
        except Exception:
            st.warning("The previous search index could not be cleared. Restart the app to release it.")
    st.rerun()


def workspace():
    ui.heading("New analysis", "Transcribe a recording, capture key decisions, and ask questions.")
    with st.container(border=True, key="editor", gap="medium"):
        mode, source = source_input()
        left, right = st.columns(2, gap="medium")
        language = left.selectbox("Spoken language", ["English", "Hinglish"], icon=":material/language:")
        output = right.selectbox("Output", ["Transcript only", "Full analysis"],
                                 index=int(bool(os.getenv("MISTRAL_API_KEY", "").strip())),
                                 icon=":material/description:")
        transcript_only = output == "Transcript only"
        notices = []
        if language == "Hinglish":
            notices.append("Sarvam translates your audio into English.")
        if not transcript_only:
            notices.append("Mistral receives transcript text and questions.")
        missing = [key for key, needed in [("SARVAM_API_KEY", language == "Hinglish"),
                                          ("MISTRAL_API_KEY", not transcript_only)]
                   if needed and not os.getenv(key, "").strip()]
        if missing:
            st.warning("Set " + " and ".join(missing) + " in .env and restart the app, or choose English and Transcript only.")
        with st.container(key="actions", horizontal=True, vertical_alignment="center"):
            st.html('<div class="privacy">' + ui.artwork('<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#62718d" stroke-width="1.8"><path d="M12 2 3.5 6v6q1 7 8.5 10 7.5-3 8.5-10V6Z"/><path d="m8 12 3 3 5-6"/></svg>') +
                    (" ".join(notices) or "Audio is processed locally on this device.") + '</div>', width="stretch")
            run = st.button("Start analysis", type="primary", icon=":material/arrow_forward:",
                            icon_position="right", disabled=bool(missing))
        if run:
            error = validate(mode, source)
            if error:
                st.error(error)
            else:
                name = source.name if mode == "Upload file" else ("YouTube video" if mode == "YouTube" else Path(source).name)
                state.failure = False
                analyze(source, language, transcript_only, name + " · " + language)
    if state.result:
        if st.button("Back to results", icon=":material/arrow_back:"):
            state.editing = False
            st.rerun()
    else:
        with st.expander("What’s included in full analysis?", icon=":material/auto_awesome:"):
            st.write("Get a transcript, a summary, action items, decisions and open questions. Ask questions about the recording in Chat or download the entire report as a text file.")
            st.caption("Full analysis requires a Mistral API key. Open Settings for setup instructions.")


ui.header()
if state.pop("complete", False):
    state.editing = False
    st.toast("Your analysis is ready.", icon=":material/check_circle:")
if state.result and not state.get("editing"):
    if st.button("New analysis", icon=":material/add:"):
        state.editing = True
        st.rerun()
    ui.results()
else:
    workspace()
