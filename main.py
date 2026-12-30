import os
from dotenv import load_dotenv

load_dotenv()

from utils.audio_processor import process_input
from core.transcriber import transcribe_all
from core.summarizer import summarize, generate_title
from core.extractor import extract_action_items, extract_key_decisions, extract_questions
from core.vector_store import build_vector_store
from core.rag_engine import load_rag_chain, ask_question


def validate_config(language, transcript_only):
    if language not in ("english", "hinglish"):
        raise ValueError("Choose english or hinglish.")
    if language == "hinglish" and not os.getenv("SARVAM_API_KEY", "").strip():
        raise ValueError("Set SARVAM_API_KEY in .env and restart for Hinglish.")
    if not transcript_only and not os.getenv("MISTRAL_API_KEY", "").strip():
        raise ValueError("Set MISTRAL_API_KEY in .env and restart, or select Transcript only.")


def run_pipeline(source, language="english", transcript_only=False, progress=lambda step: None):
    validate_config(language, transcript_only)
    progress("audio")
    with process_input(source) as chunks:
        progress("transcript")
        transcript = transcribe_all(chunks, language).strip()
    if not transcript:
        raise ValueError("No speech detected. Check the audio track.")
    result = {"transcript": transcript}
    if transcript_only:
        return result
    progress("title")
    result["title"] = generate_title(transcript)
    progress("summary")
    result["summary"] = summarize(transcript)
    progress("extract")
    result["action_items"] = extract_action_items(transcript)
    result["key_decisions"] = extract_key_decisions(transcript)
    result["open_questions"] = extract_questions(transcript)
    progress("rag")
    store = build_vector_store(transcript)
    try:
        result["rag_chain"] = load_rag_chain(store)
    except Exception:
        store.delete_collection()
        raise
    result["store"] = store
    return result


if __name__ == "__main__":
    source = input("YouTube URL or local file: ").strip()
    language = input("Language (english/hinglish): ").strip().lower() or "english"
    result = run_pipeline(source, language, not os.getenv("MISTRAL_API_KEY"), print)
    if "rag_chain" not in result:
        print(result["transcript"])
    else:
        try:
            for field in ("title", "summary", "action_items", "key_decisions", "open_questions"):
                print(field, result[field], sep="\n")
            while True:
                question = input("Question (exit to quit): ").strip()
                if question.lower() in ("exit", "quit", "q"):
                    break
                if question:
                    print(ask_question(result["rag_chain"], question))
        finally:
            result["store"].delete_collection()
