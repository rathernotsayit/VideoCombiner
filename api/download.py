import json
import os
import tempfile
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse

import yt_dlp


ALLOWED_HOSTS = (
    "youtube.com",
    "youtu.be",
    "youtube-nocookie.com",
    "twitter.com",
    "x.com",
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
                return json_error(self, 400, "Only YouTube and X/Twitter URLs are supported by this downloader.")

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
                    if len(data) > 50 * 1024 * 1024:
                        return json_error(self, 413, "The video is larger than the 50 MB server download limit.")
                    title = str(info.get("title") or "downloaded-video")
                    safe_title = "".join(c if c.isalnum() or c in " .-_" else "_" for c in title).strip()[:90] or "downloaded-video"
                    filename = f"{safe_title}.mp4"

            self.send_response(200)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except Exception as error:
            message = str(error).strip().splitlines()[-1] if str(error).strip() else "The server could not download this video."
            json_error(self, 502, message[:500])
