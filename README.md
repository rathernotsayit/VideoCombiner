# VideoCombiner

A lightweight desktop utility and browser workspace for creating `Top 5 <topic> moment` compilation videos and Shorts.

## Web version

The Vite-powered browser version lives in `src/`. It provides:

- Countdown storyboard with 1–20 clip slots
- Local video drag-and-drop and per-slot file selection
- Start/end time and caption editing
- Move up/down and reset countdown ordering
- 9:16 Shorts / 16:9 Landscape output settings
- Title and rank overlay settings
- Batch URL intake with separate `Download only` and `Download & add` actions
- Direct video files plus supported platforms including YouTube, X/Twitter, TikTok, Vimeo, Dailymotion, Reddit, Instagram, Facebook, Streamable, and Twitch
- JSON template import/export
- Browser-side WebM video export

The browser version is local-first for local files. Supported platform links are sent to the Vercel `/api/download` function, which uses `yt-dlp` and keeps a 50 MB response limit. Platform availability still depends on the source site's access rules, login requirements, and anti-bot checks. Use local browser cookies for authenticated downloads.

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
python -m pip install -U yt-dlp
python app.py download "https://www.youtube.com/watch?v=VIDEO_ID" -o ./downloads

# Use locally available browser cookies when a site requires authentication
python app.py download "https://x.com/..." --cookies-from-browser chrome
```

### Batch-download and merge YouTube videos with Python

Install `yt-dlp` and FFmpeg first. Put one URL per line in `youtube_urls.txt`:

```text
https://www.youtube.com/watch?v=VIDEO_ID_1
https://www.youtube.com/watch?v=VIDEO_ID_2
https://www.youtube.com/shorts/SHORT_ID_3
```

Then run the included batch script:

```bash
python -m pip install -U yt-dlp
python scripts/batch_download_merge.py \
  --urls-file youtube_urls.txt \
  --cookies-from-browser chrome \
  --output merged-youtube.mp4
```

The script downloads each URL with `yt-dlp`, keeps the listed order, and re-encodes the downloaded clips into one `merged-youtube.mp4` using FFmpeg. If YouTube rejects anonymous server access, run it on a computer where Chrome is signed in and pass `--cookies-from-browser chrome`. To keep the downloaded source clips for inspection, add `--keep-downloads`.

You can also pass URLs directly without a file:

```bash
python scripts/batch_download_merge.py \
  "https://www.youtube.com/watch?v=VIDEO_ID_1" \
  "https://www.youtube.com/watch?v=VIDEO_ID_2" \
  --cookies-from-browser chrome \
  -o merged-youtube.mp4
```

CLI rendering requires FFmpeg/FFprobe and uses the template's clip order, time ranges, captions, usernames, and export settings. Run `python app.py gui` to explicitly open the desktop interface; running `python app.py` still opens it by default.
