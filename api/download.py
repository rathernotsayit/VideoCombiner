import json
import mimetypes
import os
import tempfile
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import yt_dlp


ALLOWED_HOSTS = (
    "youtube.com",
    "youtu.be",
    "youtube-nocookie.com",
    "twitter.com",
    "x.com",
    "tiktok.com",
    "vimeo.com",
    "dailymotion.com",
    "dai.ly",
    "reddit.com",
    "redd.it",
    "instagram.com",
    "facebook.com",
    "fb.watch",
    "streamable.com",
    "twitch.tv",
)


def is_allowed_url(value: str) -> bool:
    try:
        host = (urlparse(value).hostname or "").lower().lstrip("www.")
        return any(host == allowed or host.endswith("." + allowed) for allowed in ALLOWED_HOSTS)
    except Exception:
        return False


def json_error(handler, status: int, message: str):
    body = json.dumps({"error": message}).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def download_from_youtube_page(url: str):
    """Fallback for YouTube pages where yt-dlp's player API is bot-blocked."""
    request = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    with urlopen(request, timeout=25) as response:
        page = response.read(8 * 1024 * 1024).decode("utf-8", errors="ignore")
    marker = '"streamingData":'
    position = page.find(marker)
    if position < 0:
        raise RuntimeError("YouTube did not expose public streaming data for this video.")
    start = page.find(":", position) + 1
    decoder = json.JSONDecoder()
    streaming, _ = decoder.raw_decode(page[start:])
    formats = [item for item in streaming.get("formats", []) if item.get("url")]
    formats = [item for item in formats if str(item.get("mimeType", "")).startswith("video/mp4")]
    formats.sort(key=lambda item: int(item.get("height") or 0), reverse=True)
    if not formats:
        raise RuntimeError("YouTube page did not contain a downloadable MP4 format.")
    selected = formats[0]
    expected_size = int(selected.get("contentLength") or 0)
    if expected_size > 50 * 1024 * 1024:
        raise RuntimeError("The video is larger than the 50 MB server download limit.")
    video_request = Request(selected["url"], headers={"User-Agent": request.headers["User-agent"]})
    with urlopen(video_request, timeout=45) as response:
        data = response.read(50 * 1024 * 1024 + 1)
    if len(data) > 50 * 1024 * 1024:
        raise RuntimeError("The video is larger than the 50 MB server download limit.")
    title = "youtube-video"
    details_position = page.find('"videoDetails":')
    if details_position >= 0:
        details_start = page.find(":", details_position) + 1
        details, _ = decoder.raw_decode(page[details_start:])
        title = str(details.get("title") or title)
    return data, title


class handler(BaseHTTPRequestHandler):
    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 32 * 1024:
                return json_error(self, 413, "Request is too large.")
            payload = json.loads(self.rfile.read(length) or b"{}")
            url = str(payload.get("url", "")).strip()
            if not is_allowed_url(url):
                return json_error(self, 400, "This platform is not enabled. Supported platforms include YouTube, X/Twitter, TikTok, Vimeo, Dailymotion, Reddit, Instagram, Facebook, Streamable, and Twitch.")

            title = "downloaded-video"
            extension = "mp4"
            media_type = "video/mp4"
            try:
                with tempfile.TemporaryDirectory() as temp_dir:
                    output = str(Path(temp_dir) / "video.%(ext)s")
                    options = {
                        "format": "best[ext=mp4]/best",
                        "outtmpl": output,
                        "noplaylist": True,
                        "quiet": True,
                        "no_warnings": True,
                        "retries": 2,
                        "socket_timeout": 20,
                        "max_filesize": 50 * 1024 * 1024,
                    }
                    with yt_dlp.YoutubeDL(options) as downloader:
                        info = downloader.extract_info(url, download=True)
                        downloaded = Path(downloader.prepare_filename(info))
                        if not downloaded.exists():
                            candidates = list(Path(temp_dir).glob("video.*"))
                            if not candidates:
                                raise FileNotFoundError("Downloaded video was not found.")
                            downloaded = candidates[0]
                        data = downloaded.read_bytes()
                        title = str(info.get("title") or title)
                        extension = downloaded.suffix.lstrip(".") or extension
                        media_type = mimetypes.guess_type(str(downloaded))[0] or media_type
            except Exception:
                if "youtube.com" not in url and "youtu.be" not in url:
                    raise
                data, title = download_from_youtube_page(url)
            safe_title = "".join(c if c.isalnum() or c in " .-_" else "_" for c in title).strip()[:90] or "downloaded-video"
            filename = f"{safe_title}.{extension}"

            self.send_response(200)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Type", media_type)
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except Exception as error:
            message = str(error).strip().splitlines()[-1] if str(error).strip() else "The server could not download this video."
            if isinstance(error, HTTPError) and error.code == 403:
                message = "YouTube blocked this server's video stream (HTTP 403). Use a direct MP4 URL or a signed-in local downloader."
                return json_error(self, 422, message)
            json_error(self, 502, message[:500])
