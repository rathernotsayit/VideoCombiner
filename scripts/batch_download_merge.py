#!/usr/bin/env python3
"""Download multiple video URLs with yt-dlp and merge them with FFmpeg.

Examples:
  python scripts/batch_download_merge.py \
      --urls-file youtube_urls.txt \
      --cookies-from-browser chrome \
      --output merged.mp4

  python scripts/batch_download_merge.py \
      "https://www.youtube.com/watch?v=VIDEO_ID_1" \
      "https://www.youtube.com/watch?v=VIDEO_ID_2" \
      --output merged.mp4
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    import yt_dlp
except ImportError as exc:
    raise SystemExit("yt-dlp is required: python -m pip install -U yt-dlp") from exc


def read_urls(positional: list[str], urls_file: str | None) -> list[str]:
    urls = list(positional)
    if urls_file:
        urls.extend(Path(urls_file).read_text(encoding="utf-8").splitlines())
    cleaned: list[str] = []
    seen: set[str] = set()
    for value in urls:
        url = value.strip()
        if url and not url.startswith("#") and url not in seen:
            cleaned.append(url)
            seen.add(url)
    if not cleaned:
        raise ValueError("No URLs supplied. Pass URLs or --urls-file.")
    return cleaned


def find_downloaded_file(folder: Path, before: set[Path], info: dict, ydl: yt_dlp.YoutubeDL) -> Path:
    prepared = Path(ydl.prepare_filename(info))
    candidates = [prepared, prepared.with_suffix(".mp4"), prepared.with_suffix(".mkv"), prepared.with_suffix(".webm")]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    new_files = sorted((path for path in folder.iterdir() if path.is_file() and path not in before), key=lambda p: p.stat().st_mtime)
    if new_files:
        return new_files[-1]
    raise FileNotFoundError(f"yt-dlp finished but no output file was found for {info.get('id', 'unknown')}.")


def download_one(url: str, folder: Path, browser: str, index: int) -> Path:
    before = set(folder.iterdir())
    options = {
        "format": "bv*+ba/b",
        "outtmpl": str(folder / f"{index:03d}_%(title).120s_%(id)s.%(ext)s"),
        "merge_output_format": "mp4",
        "noplaylist": True,
        "retries": 3,
        "fragment_retries": 3,
        "quiet": False,
        "no_warnings": False,
    }
    if browser:
        options["cookiesfrombrowser"] = (browser,)
    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=True)
        if not info:
            raise RuntimeError("No video metadata returned.")
        return find_downloaded_file(folder, before, info, ydl)


def merge_files(files: list[Path], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    concat_file = output.parent / f".{output.stem}.concat.txt"
    try:
        lines = []
        for path in files:
            # concat demuxer requires single-quoted, escaped paths.
            escaped = str(path.resolve()).replace("'", "'\\''")
            lines.append(f"file '{escaped}'")
        concat_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        command = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_file),
            "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
            str(output),
        ]
        subprocess.run(command, check=True)
    finally:
        concat_file.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Download a batch of videos and merge them into one MP4.")
    parser.add_argument("urls", nargs="*", help="video URLs")
    parser.add_argument("--urls-file", help="text file with one URL per line")
    parser.add_argument("-o", "--output", default="merged-video.mp4", help="output MP4 path")
    parser.add_argument("--cookies-from-browser", choices=("chrome", "edge", "firefox", "brave", "chromium"), default="", help="use cookies from a local browser profile")
    parser.add_argument("--keep-downloads", action="store_true", help="keep downloaded source files next to the output")
    args = parser.parse_args()

    if not shutil.which("ffmpeg"):
        raise SystemExit("FFmpeg is required and must be available in PATH.")
    urls = read_urls(args.urls, args.urls_file)
    output = Path(args.output).expanduser().resolve()
    download_root = output.parent / f".{output.stem}-sources" if args.keep_downloads else None

    with tempfile.TemporaryDirectory(prefix="video-combiner-") as temp:
        source_dir = Path(download_root or temp)
        source_dir.mkdir(parents=True, exist_ok=True)
        downloaded: list[Path] = []
        for index, url in enumerate(urls, start=1):
            print(f"[download {index}/{len(urls)}] {url}", flush=True)
            try:
                path = download_one(url, source_dir, args.cookies_from_browser, index)
                downloaded.append(path)
                print(f"  saved: {path.name}", flush=True)
            except Exception as error:
                print(f"  failed: {error}", file=sys.stderr)
        if not downloaded:
            raise SystemExit("No videos were downloaded; nothing to merge.")
        print(f"[merge] {len(downloaded)} video(s) -> {output}", flush=True)
        merge_files(downloaded, output)
        print(f"done: {output}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
