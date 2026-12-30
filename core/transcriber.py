from functools import lru_cache
from io import BytesIO
import os

from dotenv import load_dotenv
from pydub import AudioSegment
import requests

load_dotenv()
SARVAM_PIECE_SECONDS = 25


@lru_cache(maxsize=1)
def load_model():
    import whisper
    return whisper.load_model(os.getenv("WHISPER_MODEL", "small"))


def transcribe_chunk_whisper(chunk_path):
    model = load_model()
    result = model.transcribe(chunk_path, task="transcribe", language="en",
                              fp16=str(model.device).startswith("cuda"))
    return result["text"]


def _send_to_sarvam(piece):
    key = os.getenv("SARVAM_API_KEY")
    if not key:
        raise ValueError("Set SARVAM_API_KEY for Hinglish.")
    with BytesIO() as buf:
        piece.export(buf, format="wav")
        response = requests.post(
            "https://api.sarvam.ai/speech-to-text",
            headers={"api-subscription-key": key},
            files={"file": ("piece.wav", buf.getvalue(), "audio/wav")},
            data={"model": os.getenv("SARVAM_STT_MODEL", "saaras:v4"), "mode": "translate"},
            timeout=120,
        )
    response.raise_for_status()
    payload = response.json()
    if "transcript" not in payload:
        raise ValueError("Sarvam returned no transcript field.")
    return payload["transcript"] or ""


def transcribe_chunk_sarvam(chunk_path):
    # The synchronous REST endpoint accepts at most 30 seconds.
    with open(chunk_path, "rb") as audio_file:
        audio = AudioSegment.from_wav(audio_file)
    step = SARVAM_PIECE_SECONDS * 1000
    return " ".join(_send_to_sarvam(audio[i:i + step]) for i in range(0, len(audio), step))


def transcribe_all(chunks, language="english"):
    transcribe = transcribe_chunk_sarvam if language == "hinglish" else transcribe_chunk_whisper
    return " ".join(transcribe(path).strip() for path in chunks).strip()
