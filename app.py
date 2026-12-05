from __future__ import annotations

import argparse
import os
import sys
import json
import re
import subprocess
import threading
from pathlib import Path
try:
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox, scrolledtext
except ImportError:  # CLI commands can run on systems without Tk installed.
    tk = None
    ttk = filedialog = messagebox = scrolledtext = None

try:
    import yt_dlp
    YTDLP_OK = True
except ImportError:
    yt_dlp = None
    YTDLP_OK = False


DEFAULT_CAPTIONS = {
    1: "Absolute peak",
    2: "Almost #1",
    3: "Wild turn",
    4: "Getting good",
    5: "Warm-up moment",
}


def format_seconds(sec: float) -> str:
    sec = max(0.0, float(sec))
    mins = int(sec // 60)
    rem = sec - mins * 60
    return f"{mins:02d}:{rem:05.2f}"


def parse_time_input(val: str) -> float:
    s = val.strip()
    if not s:
        raise ValueError("Empty time value")
    if ":" in s:
        parts = s.split(":")
        if len(parts) == 2:
            return float(parts[0]) * 60.0 + float(parts[1])
        if len(parts) == 3:
            return float(parts[0]) * 3600.0 + float(parts[1]) * 60.0 + float(parts[2])
    return float(s)


def check_ffmpeg() -> bool:
    try:
        subprocess.run(
            ["ffmpeg", "-version"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )
        return True
    except Exception:
        return False


def check_ffprobe() -> bool:
    try:
        subprocess.run(
            ["ffprobe", "-version"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )
        return True
    except Exception:
        return False


def get_media_duration(file_path: str) -> float:
    try:
        cmd = [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            file_path,
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
        return float(res.stdout.strip())
    except Exception:
        return 0.0


def has_audio_stream(file_path: str) -> bool:
    try:
        cmd = [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a",
            "-show_entries",
            "stream=codec_type",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            file_path,
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=True)
        return bool(res.stdout.strip())
    except Exception:
        return False


def find_default_font() -> str | None:
    candidates = [
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\calibrib.ttf",
        r"C:\Windows\Fonts\calibri.ttf",
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\mingliu.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/Arial.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def escape_drawtext_value(text: str) -> str:
    out = text.replace("\\", "\\\\")
    out = out.replace(":", "\\:")
    out = out.replace("'", "\\'")
    out = out.replace("[", "\\[")
    out = out.replace("]", "\\]")
    out = out.replace("%", "\\%")
    return out


def format_fontfile_option(font_path: str | None) -> str:
    if not font_path:
        return ""
    norm = font_path.replace("\\", "/")
    if len(norm) >= 2 and norm[1] == ":":
        norm = norm[0] + "\\:" + norm[2:]
    norm = norm.replace("'", "\\'")
    return f"fontfile='{norm}':"


def default_caption_for_rank(rank: int) -> str:
    if rank in DEFAULT_CAPTIONS:
        return DEFAULT_CAPTIONS[rank]
    return f"Highlight #{rank}"


def extract_urls_from_text(text: str) -> list[str]:
    """Extract and clean URLs from multi-line text.
    Accepts one URL per line, or space/comma separated.
    """
    url_pattern = re.compile(
        r"https?://[^\s<>\"']+",
        re.IGNORECASE,
    )
    found = url_pattern.findall(text)
    cleaned = []
    seen = set()
    for u in found:
        u = u.rstrip('.,;:!?)"\'')
        if u and u not in seen:
            seen.add(u)
            cleaned.append(u)
    return cleaned


def extract_x_username(url: str, info: dict | None = None) -> str:
    """Extract @username from x.com/username/ or twitter.com/username/ URL,
    falling back to yt-dlp metadata if needed.
    """
    m = re.search(r"https?://(?:www\.)?(?:x|twitter)\.com/([^/?#]+)", url, re.IGNORECASE)
    if m:
        handle = m.group(1).strip()
        if handle.lower() not in {"i", "home", "explore", "notifications", "messages", "search", "settings", "compose"}:
            return f"@{handle.lstrip('@')}"
    if info and ("x.com" in url.lower() or "twitter.com" in url.lower()):
        uid = (info.get("uploader_id") or info.get("channel_id") or "").strip()
        if uid:
            return f"@{uid.lstrip('@')}"
    return ""


class ClipSlot:
    def __init__(
        self,
        rank: int,
        path: str = "",
        start: float = 0.0,
        end: float = 6.0,
        caption: str = "",
        username: str = "",
    ):
        self.rank = int(rank)
        self.path = path
        self.start = max(0.0, float(start))
        self.end = max(self.start + 0.2, float(end))
        self.caption = caption.strip()
        self.username = username.strip()

    @property
    def duration(self) -> float:
        return max(0.2, round(self.end - self.start, 3))

    def to_dict(self) -> dict:
        return {
            "rank": self.rank,
            "path": self.path,
            "start": self.start,
            "end": self.end,
            "caption": self.caption,
            "username": self.username,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ClipSlot":
        return cls(
            rank=data.get("rank", 1),
            path=data.get("path", ""),
            start=data.get("start", 0.0),
            end=data.get("end", 6.0),
            caption=data.get("caption", ""),
            username=data.get("username", ""),
        )


class VideoCombinerStudio:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Countdown & Multi-Clip Shorts Studio (Batch URL)")
        self.root.geometry("1180x860")
        self.root.minsize(980, 720)
        self.ffmpeg_ok = check_ffmpeg()
        self.ytdlp_ok = YTDLP_OK
        self._installing_ytdlp = False
        self._downloading = False
        self.font_path = find_default_font()
        self.clip_count: int = 5
        self.slots: list[ClipSlot] = self._build_default_slots(self.clip_count)
        self.selected_idx: int = 0
        self._setup_styles()
        self._build_ui()
        self._refresh_slots_table()
        self._load_slot_to_editor(0)
        if not self.ffmpeg_ok:
            messagebox.showwarning(
                "FFmpeg Not Found",
                "FFmpeg or FFprobe was not found in PATH. Video export requires FFmpeg.",
            )
        if not self.ytdlp_ok:
            self.auto_install_ytdlp(silent=True)

    def _refresh_ytdlp_badge(self):
        if self.ytdlp_ok:
            self.yt_status_lbl.config(text="yt-dlp: Ready", fg="#34D399")
        elif self._installing_ytdlp:
            self.yt_status_lbl.config(text="yt-dlp: Installing...", fg="#60A5FA")
        else:
            self.yt_status_lbl.config(text="yt-dlp: Missing", fg="#FBBF24")

    def auto_install_ytdlp(self, silent: bool = False, on_complete=None):
        global yt_dlp, YTDLP_OK
        if self.ytdlp_ok:
            if on_complete:
                on_complete(True, "")
            return
        if self._installing_ytdlp:
            return

        self._installing_ytdlp = True
        self._refresh_ytdlp_badge()
        self.dl_all_btn.config(state="disabled")
        self.progress.start(10)

        def _worker():
            global yt_dlp, YTDLP_OK
            try:
                subprocess.run(
                    [sys.executable, "-m", "pip", "install", "-U", "yt-dlp"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    check=True,
                )
                import importlib
                yt_dlp = importlib.import_module("yt_dlp")
                YTDLP_OK = True
                ok, err = True, ""
            except Exception as e:
                YTDLP_OK = False
                ok, err = False, str(e)

            def _finish():
                self._installing_ytdlp = False
                self.ytdlp_ok = YTDLP_OK
                self.progress.stop()
                self.dl_all_btn.config(state="normal")
                self._refresh_ytdlp_badge()
                if ok:
                    if not silent:
                        messagebox.showinfo("yt-dlp Installed", "yt-dlp has been installed automatically.")
                else:
                    if not silent:
                        messagebox.showerror("Install Failed", f"Failed to install yt-dlp:\n{err}")
                if on_complete:
                    on_complete(ok, err)

            self.root.after(0, _finish)

        threading.Thread(target=_worker, daemon=True).start()

    def _build_default_slots(self, count: int) -> list[ClipSlot]:
        ranks = list(range(count, 0, -1))
        result: list[ClipSlot] = []
        for r in ranks:
            end_sec = 8.0 if r == 1 else (7.0 if r == 2 else 6.0)
            result.append(ClipSlot(r, "", 0.0, end_sec, default_caption_for_rank(r)))
        return result

    def _setup_styles(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        bg = "#14131A"
        panel = "#1E1C28"
        fg = "#F3EFFA"
        muted = "#A8A0BD"
        accent = "#8B5CF6"
        accent_hover = "#7C3AED"
        self.root.configure(bg=bg)
        style.configure(".", background=bg, foreground=fg, font=("Segoe UI", 10))
        style.configure("TFrame", background=bg)
        style.configure("Panel.TFrame", background=panel)
        style.configure("TLabel", background=bg, foreground=fg)
        style.configure("Panel.TLabel", background=panel, foreground=fg)
        style.configure("Muted.TLabel", background=panel, foreground=muted, font=("Segoe UI", 9))
        style.configure("Header.TLabel", background=bg, foreground=fg, font=("Segoe UI", 14, "bold"))
        style.configure("TLabelframe", background=panel, foreground=fg, bordercolor="#322E44")
        style.configure("TLabelframe.Label", background=panel, foreground="#C4B5FD", font=("Segoe UI", 10, "bold"))
        style.configure("TEntry", fieldbackground="#2A2738", foreground=fg, insertcolor=fg)
        style.configure("TSpinbox", fieldbackground="#2A2738", foreground=fg, insertcolor=fg)
        style.configure("TCombobox", fieldbackground="#2A2738", foreground=fg)
        style.configure(
            "Accent.TButton",
            background=accent,
            foreground="#FFFFFF",
            font=("Segoe UI", 10, "bold"),
            padding=(12, 7),
        )
        style.map("Accent.TButton", background=[("active", accent_hover)])
        style.configure("TButton", background="#2B283A", foreground=fg, padding=(10, 5))
        style.map("TButton", background=[("active", "#3A364E")])
        style.configure(
            "Treeview",
            background="#1A1824",
            foreground=fg,
            fieldbackground="#1A1824",
            rowheight=32,
            borderwidth=0,
        )
        style.configure(
            "Treeview.Heading",
            background="#262335",
            foreground="#DDD6FE",
            font=("Segoe UI", 9, "bold"),
        )
        style.map("Treeview", background=[("selected", "#5B21B6")], foreground=[("selected", "#FFFFFF")])

    def _build_ui(self):
        top_bar = ttk.Frame(self.root, padding=(16, 12, 16, 6))
        top_bar.pack(fill="x")
        ttk.Label(top_bar, text="Countdown & Multi-Clip Shorts Studio", style="Header.TLabel").pack(side="left")

        status_text = "FFmpeg: Ready" if self.ffmpeg_ok else "FFmpeg: Missing"
        status_color = "#34D399" if self.ffmpeg_ok else "#F87171"
        tk.Label(
            top_bar,
            text=status_text,
            bg="#14131A",
            fg=status_color,
            font=("Segoe UI", 9, "bold"),
        ).pack(side="right", padx=6)

        yt_text = "yt-dlp: Ready" if self.ytdlp_ok else "yt-dlp: Missing"
        yt_color = "#34D399" if self.ytdlp_ok else "#FBBF24"
        self.yt_status_lbl = tk.Label(
            top_bar,
            text=yt_text,
            bg="#14131A",
            fg=yt_color,
            font=("Segoe UI", 9, "bold"),
        )
        self.yt_status_lbl.pack(side="right", padx=6)

        tpl_bar = ttk.Frame(self.root, style="Panel.TFrame", padding=(14, 10))
        tpl_bar.pack(fill="x", padx=16, pady=(2, 8))

        ttk.Label(tpl_bar, text="Clips:", style="Panel.TLabel", font=("Segoe UI", 10, "bold")).pack(
            side="left", padx=(0, 4)
        )
        self.count_var = tk.StringVar(value=str(self.clip_count))
        count_spin = ttk.Spinbox(
            tpl_bar,
            from_=1,
            to=20,
            textvariable=self.count_var,
            width=5,
            command=self.on_clip_count_change,
        )
        count_spin.pack(side="left", padx=(0, 4))
        count_spin.bind("<Return>", lambda _e: self.on_clip_count_change())
        count_spin.bind("<FocusOut>", lambda _e: self.on_clip_count_change())
        ttk.Button(tpl_bar, text="Apply Count", command=self.on_clip_count_change).pack(side="left", padx=(0, 14))

        self.prefix_var = tk.StringVar(value="Top")
        prefix_entry = ttk.Entry(tpl_bar, textvariable=self.prefix_var, width=6)
        prefix_entry.pack(side="left", padx=(0, 4))
        prefix_entry.bind("<KeyRelease>", lambda _e: self._update_preview_banner())

        self.count_label_var = tk.StringVar(value=str(self.clip_count))
        ttk.Label(tpl_bar, textvariable=self.count_label_var, style="Panel.TLabel", font=("Segoe UI", 11, "bold")).pack(
            side="left", padx=(0, 6)
        )

        self.topic_var = tk.StringVar(value="animal rescue")
        topic_entry = ttk.Entry(tpl_bar, textvariable=self.topic_var, width=18)
        topic_entry.pack(side="left", padx=(0, 6))
        topic_entry.bind("<KeyRelease>", lambda _e: self._update_preview_banner())

        ttk.Label(tpl_bar, text="moment", style="Panel.TLabel", font=("Segoe UI", 11, "bold")).pack(
            side="left", padx=(0, 10)
        )

        self.preview_banner_var = tk.StringVar()
        self._update_preview_banner()
        ttk.Label(tpl_bar, textvariable=self.preview_banner_var, style="Muted.TLabel").pack(side="left", padx=(0, 8))

        ttk.Button(tpl_bar, text="Save Template (.json)", command=self.save_template).pack(side="right", padx=(6, 0))
        ttk.Button(tpl_bar, text="Load Template (.json)", command=self.load_template).pack(side="right")

        pane = ttk.PanedWindow(self.root, orient="horizontal")
        pane.pack(fill="both", expand=True, padx=16, pady=(0, 10))

        left_panel = ttk.Frame(pane, style="Panel.TFrame", padding=10)
        pane.add(left_panel, weight=3)

        self.order_header_var = tk.StringVar()
        self._update_order_header()
        ttk.Label(
            left_panel,
            textvariable=self.order_header_var,
            style="Panel.TLabel",
            font=("Segoe UI", 11, "bold"),
        ).pack(anchor="w", pady=(0, 6))

        order_btns = ttk.Frame(left_panel, style="Panel.TFrame")
        order_btns.pack(fill="x", pady=(0, 6))
        ttk.Button(order_btns, text="Move Up", command=self.move_up).pack(side="left", padx=(0, 6))
        ttk.Button(order_btns, text="Move Down", command=self.move_down).pack(side="left", padx=(0, 10))
        ttk.Button(order_btns, text="Reset Countdown", command=self.reset_countdown_order).pack(side="left", padx=(0, 6))
        ttk.Button(order_btns, text="Batch Add Videos", command=self.batch_add_videos).pack(side="left")

        cols = ("rank", "file", "user", "start", "end", "dur", "caption")
        self.tree = ttk.Treeview(left_panel, columns=cols, show="headings", selectmode="browse")
        self.tree.heading("rank", text="Slot")
        self.tree.heading("file", text="Source Video")
        self.tree.heading("user", text="User")
        self.tree.heading("start", text="Start")
        self.tree.heading("end", text="End")
        self.tree.heading("dur", text="Duration")
        self.tree.heading("caption", text="Caption")
        self.tree.column("rank", width=50, anchor="center")
        self.tree.column("file", width=165, anchor="w")
        self.tree.column("user", width=105, anchor="w")
        self.tree.column("start", width=68, anchor="center")
        self.tree.column("end", width=68, anchor="center")
        self.tree.column("dur", width=62, anchor="center")
        self.tree.column("caption", width=135, anchor="w")
        sb = ttk.Scrollbar(left_panel, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self.on_select_slot)

        right_panel = ttk.Frame(pane, style="Panel.TFrame", padding=12)
        pane.add(right_panel, weight=2)

        # ========== Multi-URL Text Box ==========
        url_box = ttk.Labelframe(right_panel, text="Batch Download URLs (X / Twitter / YouTube – Auto Detect)", padding=10)
        url_box.pack(fill="both", expand=False, pady=(0, 10))

        tip = ttk.Label(
            url_box,
            text="Paste one or more video URLs below (one per line or separated by space/comma).\n"
                 "Supports X/Twitter + YouTube. X usernames are auto-watermarked at top-right (50% opacity).",
            style="Muted.TLabel",
            wraplength=340,
        )
        tip.pack(anchor="w", pady=(0, 6))

        self.url_text = scrolledtext.ScrolledText(
            url_box,
            height=6,
            width=42,
            wrap=tk.WORD,
            font=("Consolas", 9),
            bg="#2A2738",
            fg="#F3EFFA",
            insertbackground="#F3EFFA",
            selectbackground="#5B21B6",
            relief="flat",
            borderwidth=4,
        )
        self.url_text.pack(fill="both", expand=True, pady=(0, 6))

        ug = ttk.Frame(url_box, style="Panel.TFrame")
        ug.pack(fill="x")

        ttk.Label(ug, text="Cookie:", style="Panel.TLabel").pack(side="left")
        self.cookie_var = tk.StringVar(value="")
        ttk.Combobox(
            ug,
            textvariable=self.cookie_var,
            state="readonly",
            values=["", "chrome", "edge", "firefox"],
            width=9,
        ).pack(side="left", padx=(4, 8))

        self.dl_all_btn = ttk.Button(ug, text="Download All URLs", style="Accent.TButton", command=self.download_all_urls)
        self.dl_all_btn.pack(side="left", padx=(0, 6))

        ttk.Button(ug, text="Clear URLs", command=self.clear_url_text).pack(side="left")

        status_frame = ttk.Frame(url_box, style="Panel.TFrame")
        status_frame.pack(fill="x", pady=(8, 0))

        self.dl_status_var = tk.StringVar(value="Ready. Paste URLs and click Download All.")
        self.dl_status_lbl = ttk.Label(
            status_frame,
            textvariable=self.dl_status_var,
            style="Muted.TLabel",
            wraplength=340,
        )
        self.dl_status_lbl.pack(anchor="w")

        self.dl_detail_var = tk.StringVar(value="")
        ttk.Label(
            status_frame,
            textvariable=self.dl_detail_var,
            style="Muted.TLabel",
            wraplength=340,
        ).pack(anchor="w", pady=(2, 0))

        # ========== Selected Clip Slot ==========
        slot_box = ttk.Labelframe(right_panel, text="Selected Clip Slot", padding=10)
        slot_box.pack(fill="x", pady=(0, 10))
        self.slot_header_var = tk.StringVar(value="Slot #5")
        ttk.Label(slot_box, textvariable=self.slot_header_var, style="Panel.TLabel", font=("Segoe UI", 10, "bold")).pack(
            anchor="w", pady=(0, 4)
        )
        self.slot_path_var = tk.StringVar(value="No video selected")
        ttk.Label(slot_box, textvariable=self.slot_path_var, style="Muted.TLabel", wraplength=290).pack(
            anchor="w", pady=(0, 8)
        )
        file_row = ttk.Frame(slot_box, style="Panel.TFrame")
        file_row.pack(fill="x", pady=(0, 8))
        ttk.Button(file_row, text="Select Video", command=self.pick_slot_video).pack(side="left", padx=(0, 6))
        ttk.Button(file_row, text="Clear Video", command=self.clear_slot_video).pack(side="left")

        g = ttk.Frame(slot_box, style="Panel.TFrame")
        g.pack(fill="x")
        ttk.Label(g, text="Start (s / MM:SS):", style="Panel.TLabel").grid(row=0, column=0, sticky="w", pady=3)
        self.start_var = tk.StringVar(value="0.00")
        ttk.Entry(g, textvariable=self.start_var, width=14).grid(row=0, column=1, sticky="ew", padx=6, pady=3)
        ttk.Label(g, text="End (s / MM:SS):", style="Panel.TLabel").grid(row=1, column=0, sticky="w", pady=3)
        self.end_var = tk.StringVar(value="6.00")
        ttk.Entry(g, textvariable=self.end_var, width=14).grid(row=1, column=1, sticky="ew", padx=6, pady=3)
        ttk.Label(g, text="Caption:", style="Panel.TLabel").grid(row=2, column=0, sticky="w", pady=3)
        self.caption_var = tk.StringVar(value="")
        ttk.Entry(g, textvariable=self.caption_var, width=14).grid(row=2, column=1, sticky="ew", padx=6, pady=3)
        ttk.Label(g, text="User (Top-Right):", style="Panel.TLabel").grid(row=3, column=0, sticky="w", pady=3)
        self.username_var = tk.StringVar(value="")
        ttk.Entry(g, textvariable=self.username_var, width=14).grid(row=3, column=1, sticky="ew", padx=6, pady=3)
        g.columnconfigure(1, weight=1)
        act_row = ttk.Frame(slot_box, style="Panel.TFrame")
        act_row.pack(fill="x", pady=(8, 0))
        ttk.Button(act_row, text="Apply Slot", command=self.apply_slot_changes).pack(
            side="left", fill="x", expand=True, padx=(0, 4)
        )
        ttk.Button(act_row, text="Set End", command=self.set_end_to_duration).pack(side="left")

        # ========== Export Settings ==========
        exp_box = ttk.Labelframe(right_panel, text="Export Settings", padding=10)
        exp_box.pack(fill="x", pady=(0, 10))
        eg = ttk.Frame(exp_box, style="Panel.TFrame")
        eg.pack(fill="x")
        ttk.Label(eg, text="Aspect:", style="Panel.TLabel").grid(row=0, column=0, sticky="w", pady=3)
        self.ratio_var = tk.StringVar(value="shorts_9x16")
        ttk.Combobox(
            eg,
            textvariable=self.ratio_var,
            state="readonly",
            values=["shorts_9x16", "landscape_16x9"],
        ).grid(row=0, column=1, columnspan=2, sticky="ew", padx=6, pady=3)
        ttk.Label(eg, text="Overlay:", style="Panel.TLabel").grid(row=1, column=0, sticky="w", pady=3)
        self.overlay_var = tk.StringVar(value="title_and_rank")
        ttk.Combobox(
            eg,
            textvariable=self.overlay_var,
            state="readonly",
            values=["title_and_rank", "rank_only", "none"],
        ).grid(row=1, column=1, columnspan=2, sticky="ew", padx=6, pady=3)
        ttk.Label(eg, text="Output:", style="Panel.TLabel").grid(row=2, column=0, sticky="w", pady=3)
        self.out_var = tk.StringVar(value=str(Path.home() / "Desktop" / "combined_short.mp4"))
        ttk.Entry(eg, textvariable=self.out_var).grid(row=2, column=1, sticky="ew", padx=6, pady=3)
        ttk.Button(eg, text="Browse", command=self.choose_output).grid(row=2, column=2, pady=3)
        eg.columnconfigure(1, weight=1)

        self.export_btn = ttk.Button(
            right_panel,
            text="Combine & Export Video",
            style="Accent.TButton",
            command=self.start_export,
        )
        self.export_btn.pack(fill="x", pady=(4, 6))
        self.progress = ttk.Progressbar(right_panel, mode="indeterminate")
        self.progress.pack(fill="x")

        bottom = ttk.Frame(self.root, padding=(16, 2, 16, 12))
        bottom.pack(fill="x")
        self.summary_var = tk.StringVar()
        self._update_summary()
        ttk.Label(bottom, textvariable=self.summary_var, font=("Segoe UI", 10, "bold")).pack(side="left")

    # ---------- URL helpers ----------
    def clear_url_text(self):
        self.url_text.delete("1.0", tk.END)
        self.dl_status_var.set("Ready. Paste URLs and click Download All.")
        self.dl_detail_var.set("")

    def download_all_urls(self):
        if self._downloading:
            messagebox.showinfo("Busy", "A download batch is already running.")
            return

        raw = self.url_text.get("1.0", tk.END)
        urls = extract_urls_from_text(raw)
        if not urls:
            messagebox.showwarning("No URLs", "No valid http/https URLs found in the text box.")
            return

        if not self.ytdlp_ok:
            self.auto_install_ytdlp(
                silent=False,
                on_complete=lambda ok, _err: self._start_batch_download(urls) if ok else None,
            )
            return

        self._start_batch_download(urls)

    def _start_batch_download(self, urls: list[str]):
        self._downloading = True
        self.dl_all_btn.config(state="disabled")
        self.export_btn.config(state="disabled")
        self.progress.start(10)

        total = len(urls)
        self.dl_status_var.set(f"Starting batch: {total} URL(s)...")
        self.dl_detail_var.set("")

        browser = self.cookie_var.get().strip().lower()
        raw_out = self.out_var.get().strip()
        base_dir = Path(raw_out).expanduser().resolve().parent if raw_out else (Path.home() / "Desktop").resolve()
        dl_dir = base_dir / "x_downloads"
        dl_dir.mkdir(parents=True, exist_ok=True)

        threading.Thread(
            target=self._run_batch_download,
            args=(urls, dl_dir, browser),
            daemon=True,
        ).start()

    def _detect_platform(self, url: str) -> str:
        """Simple platform detection for status display."""
        u = url.lower()
        if "youtube.com" in u or "youtu.be" in u:
            return "YouTube"
        if "twitter.com" in u or "x.com" in u:
            return "X/Twitter"
        return "Video"

    def _run_batch_download(self, urls: list[str], dl_dir: Path, browser: str):
        success_items: list[tuple[str, str]] = []
        failed: list[tuple[str, str]] = []
        total = len(urls)

        for i, url in enumerate(urls, start=1):
            platform = self._detect_platform(url)
            self.root.after(
                0,
                lambda i=i, total=total, url=url, platform=platform: self._update_dl_status(
                    f"Downloading {i}/{total} ({platform})...",
                    f"Saving to: {dl_dir} | {url[:65]}{'...' if len(url) > 65 else ''}",
                ),
            )

            ydl_opts = {
                "format": "bv*+ba/b",
                "outtmpl": str(dl_dir / "%(uploader|unknown)s_%(id)s.%(ext)s"),
                "merge_output_format": "mp4",
                "noplaylist": True,
                "quiet": True,
                "no_warnings": True,
                "retries": 3,
                "fragment_retries": 3,
            }
            if browser:
                ydl_opts["cookiesfrombrowser"] = (browser,)

            try:
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(url, download=True)
                    if not info:
                        raise RuntimeError("No video metadata returned.")

                    downloaded_file = ydl.prepare_filename(info)
                    p = Path(downloaded_file)
                    if not p.exists():
                        mp4_candidate = p.with_suffix(".mp4")
                        if mp4_candidate.exists():
                            p = mp4_candidate
                    if not p.exists():
                        vid_id = str(info.get("id", ""))
                        matches = list(dl_dir.glob(f"*_{vid_id}.*")) if vid_id else []
                        if matches:
                            p = matches[0]
                    if not p.exists():
                        raise FileNotFoundError(f"Downloaded file not found in {dl_dir}")

                    username = extract_x_username(url, info)
                    success_items.append((str(p), username))
            except Exception as e:
                err_msg = str(e).strip().splitlines()[-1] if str(e).strip() else repr(e)
                failed.append((url, err_msg[:180]))
                self.root.after(
                    0,
                    lambda i=i, total=total, err_msg=err_msg: self._update_dl_status(
                        f"Downloading {i}/{total} (Error)",
                        f"Last error: {err_msg[:140]}",
                    ),
                )

        self.root.after(0, lambda: self._on_batch_done(success_items, failed, total, dl_dir))

    def _update_dl_status(self, main: str, detail: str = ""):
        self.dl_status_var.set(main)
        self.dl_detail_var.set(detail)

    def _on_batch_done(
        self,
        success_items: list[tuple[str, str]],
        failed: list[tuple[str, str]],
        total: int,
        dl_dir: Path,
    ):
        self._downloading = False
        self.progress.stop()
        self.dl_all_btn.config(state="normal")
        self.export_btn.config(state="normal")

        for path, username in success_items:
            target_idx = self._pick_target_slot_for_new_video()
            self._assign_video_to_slot(target_idx, path, select_slot=False, username=username)

        self._refresh_slots_table()
        if self.slots:
            self._load_slot_to_editor(min(self.selected_idx, len(self.slots) - 1))

        ok_count = len(success_items)
        fail_count = len(failed)
        self.dl_status_var.set(f"Batch finished: {ok_count} success, {fail_count} failed (folder: {dl_dir})")
        if failed:
            fail_preview = "\n".join(f"• {u[:55]}... → {err}" for u, err in failed[:3])
            if len(failed) > 3:
                fail_preview += f"\n... and {len(failed) - 3} more"
            self.dl_detail_var.set(fail_preview)
            messagebox.showwarning(
                "Batch Complete (with errors)",
                f"Folder: {dl_dir}\n"
                f"Downloaded {ok_count}/{total} videos.\n\n"
                f"Failed ({fail_count}):\n" + "\n".join(
                    f"{u[:50]}... → {err}" for u, err in failed[:5]
                ),
            )
        else:
            self.dl_detail_var.set(f"Saved to {dl_dir} and added to clip slots.")
            messagebox.showinfo(
                "Batch Complete",
                f"Successfully downloaded {ok_count} video(s) to:\n{dl_dir}",
            )

    # ---------- rest of original methods ----------
    def _get_full_title(self) -> str:
        prefix = self.prefix_var.get().strip() or "Top"
        topic = self.topic_var.get().strip() or "highlights"
        return f"{prefix} {len(self.slots)} {topic} moment"

    def _update_order_header(self):
        n = len(self.slots)
        self.order_header_var.set(f"Clip Order ({n} clips, default #{n} -> #1)")

    def _update_preview_banner(self):
        self.count_label_var.set(str(len(self.slots)))
        self.preview_banner_var.set(f"Preview: {self._get_full_title()}")

    def _update_summary(self):
        total_sec = sum(s.duration for s in self.slots)
        filled = sum(1 for s in self.slots if s.path and os.path.exists(s.path))
        self.summary_var.set(
            f"Configured: {filled}/{len(self.slots)} clips | Total duration: {format_seconds(total_sec)} ({total_sec:.2f}s)"
        )

    def _pick_target_slot_for_new_video(self) -> int:
        if 0 <= self.selected_idx < len(self.slots) and not self.slots[self.selected_idx].path:
            return self.selected_idx
        for idx in range(self.selected_idx + 1, len(self.slots)):
            if not self.slots[idx].path:
                return idx
        for idx in range(0, len(self.slots)):
            if not self.slots[idx].path:
                return idx
        next_rank = max((s.rank for s in self.slots), default=0) + 1
        new_slot = ClipSlot(next_rank, "", 0.0, 6.0, default_caption_for_rank(next_rank))
        self.slots.append(new_slot)
        self.clip_count = len(self.slots)
        self.count_var.set(str(self.clip_count))
        self._update_order_header()
        self._update_preview_banner()
        return len(self.slots) - 1

    def _assign_video_to_slot(self, slot_idx: int, path: str, select_slot: bool = True, username: str = ""):
        s = self.slots[slot_idx]
        s.path = path
        s.username = username.strip()
        dur = get_media_duration(path)
        s.start = 0.0
        if dur > 0:
            s.end = round(min(dur, s.end if s.end > 0 else 6.0), 2)
            if s.end <= s.start:
                s.end = round(min(dur, 6.0), 2)
        if select_slot:
            self.selected_idx = slot_idx
        self._refresh_slots_table()
        if select_slot:
            self._load_slot_to_editor(slot_idx)

    def on_clip_count_change(self):
        raw = self.count_var.get().strip()
        try:
            new_count = int(raw)
        except ValueError:
            messagebox.showerror("Invalid Count", "Enter a whole number between 1 and 20.")
            self.count_var.set(str(len(self.slots)))
            return
        if new_count < 1 or new_count > 20:
            messagebox.showerror("Out of Range", "Clip count must be between 1 and 20.")
            self.count_var.set(str(len(self.slots)))
            return

        current_len = len(self.slots)
        if new_count == current_len:
            self._update_preview_banner()
            self._update_order_header()
            self._update_summary()
            return

        if new_count < current_len:
            self.slots = self.slots[current_len - new_count :]
        else:
            extra_slots: list[ClipSlot] = []
            for r in range(new_count, current_len, -1):
                extra_slots.append(ClipSlot(r, "", 0.0, 6.0, default_caption_for_rank(r)))
            self.slots = extra_slots + self.slots

        self.clip_count = new_count
        self.count_var.set(str(new_count))
        self.selected_idx = min(self.selected_idx, len(self.slots) - 1)
        self._update_order_header()
        self._update_preview_banner()
        self._refresh_slots_table()
        self._load_slot_to_editor(self.selected_idx)

    def _refresh_slots_table(self):
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        for idx, s in enumerate(self.slots):
            fname = os.path.basename(s.path) if s.path else "(none)"
            self.tree.insert(
                "",
                "end",
                iid=str(idx),
                values=(
                    f"#{s.rank}",
                    fname,
                    s.username or "-",
                    f"{s.start:.2f}s",
                    f"{s.end:.2f}s",
                    f"{s.duration:.2f}s",
                    s.caption,
                ),
            )
        if 0 <= self.selected_idx < len(self.slots):
            self.tree.selection_set(str(self.selected_idx))
        self._update_summary()

    def _load_slot_to_editor(self, idx: int):
        if not (0 <= idx < len(self.slots)):
            return
        self.selected_idx = idx
        s = self.slots[idx]
        self.slot_header_var.set(f"Editing Slot #{s.rank}")
        if s.path:
            dur = get_media_duration(s.path)
            dur_str = f"Source length: {dur:.2f}s" if dur > 0 else "Source length: unknown"
            self.slot_path_var.set(f"{s.path}\n{dur_str}")
        else:
            self.slot_path_var.set("No video selected")
        self.start_var.set(f"{s.start:.2f}")
        self.end_var.set(f"{s.end:.2f}")
        self.caption_var.set(s.caption)
        self.username_var.set(s.username)

    def on_select_slot(self, _event=None):
        sel = self.tree.selection()
        if sel:
            self._load_slot_to_editor(int(sel[0]))

    def pick_slot_video(self):
        path = filedialog.askopenfilename(
            title=f"Select Video for Slot #{self.slots[self.selected_idx].rank}",
            filetypes=[("Video Files", "*.mp4 *.mov *.mkv *.webm *.avi"), ("All Files", "*.*")],
        )
        if not path:
            return
        self._assign_video_to_slot(self.selected_idx, path)

    def batch_add_videos(self):
        paths = filedialog.askopenfilenames(
            title="Select Multiple Videos to FillSlots",
            filetypes=[("Video Files", "*.mp4 *.mov *.mkv *.webm *.avi"), ("All Files", "*.*")],
        )
        if not paths:
            return
        selected_files = list(paths)
        start_i = self.selected_idx
        for offset, p in enumerate(selected_files):
            target_idx = start_i + offset
            if target_idx >= len(self.slots):
                break
            slot = self.slots[target_idx]
            slot.path = p
            slot.username = ""
            dur = get_media_duration(p)
            slot.start = 0.0
            if dur > 0:
                slot.end = round(min(dur, slot.end if slot.end > 0 else 6.0), 2)
                if slot.end <= slot.start:
                    slot.end = round(min(dur, 6.0), 2)
        self._refresh_slots_table()
        self._load_slot_to_editor(self.selected_idx)

    def clear_slot_video(self):
        self.slots[self.selected_idx].path = ""
        self.slots[self.selected_idx].username = ""
        self._refresh_slots_table()
        self._load_slot_to_editor(self.selected_idx)

    def apply_slot_changes(self):
        s = self.slots[self.selected_idx]
        try:
            st = parse_time_input(self.start_var.get())
            en = parse_time_input(self.end_var.get())
        except ValueError:
            messagebox.showerror("Invalid Time", "Enter valid seconds (e.g. 4.5) or MM:SS (e.g. 00:12.5).")
            return
        if st < 0 or en <= st:
            messagebox.showerror("Invalid Range", "End time must be greater than start time and >= 0.")
            return
        if s.path and os.path.exists(s.path):
            media_len = get_media_duration(s.path)
            if media_len > 0 and en > media_len:
                en = round(media_len, 2)
                messagebox.showinfo("Adjusted", f"End time clamped to source length: {en:.2f}s.")
        s.start = round(st, 2)
        s.end = round(en, 2)
        s.caption = self.caption_var.get().strip()
        s.username = self.username_var.get().strip()
        self._refresh_slots_table()
        self._load_slot_to_editor(self.selected_idx)

    def set_end_to_duration(self):
        s = self.slots[self.selected_idx]
        if not s.path or not os.path.exists(s.path):
            messagebox.showwarning("No Video", "Select a video file for this slot first.")
            return
        dur = get_media_duration(s.path)
        if dur > s.start:
            self.end_var.set(f"{dur:.2f}")
            self.apply_slot_changes()
        else:
            messagebox.showwarning("Duration Unavailable", "Could not detect source duration.")

    def move_up(self):
        idx = self.selected_idx
        if idx > 0:
            self.slots[idx - 1], self.slots[idx] = self.slots[idx], self.slots[idx - 1]
            self.selected_idx = idx - 1
            self._refresh_slots_table()
            self._load_slot_to_editor(self.selected_idx)

    def move_down(self):
        idx = self.selected_idx
        if idx < len(self.slots) - 1:
            self.slots[idx + 1], self.slots[idx] = self.slots[idx], self.slots[idx + 1]
            self.selected_idx = idx + 1
            self._refresh_slots_table()
            self._load_slot_to_editor(self.selected_idx)

    def reset_countdown_order(self):
        self.slots.sort(key=lambda x: x.rank, reverse=True)
        self.selected_idx = 0
        self._refresh_slots_table()
        self._load_slot_to_editor(0)

    def choose_output(self):
        p = filedialog.asksaveasfilename(
            title="Save Combined Video",
            defaultextension=".mp4",
            filetypes=[("MP4 Video", "*.mp4")],
        )
        if p:
            self.out_var.set(p)

    def save_template(self):
        p = filedialog.asksaveasfilename(
            title="Save Clip Template",
            defaultextension=".json",
            filetypes=[("JSON Template", "*.json")],
        )
        if not p:
            return
        data = {
            "clip_count": len(self.slots),
            "prefix": self.prefix_var.get().strip(),
            "topic": self.topic_var.get().strip(),
            "ratio": self.ratio_var.get(),
            "overlay": self.overlay_var.get(),
            "output": self.out_var.get(),
            "slots": [s.to_dict() for s in self.slots],
        }
        Path(p).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        messagebox.showinfo("Saved", f"Template saved to:\n{p}")

    def load_template(self):
        p = filedialog.askopenfilename(
            title="Load Clip Template",
            filetypes=[("JSON Template", "*.json"), ("All Files", "*.*")],
        )
        if not p:
            return
        try:
            data = json.loads(Path(p).read_text(encoding="utf-8"))
            if "prefix" in data:
                self.prefix_var.set(data["prefix"])
            if "topic" in data:
                self.topic_var.set(data["topic"])
            if "ratio" in data:
                self.ratio_var.set(data["ratio"])
            if "overlay" in data:
                self.overlay_var.set(data["overlay"])
            if "output" in data:
                self.out_var.set(data["output"])
            loaded_slots = [ClipSlot.from_dict(d) for d in data.get("slots", [])]
            if loaded_slots:
                self.slots = loaded_slots
                self.clip_count = len(loaded_slots)
                self.count_var.set(str(self.clip_count))
            self.selected_idx = 0
            self._update_order_header()
            self._update_preview_banner()
            self._refresh_slots_table()
            self._load_slot_to_editor(0)
        except Exception as e:
            messagebox.showerror("Load Failed", f"Failed to load template:\n{e}")

    def start_export(self):
        if not self.ffmpeg_ok:
            messagebox.showerror("FFmpeg Missing", "Install FFmpeg and add it to PATH before exporting.")
            return
        active_slots = [s for s in self.slots if s.path and os.path.exists(s.path)]
        if not active_slots:
            messagebox.showwarning("No Videos", "Assign a valid video file to at least one clip slot.")
            return
        for s in active_slots:
            if s.end <= s.start:
                messagebox.showerror("Invalid Range", f"Slot #{s.rank} end time must be greater than start time.")
                return
        raw_out = self.out_var.get().strip()
        if not raw_out:
            messagebox.showwarning("No Output Path", "Specify an output MP4 file path.")
            return
        try:
            out_file = Path(raw_out).expanduser().resolve()
            out_file.parent.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            messagebox.showerror("Invalid Output Path", f"Cannot access output path:\n{e}")
            return

        self.export_btn.config(state="disabled")
        self.dl_all_btn.config(state="disabled")
        self.progress.start(10)
        self.dl_status_var.set(f"Exporting {len(active_slots)} clip(s)...")
        self.dl_detail_var.set(f"Output: {out_file}")
        threading.Thread(target=self._run_export, args=(active_slots, out_file), daemon=True).start()

    def _run_export(self, active_slots: list[ClipSlot], out_file: Path):
        temp_dir = out_file.parent / "_combiner_temp"
        temp_dir.mkdir(parents=True, exist_ok=True)
        part_files: list[Path] = []
        full_title = self._get_full_title()
        ratio = self.ratio_var.get()
        overlay = self.overlay_var.get()
        font_opt = format_fontfile_option(self.font_path)
        total_clips = len(active_slots)
        try:
            for i, s in enumerate(active_slots):
                self.root.after(
                    0,
                    lambda idx=i + 1, tot=total_clips, rk=s.rank: self._update_dl_status(
                        f"Exporting clip {idx}/{tot} (Slot #{rk})...",
                        f"Rendering to {temp_dir}",
                    ),
                )
                part_path = temp_dir / f"slot_{i:02d}_rank{s.rank}.mp4"
                dur = s.duration
                if ratio == "shorts_9x16":
                    w, h = 1080, 1920
                    base_vf = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps=30,format=yuv420p"
                    title_y, rank_y, cap_y = "130", "260", "1560"
                    title_sz, rank_sz, cap_sz, user_sz = "56", "78", "44", "34"
                else:
                    w, h = 1920, 1080
                    base_vf = f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,fps=30,format=yuv420p"
                    title_y, rank_y, cap_y = "45", "125", "930"
                    title_sz, rank_sz, cap_sz, user_sz = "44", "58", "36", "28"
                filters = [base_vf]
                if overlay in ("title_and_rank", "rank_only"):
                    if overlay == "title_and_rank":
                        t_esc = escape_drawtext_value(full_title)
                        filters.append(
                            f"drawtext={font_opt}text='{t_esc}':fontcolor=white:fontsize={title_sz}:"
                            f"box=1:boxcolor=black@0.65:boxborderw=14:x=(w-text_w)/2:y={title_y}"
                        )
                    r_text = f"#{s.rank}" + (f" - {s.caption}" if s.caption else "")
                    r_esc = escape_drawtext_value(r_text)
                    filters.append(
                        f"drawtext={font_opt}text='{r_esc}':fontcolor=yellow:fontsize={rank_sz}:"
                        f"box=1:boxcolor=black@0.72:boxborderw=14:x=(w-text_w)/2:y={rank_y}"
                    )
                elif overlay == "none" and s.caption:
                    c_esc = escape_drawtext_value(s.caption)
                    filters.append(
                        f"drawtext={font_opt}text='{c_esc}':fontcolor=white:fontsize={cap_sz}:"
                        f"box=1:boxcolor=black@0.6:boxborderw=10:x=(w-text_w)/2:y={cap_y}"
                    )

                if s.username:
                    u_esc = escape_drawtext_value(s.username)
                    filters.append(
                        f"drawtext={font_opt}text='{u_esc}':fontcolor=white@0.5:fontsize={user_sz}:"
                        f"box=1:boxcolor=black@0.25:boxborderw=8:x=w-text_w-30:y=30"
                    )

                vf_chain = ",".join(filters)
                src_has_audio = has_audio_stream(s.path)

                if src_has_audio:
                    af_chain = "aresample=44100,pan=stereo|c0<c0+c1|c1<c0+c1"
                    cmd = [
                        "ffmpeg",
                        "-y",
                        "-ss",
                        f"{s.start:.3f}",
                        "-t",
                        f"{dur:.3f}",
                        "-i",
                        str(Path(s.path).resolve()),
                        "-vf",
                        vf_chain,
                        "-af",
                        af_chain,
                        "-c:v",
                        "libx264",
                        "-preset",
                        "fast",
                        "-crf",
                        "22",
                        "-c:a",
                        "aac",
                        "-b:a",
                        "192k",
                        "-movflags",
                        "+faststart",
                        str(part_path),
                    ]
                else:
                    cmd = [
                        "ffmpeg",
                        "-y",
                        "-ss",
                        f"{s.start:.3f}",
                        "-t",
                        f"{dur:.3f}",
                        "-i",
                        str(Path(s.path).resolve()),
                        "-f",
                        "lavfi",
                        "-t",
                        f"{dur:.3f}",
                        "-i",
                        "anullsrc=channel_layout=stereo:sample_rate=44100",
                        "-vf",
                        vf_chain,
                        "-map",
                        "0:v:0",
                        "-map",
                        "1:a:0",
                        "-c:v",
                        "libx264",
                        "-preset",
                        "fast",
                        "-crf",
                        "22",
                        "-c:a",
                        "aac",
                        "-b:a",
                        "192k",
                        "-shortest",
                        "-movflags",
                        "+faststart",
                        str(part_path),
                    ]

                res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
                if res.returncode != 0:
                    raise RuntimeError(f"FFmpeg clip #{s.rank} error (code {res.returncode}):\n{res.stderr[-700:]}")
                if not part_path.exists() or part_path.stat().st_size == 0:
                    raise RuntimeError(f"Clip #{s.rank} produced empty output file.")
                part_files.append(part_path)

            self.root.after(
                0,
                lambda: self._update_dl_status(
                    "Merging all clips into final MP4...",
                    f"Writing {out_file}",
                ),
            )
            concat_txt = temp_dir / "list.txt"
            with concat_txt.open("w", encoding="utf-8") as f:
                for pf in part_files:
                    safe_p = str(pf.resolve()).replace("\\", "/").replace("'", "'\\''")
                    f.write(f"file '{safe_p}'\n")

            merge_cmd = [
                "ffmpeg",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_txt),
                "-c",
                "copy",
                "-movflags",
                "+faststart",
                str(out_file),
            ]
            mres = subprocess.run(merge_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
            if mres.returncode != 0:
                raise RuntimeError(f"FFmpeg merge error (code {mres.returncode}):\n{mres.stderr[-700:]}")
            if not out_file.exists() or out_file.stat().st_size == 0:
                raise RuntimeError(f"Final file was not created at:\n{out_file}")

            for pf in part_files:
                if pf.exists():
                    pf.unlink()
            if concat_txt.exists():
                concat_txt.unlink()
            try:
                temp_dir.rmdir()
            except OSError:
                pass
            done_msg = f"Exported successfully to:\n{out_file}"
            self.root.after(0, lambda m=done_msg: self._on_done(True, m))
        except Exception as exc:
            err_msg = str(exc)
            self.root.after(0, lambda m=err_msg: self._on_done(False, m))

    def _on_done(self, ok: bool, msg: str):
        self.progress.stop()
        self.export_btn.config(state="normal")
        self.dl_all_btn.config(state="normal")
        if ok:
            self.dl_status_var.set("Export finished!")
            self.dl_detail_var.set(msg.replace("\n", " "))
            messagebox.showinfo("Done", msg)
        else:
            self.dl_status_var.set("Export failed.")
            self.dl_detail_var.set(msg.splitlines()[0] if msg else "Unknown error")
            messagebox.showerror("Export Failed", msg)


def load_cli_template(template_path: str | Path) -> tuple[dict, list[ClipSlot]]:
    """Load a GUI-compatible JSON project template for command-line rendering."""
    path = Path(template_path).expanduser().resolve()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in template {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("Template must contain a JSON object.")
    raw_slots = data.get("slots")
    if not isinstance(raw_slots, list) or not raw_slots:
        raise ValueError("Template must contain a non-empty 'slots' array.")

    slots = []
    for index, item in enumerate(raw_slots, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Template slot {index} must be a JSON object.")
        slot = ClipSlot.from_dict(item)
        if slot.path and not Path(slot.path).expanduser().is_absolute():
            slot.path = str((path.parent / slot.path).resolve())
        slots.append(slot)
    return data, slots


def export_video_cli(
    slots: list[ClipSlot],
    output: str | Path,
    title: str,
    ratio: str = "shorts_9x16",
    overlay: str = "title_and_rank",
    font_path: str | None = None,
) -> Path:
    """Render and concatenate clips without creating a Tkinter window."""
    if not check_ffmpeg() or not check_ffprobe():
        raise RuntimeError("FFmpeg and FFprobe must both be installed and available in PATH before rendering.")
    active_slots = [slot for slot in slots if slot.path]
    if not active_slots:
        raise ValueError("No source videos found. Add video paths to the template first.")
    if ratio not in {"shorts_9x16", "landscape_16x9"}:
        raise ValueError("ratio must be 'shorts_9x16' or 'landscape_16x9'.")
    if overlay not in {"title_and_rank", "rank_only", "none"}:
        raise ValueError("overlay must be 'title_and_rank', 'rank_only', or 'none'.")

    for slot in active_slots:
        source = Path(slot.path).expanduser()
        if not source.is_file():
            raise FileNotFoundError(f"Slot #{slot.rank} source does not exist: {source}")
        if slot.start < 0 or slot.end <= slot.start:
            raise ValueError(f"Slot #{slot.rank} has an invalid start/end range.")

    out_file = Path(output).expanduser().resolve()
    out_file.parent.mkdir(parents=True, exist_ok=True)
    temp_dir = out_file.parent / "_combiner_temp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    part_files: list[Path] = []
    font_opt = format_fontfile_option(font_path or find_default_font())

    if ratio == "shorts_9x16":
        width, height = 1080, 1920
        base_vf = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},fps=30,format=yuv420p"
        title_y, rank_y, caption_y = "130", "260", "1560"
        title_size, rank_size, caption_size, user_size = "56", "78", "44", "34"
    else:
        width, height = 1920, 1080
        base_vf = f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,fps=30,format=yuv420p"
        title_y, rank_y, caption_y = "45", "125", "930"
        title_size, rank_size, caption_size, user_size = "44", "58", "36", "28"

    try:
        for index, slot in enumerate(active_slots):
            print(f"Rendering clip {index + 1}/{len(active_slots)} (slot #{slot.rank})...", flush=True)
            part_path = temp_dir / f"slot_{index:02d}_rank{slot.rank}.mp4"
            filters = [base_vf]
            if overlay in ("title_and_rank", "rank_only"):
                if overlay == "title_and_rank":
                    escaped_title = escape_drawtext_value(title)
                    filters.append(
                        f"drawtext={font_opt}text='{escaped_title}':fontcolor=white:fontsize={title_size}:"
                        f"box=1:boxcolor=black@0.65:boxborderw=14:x=(w-text_w)/2:y={title_y}"
                    )
                rank_text = f"#{slot.rank}" + (f" - {slot.caption}" if slot.caption else "")
                escaped_rank = escape_drawtext_value(rank_text)
                filters.append(
                    f"drawtext={font_opt}text='{escaped_rank}':fontcolor=yellow:fontsize={rank_size}:"
                    f"box=1:boxcolor=black@0.72:boxborderw=14:x=(w-text_w)/2:y={rank_y}"
                )
            elif overlay == "none" and slot.caption:
                escaped_caption = escape_drawtext_value(slot.caption)
                filters.append(
                    f"drawtext={font_opt}text='{escaped_caption}':fontcolor=white:fontsize={caption_size}:"
                    f"box=1:boxcolor=black@0.6:boxborderw=10:x=(w-text_w)/2:y={caption_y}"
                )
            if slot.username:
                escaped_username = escape_drawtext_value(slot.username)
                filters.append(
                    f"drawtext={font_opt}text='{escaped_username}':fontcolor=white@0.5:fontsize={user_size}:"
                    "box=1:boxcolor=black@0.25:boxborderw=8:x=w-text_w-30:y=30"
                )

            command = [
                "ffmpeg", "-y", "-ss", f"{slot.start:.3f}", "-t", f"{slot.duration:.3f}",
                "-i", str(Path(slot.path).expanduser().resolve()),
            ]
            source_has_audio = has_audio_stream(slot.path)
            if source_has_audio:
                command += ["-vf", ",".join(filters), "-af", "aresample=44100,pan=stereo|c0<c0+c1|c1<c0+c1"]
            else:
                command += [
                    "-f", "lavfi", "-t", f"{slot.duration:.3f}", "-i",
                    "anullsrc=channel_layout=stereo:sample_rate=44100", "-vf", ",".join(filters),
                    "-map", "0:v:0", "-map", "1:a:0",
                ]
            command += [
                "-c:v", "libx264", "-preset", "fast", "-crf", "22", "-c:a", "aac", "-b:a", "192k",
            ]
            if not source_has_audio:
                command.append("-shortest")
            command += ["-movflags", "+faststart", str(part_path)]

            result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if result.returncode:
                raise RuntimeError(f"FFmpeg failed on slot #{slot.rank}:\n{result.stderr[-1200:]}")
            if not part_path.is_file() or part_path.stat().st_size == 0:
                raise RuntimeError(f"FFmpeg produced an empty file for slot #{slot.rank}.")
            part_files.append(part_path)

        print("Merging rendered clips...", flush=True)
        concat_file = temp_dir / "list.txt"
        with concat_file.open("w", encoding="utf-8") as stream:
            for part in part_files:
                safe_path = str(part.resolve()).replace("\\", "/").replace("'", "'\\''")
                stream.write(f"file '{safe_path}'\n")
        merge = subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file), "-c", "copy", "-movflags", "+faststart", str(out_file)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if merge.returncode:
            raise RuntimeError(f"FFmpeg failed to merge clips:\n{merge.stderr[-1200:]}")
        if not out_file.is_file() or out_file.stat().st_size == 0:
            raise RuntimeError(f"Output file was not created: {out_file}")
        print(f"Done: {out_file}")
        return out_file
    finally:
        for part in part_files:
            part.unlink(missing_ok=True)
        (temp_dir / "list.txt").unlink(missing_ok=True)
        try:
            temp_dir.rmdir()
        except OSError:
            pass


def download_urls_cli(urls: list[str], output_dir: str | Path, browser: str = "") -> int:
    """Download URLs with yt-dlp; return the number of failed downloads."""
    if not YTDLP_OK:
        raise RuntimeError("yt-dlp is not installed. Install it with: python -m pip install yt-dlp")
    urls = extract_urls_from_text("\n".join(urls))
    if not urls:
        raise ValueError("No valid http/https URLs were provided.")
    destination = Path(output_dir).expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=True)
    failures = 0
    for index, url in enumerate(urls, start=1):
        print(f"Downloading {index}/{len(urls)}: {url}", flush=True)
        options = {
            "format": "bv*+ba/b",
            "outtmpl": str(destination / "%(uploader|unknown)s_%(id)s.%(ext)s"),
            "merge_output_format": "mp4",
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "retries": 3,
            "fragment_retries": 3,
        }
        if browser:
            options["cookiesfrombrowser"] = (browser,)
        try:
            with yt_dlp.YoutubeDL(options) as ydl:
                info = ydl.extract_info(url, download=True)
                if not info:
                    raise RuntimeError("No video metadata returned.")
                downloaded = Path(ydl.prepare_filename(info))
                if not downloaded.exists() and downloaded.with_suffix(".mp4").exists():
                    downloaded = downloaded.with_suffix(".mp4")
                if not downloaded.exists():
                    candidates = list(destination.glob(f"*_{info.get('id', '')}.*"))
                    if candidates:
                        downloaded = candidates[0]
                if not downloaded.exists():
                    raise FileNotFoundError("yt-dlp completed but the output file was not found.")
                print(f"Saved: {downloaded}")
        except Exception as exc:
            failures += 1
            print(f"Failed: {url}\n  {exc}", file=sys.stderr)
    return failures


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Create countdown compilation videos from templates, or launch the VideoCombiner GUI.",
        epilog="Run without a command to open the desktop GUI. See README.md for examples.",
    )
    parser.add_argument("--version", action="version", version="VideoCombiner 1.0")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("gui", help="open the desktop GUI (also the default)")

    render = commands.add_parser("render", help="render and merge clips from a saved JSON template")
    render.add_argument("template", help="template JSON saved by the GUI")
    render.add_argument("-o", "--output", help="output video path (defaults to the template's output)")
    render.add_argument("--prefix", help="title prefix (default: template value or Top)")
    render.add_argument("--topic", help="title topic (default: template value or highlights)")
    render.add_argument("--ratio", choices=("shorts_9x16", "landscape_16x9"), help="output aspect ratio")
    render.add_argument("--overlay", choices=("title_and_rank", "rank_only", "none"), help="text overlay mode")
    render.add_argument("--font", help="font file for FFmpeg text overlays")

    download = commands.add_parser("download", help="download one or more URLs using yt-dlp")
    download.add_argument("urls", nargs="+", help="video URLs")
    download.add_argument("-o", "--output-dir", default="x_downloads", help="download folder (default: ./x_downloads)")
    download.add_argument("--cookies-from-browser", choices=("chrome", "edge", "firefox"), default="", help="use cookies from a local browser profile")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_argument_parser()
    args = parser.parse_args(argv)
    try:
        if args.command in (None, "gui"):
            if tk is None:
                raise RuntimeError("Tkinter is not installed. Install your OS's python-tkinter package to use the GUI.")
            root = tk.Tk()
            VideoCombinerStudio(root)
            root.mainloop()
            return 0
        if args.command == "render":
            data, slots = load_cli_template(args.template)
            prefix = args.prefix if args.prefix is not None else str(data.get("prefix") or "Top")
            topic = args.topic if args.topic is not None else str(data.get("topic") or "highlights")
            title = f"{prefix.strip() or 'Top'} {len(slots)} {topic.strip() or 'highlights'} moment"
            output = args.output or data.get("output") or "combined_short.mp4"
            ratio = args.ratio or data.get("ratio", "shorts_9x16")
            overlay = args.overlay or data.get("overlay", "title_and_rank")
            export_video_cli(slots, output, title, ratio, overlay, args.font)
            return 0
        if args.command == "download":
            return 1 if download_urls_cli(args.urls, args.output_dir, args.cookies_from_browser) else 0
    except (ValueError, OSError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
