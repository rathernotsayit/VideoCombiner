# Top 5 (up to 20) Moment Shorts Studio

A lightweight Python desktop utility for creating `Top 5 <topic> moment` compilation videos and Shorts using `tkinter` and `FFmpeg`.

## Features

- Configurable `Top 5 <topic> moment` title template with live preview
- Rank slot ordering (`#5` to `#1` by default, with move up/down and reset controls)
- Per-slot start/end timing (supports seconds like `4.5` or `MM:SS`), source duration lookup, and captions
- `9:16` Shorts (`1080x1920`) and `16:9` (`1920x1080`) export modes with optional title/rank overlays
- Save and load reusable `.json` templates

## Requirements

- Python 3.10+ (`tkinter` included in standard Python installers on Windows/macOS)
- `FFmpeg` (`ffmpeg` and `ffprobe`) available in system `PATH`

## Run

```bash
python app.py
```
