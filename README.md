# VideoCombiner

A lightweight desktop utility and browser workspace for creating `Top 5 <topic> moment` compilation videos and Shorts.

## Web version

The new Vite-powered browser version lives in `src/`. It provides:

- Countdown storyboard with 1–20 clip slots
- Local video drag-and-drop and per-slot file selection
- Start/end time and caption editing
- Move up/down and reset countdown ordering
- 9:16 Shorts / 16:9 Landscape output settings
- Title and rank overlay settings
- Batch URL intake queue for YouTube/X/Twitter links
- JSON template import/export and project manifest download

The browser version is intentionally local-first: local media is never uploaded by the UI. Browser security prevents direct YouTube/X downloading and FFmpeg rendering without a server-side connector, so the URL queue and export button preserve the project plan for a later `yt-dlp`/FFmpeg backend.

### Run the Web version

```bash
npm install
npm run dev
```

Then open the local URL printed by Vite. For a production build:

```bash
npm run build
npm run preview
```

## Desktop version

The original Tkinter application remains available:

```bash
python app.py
```

It requires Python 3.10+, Tkinter, FFmpeg/FFprobe, and optionally `yt-dlp` for URL downloads.

### Command-line interface

The same `app.py` can run without opening a window. `render` consumes a JSON template saved from the desktop app; video paths in the template can be absolute or relative to the template file.

```bash
# Show available commands
python app.py --help

# Render a saved template; use its output/aspect/overlay settings
python app.py render project.json

# Override the output file and selected render settings
python app.py render project.json -o ./final.mp4 --ratio shorts_9x16 --overlay title_and_rank

# Download one or more supported URLs (requires yt-dlp)
python -m pip install yt-dlp
python app.py download "https://www.youtube.com/watch?v=VIDEO_ID" -o ./downloads

# Use locally available browser cookies when a site requires authentication
python app.py download "https://x.com/..." --cookies-from-browser chrome
```

CLI rendering requires FFmpeg/FFprobe and uses the template's clip order, time ranges, captions, usernames, and export settings. Run `python app.py gui` to explicitly open the desktop interface; running `python app.py` still opens it by default.
