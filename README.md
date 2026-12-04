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

It requires Python 3.10+, FFmpeg/FFprobe, and optionally `yt-dlp` for URL downloads.
