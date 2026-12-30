from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlparse, parse_qs
import subprocess
import os
import re
import shutil
from importlib.util import find_spec

import yt_dlp


def youtube_video_url(url):
    try:
        parsed = urlparse(url.strip())
        host = parsed.hostname or ""
        parts = parsed.path.strip("/").split("/")
        video = ""
        if parsed.scheme in ("https", "http"):
            if host == "youtu.be" and len(parts) == 1:
                video = parts[0]
            elif host in ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"):
                if parts == ["watch"]:
                    video = parse_qs(parsed.query).get("v", [""])[0]
                elif len(parts) == 2 and parts[0] in ("shorts", "live", "embed", "v"):
                    video = parts[1]
        if re.fullmatch(r"[a-zA-Z0-9_-]{11}", video):
            return "https://www.youtube.com/watch?v=" + video
    except ValueError:
        pass
    raise ValueError("Paste a full YouTube link to one video. Channel and playlist links are unsupported.")


def youtube_runtime():
    spec = find_spec("nodejs_wheel")
    if spec and spec.origin:
        node = Path(spec.origin).parent / ("node.exe" if os.name == "nt" else "bin/node")
        if node.is_file():
            return {"node": {"path": str(node)}}
    return {"deno": {}, "node": {}}


def download_youtube_audio(url, folder):
    url = youtube_video_url(url)
    options = {
        "format": "bestaudio/best",
        "js_runtimes": youtube_runtime(),
        "outtmpl": str(folder / "source.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "socket_timeout": 30,
        "playlist_items": "1",
    }
    with yt_dlp.YoutubeDL(options) as downloader:
        try:
            info = downloader.extract_info(url, download=True)
        except yt_dlp.utils.DownloadError as exc:
            reason = str(exc).lower()
            if any(word in reason for word in ("sign in", "403", "429", "bot", "age-restricted")):
                message = "YouTube restricted this download. Upload a copy of the recording you have permission to use."
            elif any(word in reason for word in ("unavailable", "private", "removed", "not available in your country")):
                message = "YouTube reports that this video is unavailable or private. Check the link or upload the recording."
            elif any(word in reason for word in ("timed out", "network", "connection", "resolve", "proxy", "getaddrinfo")):
                message = "Could not reach YouTube. Check your internet connection and retry."
            elif "format" in reason:
                message = "YouTube returned no downloadable audio format for this video. Try another video or upload the file."
            else:
                message = "YouTube could not deliver this video. Check that the link opens or upload the recording."
            raise ValueError(message) from exc
        if "entries" in info:
            raise ValueError("Enter a single video URL.")
        return Path(downloader.prepare_filename(info))


@contextmanager
def process_input(source):
    """Keep converted audio alive only while the caller transcribes it."""
    if not shutil.which("ffmpeg"):
        raise ValueError("FFmpeg is missing from PATH. Install FFmpeg and restart the app.")
    with TemporaryDirectory(prefix="ai-video-") as directory:
        folder = Path(directory)
        if hasattr(source, "getbuffer"):
            media = folder / "upload"
            media.write_bytes(source.getbuffer())
        else:
            source = str(source).strip().strip('"')
            if "://" in source:
                media = download_youtube_audio(source, folder)
            else:
                media = Path(source).resolve()
                if not media.is_file():
                    raise ValueError("Select an existing audio or video file.")

        # Stream from disk, avoiding a full decoded copy in RAM.
        result = subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-i", str(media),
            "-map", "0:a:0", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le",
            "-f", "segment", "-segment_time", "600", "-reset_timestamps", "1",
            str(folder / "part_%06d.wav")
        ], capture_output=True)
        chunks = sorted(folder.glob("part_*.wav"))
        if result.returncode or not chunks:
            raise ValueError("No readable audio found. Check the media file.")
        yield [str(path) for path in chunks]
